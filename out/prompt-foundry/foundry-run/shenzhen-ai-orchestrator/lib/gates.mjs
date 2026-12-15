// 交付物B · 阶段门（handoff / 报告 / 文件 / 命令 / 写范围）
import fsp from 'node:fs/promises';
import path from 'node:path';
import {
  inScope, exists, readJson, readText, runShell, truncate, nowIso, matchGlob, relPosix,
} from './util.mjs';
import {
  stageHandoffPath, stageReportPath, workerStageHandoffPath, workerStageReportPath,
} from './run.mjs';

export const REPORT_SECTIONS = ['完成内容', '验证证据', '遗留问题', '交接说明'];
export const HANDOFF_FIELDS = ['stage', 'status', 'summary', 'files_changed', 'decisions', 'checks', 'known_issues', 'next_stage_notes'];

export function validateHandoff(handoff, stageId) {
  const errors = [];
  if (!handoff || typeof handoff !== 'object') return { ok: false, errors: ['handoff 不存在或不是 JSON 对象'] };
  for (const f of HANDOFF_FIELDS) {
    if (!(f in handoff)) errors.push(`handoff 缺少字段 ${f}`);
  }
  if (handoff.stage !== stageId) errors.push(`handoff.stage=${handoff.stage}，应为 ${stageId}`);
  if (handoff.status !== 'done') errors.push(`handoff.status=${handoff.status}，应为 done（blocked 表示任务未完成）`);
  if (typeof handoff.summary !== 'string' || handoff.summary.trim().length < 10) errors.push('handoff.summary 过短或缺失');
  if (typeof handoff.summary === 'string' && handoff.summary.length > 4000) errors.push('handoff.summary 超过 4000 字符');
  for (const f of ['files_changed', 'decisions', 'checks', 'known_issues']) {
    if (f in handoff && !Array.isArray(handoff[f])) errors.push(`handoff.${f} 必须是数组`);
  }
  if (Array.isArray(handoff.checks)) {
    for (const [i, c] of handoff.checks.entries()) {
      if (!c || typeof c !== 'object') errors.push(`handoff.checks[${i}] 必须是对象`);
      else if (typeof c.command !== 'string' || typeof c.exit_code !== 'number') {
        errors.push(`handoff.checks[${i}] 需要 { command: string, exit_code: number }`);
      }
    }
  }
  if (typeof handoff.next_stage_notes !== 'string') errors.push('handoff.next_stage_notes 必须是字符串');
  return { ok: errors.length === 0, errors };
}

export function validateReport(report, { maxChars = 40000 } = {}) {
  const errors = [];
  if (typeof report !== 'string' || report.trim().length < 150) {
    return { ok: false, errors: ['阶段报告缺失或过短（至少 150 字符）'] };
  }
  for (const section of REPORT_SECTIONS) {
    const re = new RegExp(`^##\\s+${section}\\s*$`, 'm');
    if (!re.test(report)) errors.push(`阶段报告缺少章节：## ${section}`);
  }
  if (report.length > maxChars) errors.push(`阶段报告超过 ${maxChars} 字符上限`);
  return { ok: errors.length === 0, errors };
}

export function substituteTokens(text, { kit, workspace, run }) {
  return String(text)
    .replaceAll('{kit}', kit)
    .replaceAll('{workspace}', workspace)
    .replaceAll('{run}', run);
}

async function listFilesRecursive(root) {
  const out = [];
  async function walk(dir) {
    let entries;
    try { entries = await fsp.readdir(dir, { withFileTypes: true }); } catch { return; }
    for (const e of entries) {
      const abs = path.join(dir, e.name);
      if (e.isDirectory()) {
        if (e.name === 'node_modules' || e.name === '.git') continue;
        await walk(abs);
      } else if (e.isFile()) out.push(relPosix(root, abs));
    }
  }
  await walk(root);
  return out;
}

/** 校验 PNG 签名、尺寸与文件大小；防止空文件/文本改名/纯色小图冒充 QA 截图。 */
async function pngImageInfo(file) {
  try {
    const st = await fsp.stat(file);
    if (!st.isFile() || st.size < 4096) return { ok: false, reason: `大小 ${st.size}` };
    const fh = await fsp.open(file, 'r');
    const head = Buffer.alloc(24);
    await fh.read(head, 0, 24, 0);
    await fh.close();
    if (head.subarray(0, 8).toString('hex') !== '89504e470d0a1a0a') return { ok: false, reason: '非 PNG 签名' };
    const width = head.readUInt32BE(16);
    const height = head.readUInt32BE(20);
    return { ok: true, width, height, size: st.size };
  } catch (e) {
    return { ok: false, reason: e.message };
  }
}

/**
 * 运行阶段门。注意：写范围检查由调用方传入 scopeChanges（worker 相对快照的改动）。
 * 门里的命令由编排器独立重跑，不依赖 worker 自报。
 */
export async function runGate({
  stage,
  paths,
  config,
  workspace,
  scopeChanges = null,
  gateLogTag = null,
  commandTimeoutSec = null,
}) {
  const checks = [];
  const add = (kind, name, passed, detail = '') => checks.push({ kind, name, passed: Boolean(passed), detail: truncate(String(detail || ''), 6000) });
  const ws = workspace || paths.workspace;
  const timeoutSec = Math.max(10, commandTimeoutSec ?? config?.limits?.gateCommandTimeoutSec ?? 600);
  const maxReportChars = config?.limits?.maxReportChars ?? 40000;

  // worker 把报告/handoff 写在工作区 .orchestrator/ 下（sandbox 可写）；门禁读取并复制到
  // 运行目录作为归档证据。绝不能用上一次尝试遗留的归档文件来冒充本次输出。
  const workerPaths = {
    report: workerStageReportPath({ workspace: ws }, stage.id),
    handoff: workerStageHandoffPath({ workspace: ws }, stage.id),
  };
  const archivePaths = {
    report: stageReportPath({ ...paths, workspace: ws }, stage.id),
    handoff: stageHandoffPath({ ...paths, workspace: ws }, stage.id),
  };
  for (const key of ['handoff', 'report']) {
    try {
      if (exists(workerPaths[key])) {
        await fsp.mkdir(path.dirname(archivePaths[key]), { recursive: true });
        await fsp.copyFile(workerPaths[key], archivePaths[key]);
      }
    } catch { /* 归档失败不影响下面的校验结论 */ }
  }

  // 1) handoff
  let handoff = null;
  try { handoff = await readJson(workerPaths.handoff, null); } catch { /* invalid JSON */ }
  const h = validateHandoff(handoff, stage.id);
  add('handoff', 'handoff.json 合同', h.ok, h.errors.join('；'));

  // 2) report
  const report = await readText(workerPaths.report, '');
  const r = validateReport(report, { maxChars: maxReportChars });
  add('report', '阶段报告结构', r.ok, r.errors.join('；'));

  // 3) required files
  for (const rel of stage.gate?.requiredFiles || []) {
    let ok = false;
    let detail = '';
    try {
      const full = path.resolve(ws, rel);
      const st = await fsp.stat(full);
      if (st.isDirectory()) {
        const entries = await fsp.readdir(full);
        ok = entries.length > 0;
        detail = `目录条目数 ${entries.length}`;
      } else {
        ok = st.size > 0;
        detail = `大小 ${st.size} 字节`;
      }
    } catch (err) {
      detail = `缺失：${rel}`;
    }
    add('requiredFiles', `必需文件 ${rel}`, ok, detail);
  }

  // 4) globs
  const needFileList = (stage.gate?.globs?.length || 0) + (stage.gate?.imageRules?.length || 0) > 0;
  const allFiles = needFileList ? await listFilesRecursive(ws) : [];
  for (const pattern of stage.gate?.globs || []) {
    const hits = allFiles.filter((f) => matchGlob(f, pattern));
    add('globFiles', `文件模式 ${pattern}`, hits.length > 0, hits.length ? `命中 ${hits.length} 个：${hits.slice(0, 6).join(', ')}${hits.length > 6 ? ' …' : ''}` : '没有匹配的文件');
  }

  // 图片规则：要求真实有效 PNG 达到数量/尺寸/大小门槛（例如视觉 QA 至少 8 张）。
  for (const rule of stage.gate?.imageRules || []) {
    const hits = allFiles.filter((f) => matchGlob(f, rule.pattern));
    const valid = [];
    for (const f of hits) {
      const info = await pngImageInfo(path.join(ws, f));
      if (info.ok && info.width >= (rule.minWidth || 1) && info.height >= (rule.minHeight || 1) && info.size >= (rule.minBytes || 1)) valid.push(`${f}(${info.width}×${info.height})`);
    }
    add('imageRules', `有效 PNG ${rule.pattern} ≥ ${rule.minCount || 1} 张（宽高≥${rule.minWidth || 1}）`, valid.length >= (rule.minCount || 1),
      `有效 ${valid.length} / 匹配 ${hits.length}：${valid.slice(0, 6).join(', ')}`);
  }

  // 5) doc content markers
  for (const spec of stage.gate?.docContains || []) {
    const content = await readText(path.resolve(ws, spec.path), '');
    const missing = (spec.all || []).filter((m) => !content.includes(m));
    add('docContains', `文档标记 ${spec.path}`, missing.length === 0, missing.length ? `缺少：${missing.join(' | ')}` : (spec.desc || '全部标记存在'));
  }

  // 6) write scope
  if (stage.strictWrites && Array.isArray(scopeChanges)) {
    const violations = scopeChanges.filter((c) => !inScope(c.path, stage.writes || []));
    add('scope', '工作区写范围', violations.length === 0,
      violations.length ? violations.slice(0, 30).map((v) => `${v.change} ${v.path}`).join('；') + (violations.length > 30 ? ` …共 ${violations.length} 项` : '') : `改动 ${scopeChanges.length} 项，均在允许范围`);
  }

  // 验收标准在阶段 00 定稿后被锁定；后续阶段（包括修复/返工）不得改动，以免“改标准代替修产品”。
  if (stage.id !== '00-charter' && Array.isArray(scopeChanges)) {
    const locked = scopeChanges.filter((c) => c.path === 'docs/ACCEPTANCE.md');
    add('lockedFiles', '验收标准 docs/ACCEPTANCE.md 未被改动', locked.length === 0,
      locked.length ? '检测到对已锁定验收标准的改动；必须恢复原内容，并通过产品修复满足标准' : '未改动');
  }

  // 7) commands
  const logs = [];
  for (const [i, raw] of (stage.gate?.commands || []).entries()) {
    const command = substituteTokens(raw, { kit: paths.kitRoot, workspace: ws, run: paths.root });
    const logPath = path.join(paths.logs, `${gateLogTag || stage.id}.gate-${i + 1}.log`);
    // 门禁命令（test/build/e2e 等）不需要模型凭据；剥离常见模型 API key，减少日志/脚本泄露面。
    // worker 进程仍需要凭据调用模型，无法从它自身环境中隐藏，见 docs/COST_CONTROL.md §7。
    const gateEnv = { ...process.env };
    for (const key of [
      'DEEPSEEK_API_KEY', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY',
      'OPENROUTER_API_KEY', 'DASHSCOPE_API_KEY', 'MOONSHOT_API_KEY', 'AZURE_OPENAI_API_KEY',
    ]) delete gateEnv[key];
    const res = await runShell(command, {
      cwd: ws,
      timeoutMs: timeoutSec * 1000,
      logPath,
      env: { ...gateEnv, ORCHESTRATOR: '1', ORCHESTRATOR_STAGE: stage.id, CI: process.env.CI || '1' },
    });
    const ok = res.exitCode === 0 && !res.timedOut;
    add('command', `命令 ${command}`, ok, `exit=${res.exitCode}${res.timedOut ? '（超时）' : ''}，${res.durationMs}ms；日志：${logPath}\n${truncate(res.output, 2500)}`);
    logs.push({ command, exitCode: res.exitCode, timedOut: res.timedOut, durationMs: res.durationMs, logPath });
  }

  const passed = checks.every((c) => c.passed);
  return { stage: stage.id, checkedAt: nowIso(), passed, checks, commandLogs: logs };
}

export function summarizeGateFailures(gateResult, maxChars = 5000) {
  if (!gateResult || gateResult.passed) return '';
  const failed = (gateResult.checks || []).filter((c) => !c.passed);
  const text = failed.map((c) => `[${c.kind}] ${c.name}\n${c.detail}`).join('\n\n');
  return truncate(text, maxChars);
}
