// 交付物B · 阶段提示构建：只注入当前阶段上下文与交接摘要，不搬运历史对话。
import path from 'node:path';
import { KIT_ROOT, readText, readJson, truncate, byteLength, nowIso } from './util.mjs';
import {
  stageReportPath, stageHandoffPath, workerStageReportPath, workerStageHandoffPath,
} from './run.mjs';
import { effectiveBudget, effectivePermission } from './config.mjs';

export const PROTOCOL_FILE = path.join(KIT_ROOT, 'orchestration', 'prompts', '_protocol.md');

export function fillTokens(text, { paths, stage, kit = KIT_ROOT, seedDir = paths.seed }) {
  return String(text)
    .replaceAll('{kit}', kit)
    .replaceAll('{workspace}', paths.workspace)
    .replaceAll('{run}', paths.root)
    .replaceAll('{seed_dir}', seedDir)
    .replaceAll('{seed}', paths.seed)
    .replaceAll('{report}', workerStageReportPath(paths, stage.id))
    .replaceAll('{handoff}', workerStageHandoffPath(paths, stage.id))
    .replaceAll('{stage}', stage.id);
}

async function dependencySummaries({ stage, paths, perDepChars = 1400, maxDeps = 8 }) {
  const chunks = [];
  for (const dep of (stage.dependsOn || []).slice(0, maxDeps)) {
    let h = null;
    try { h = await readJson(stageHandoffPath(paths, dep), null); } catch { /* absent */ }
    if (!h) {
      chunks.push(`### ${dep}\n（未找到 handoff；若依赖未完成，请依据工作区现状并以任务书为准。）`);
      continue;
    }
    const text = [
      `- summary: ${h.summary || ''}`,
      `- files_changed: ${(h.files_changed || []).slice(0, 30).join(', ')}`,
      `- next_stage_notes: ${h.next_stage_notes || ''}`,
      h.known_issues?.length ? `- known_issues: ${(h.known_issues || []).slice(0, 8).join('；')}` : '',
      h.interfaces?.length ? `- interfaces: ${(h.interfaces || []).slice(0, 10).join('；')}` : '',
    ].filter(Boolean).join('\n');
    chunks.push(`### ${dep}\n${truncate(text, perDepChars)}`);
  }
  return chunks.join('\n\n');
}

function schemaReminder(handoffPath, reportPath, stageId, archiveHandoffPath, archiveReportPath) {
  return `## 输出契约（必须执行）

1. 阶段报告写入：\`${reportPath}\`
   - 必须包含以下四个二级标题（原样）：\`## 完成内容\`、\`## 验证证据\`、\`## 遗留问题\`、\`## 交接说明\`。
   - 建议 1000–6000 字符（不超过编排配置的报告上限）；写清结果、命令、证据路径与限制即可。
2. handoff 写入：\`${handoffPath}\`（UTF-8 JSON），结构：
\`\`\`json
{
  "stage": "${stageId}",
  "status": "done",
  "summary": "≤4000 字符，说明实际完成内容与关键结果",
  "files_changed": ["相对工作区的路径"],
  "decisions": ["关键取舍"],
  "interfaces": ["下阶段必须知道的接口/数据契约（可选）"],
  "checks": [{"command": "实际执行的命令", "exit_code": 0}],
  "known_issues": ["未解决项/未验证项"],
  "next_stage_notes": "给下一阶段的最小必要信息"
}
\`\`\`
3. 最终回复控制在 300 字以内：状态（done/blocked）、关键产物路径、实际运行的检查与结果、阻塞项（如有）。不要把文件全文粘进最终回复。
4. 若确实无法完成，仍要写报告与 handoff，但把 \`status\` 设为 \`"blocked"\`，并在报告与 \`known_issues\` 里写清具体阻塞与所需条件；不要伪造通过。

绝对路径提示：工作区=${'{WORKSPACE}'}；运行目录=${'{RUN}'}；阶段报告=${reportPath}；handoff=${handoffPath}。
这两个文件位于你的工作区内（下面的 .orchestrator 忽略目录），因此在 workspace-write 沙箱中也可写；编排器会在门禁时把它们复制到运行目录归档：${archiveReportPath}、${archiveHandoffPath}。请直接写上面的工作区路径，不要只写归档路径。`;
}

/**
 * 构建某阶段、某次尝试的完整任务提示。
 * 上下文只包含：运行事实、依赖 handoff 摘要、失败门摘要（若修复）、协议、任务书。
 */
export async function buildStagePrompt({ stage, paths, config, state, attempt, kind = 'initial', gateFailure = null }) {
  const maxChars = config?.limits?.maxPromptChars ?? 30000;
  const protocol = await readText(PROTOCOL_FILE, '');
  if (!protocol) throw new Error(`缺少通用执行协议：${PROTOCOL_FILE}`);
  const card = await readText(path.join(KIT_ROOT, 'orchestration', 'prompts', stage.prompt), '');
  if (!card) throw new Error(`缺少阶段任务书：${stage.prompt}`);
  const budget = effectiveBudget(stage, config);
  const reportPath = stageReportPath(paths, stage.id);
  const handoffPath = stageHandoffPath(paths, stage.id);
  const workerReportPath = workerStageReportPath(paths, stage.id);
  const workerHandoffPath = workerStageHandoffPath(paths, stage.id);
  const permission = effectivePermission(stage, config);
  const delegationLine = '禁止使用任何会话内子代理（subagent/subagent_fork）与 workflow/ralph/connector_subagent；它们会绕过本会话的 token/tool 守卫。必须在本会话内直接完成；需要多智能体时由编排器另开独立顶层会话（并各自计入预算）。';

  const baseHeader = `# 阶段任务书：${stage.id} · ${stage.title}

> 你是由交付物B编排器新启动的顶层执行会话（fresh top-level session）。你没有此前会话的对话记忆，所有上下文以磁盘文件与下列摘要为准。
> 任务性质：第 ${attempt} 次尝试（${kind === 'repair' ? '修复上次未通过门禁的尝试' : kind === 'rework' ? '最终验收失败后的返工' : '首次执行'}）。
> 时间：${nowIso()}

## 本次运行上下文

- 工作区（你的 cwd）：\`${paths.workspace}\`
- 运行目录：\`${paths.root}\`
- 种子目录：\`${paths.seed}\`
- 阶段报告（写到，工作区内）：\`${workerReportPath}\`（由编排器归档为 \`${reportPath}\`）
- handoff（写到，工作区内）：\`${workerHandoffPath}\`（由编排器归档为 \`${handoffPath}\`）
- 允许修改的工作区范围（写范围）：${(stage.writes || []).map((w) => `\`${w}\``).join('、') || '（无）'}
- 权限模式：\`${permission}\`；审批策略：\`${config.approvalPolicy || 'never'}\`
- 子代理策略：${delegationLine}
- 预算上限：token ≤ ${budget.maxTokens}；时长 ≤ ${budget.maxSeconds}s；工具调用 ≤ ${budget.maxToolCalls}（自动模式下由编排器实时监控，超限会终止本会话并阻断）
- 阶段进程退出判定：必须正常完成并写出报告与 handoff；不要依赖用户在线回答问题。
- 令牌与上下文卫生：不要整段读取大文件或日志；优先用针对性读取与检索；同一个检查不要无意义重复运行；不要调用 workflow/ralph；不要把本提示或文件全文重复粘贴到最终回复。

## 依赖阶段交接摘要

`;

  const repairContext = kind === 'repair' || kind === 'rework'
    ? `## 上次尝试未通过的原因（必须优先处理）

${gateFailure ? truncate(gateFailure, 4500) : '（无门禁失败摘要；请检查上一次报告与 handoff）'}

请只做针对性的最小修复，修复后重新运行受影响检查，并更新报告与 handoff。不要为了让门通过而删除/放宽验收项或测试。

`
    : '';

  const finalReworkNote = (stage.id === '70-remediation' && (state?.finalCycles || 0) > 0)
    ? `## 最终验收返工提示

本运行已进入最终验收返工周期（第 ${state.finalCycles} 次）。请先读取 \`${paths.workspace}/docs/VERIFICATION.md\`，优先修复其中 \`CRITICAL_BLOCKERS\` 与阻断项；不要改动之前的验收标准。修复完成后重新跑核心检查并更新 handoff。
`
    : '';

  const outputReminder = schemaReminder(workerHandoffPath, workerReportPath, stage.id, handoffPath, reportPath)
    .replaceAll('{WORKSPACE}', paths.workspace)
    .replaceAll('{RUN}', paths.root);

  const renderedProtocol = fillTokens(protocol, { paths, stage });
  const renderedCard = fillTokens(card, { paths, stage });

  const assemble = async (perDepChars) => {
    const deps = await dependencySummaries({ stage, paths, perDepChars });
    const text = [
      baseHeader, deps, '',
      repairContext,
      finalReworkNote,
      '---\n\n', renderedProtocol,
      '\n\n---\n\n', renderedCard,
      '\n\n---\n\n', outputReminder,
    ].join('');
    return text;
  };

  let prompt = '';
  for (const perDepChars of [1400, 700, 0]) {
    prompt = await assemble(perDepChars);
    if (prompt.length <= maxChars) break;
  }
  if (prompt.length > maxChars) {
    throw new Error(`阶段 ${stage.id} 的任务提示超过上限 ${maxChars} 字符（实际 ${prompt.length}）。请精简任务书 ${stage.prompt} 或协议。`);
  }
  return { prompt, reportPath, handoffPath, promptBytes: byteLength(prompt), chars: prompt.length };
}

export function promptPath(paths, stageId, attempt) {
  return path.join(paths.prompts, `${stageId}.a${attempt}.md`);
}

/** 手动模式：给出“新建顶层会话后发送什么”的粘贴指令。 */
export function manualKickoff({ promptFile, workspace, stage, attempt }) {
  return [
    `请新建一个 DSH 顶层会话（工作目录：${workspace}）。`,
    '在新会话中发送下面这句话（整段复制）：',
    '',
    `请读取并完整执行阶段任务书 ${promptFile} ，不要只给计划；按其中的输出契约写入阶段报告与 handoff，最终只回复 300 字以内摘要。`,
    '',
    `（阶段 ${stage.id}，第 ${attempt} 次尝试。该会话是独立的新顶层会话；不要在本会话里继续累积上下文。）`,
  ].join('\n');
}
