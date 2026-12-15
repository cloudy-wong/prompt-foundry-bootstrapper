#!/usr/bin/env node
// 交付物B · 套件结构检查（不是游戏最终校验；游戏校验见 verify-delivery.mjs）
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadStages, validateStages } from '../lib/stages.mjs';
import { DEFAULT_CONFIG, loadKitConfig } from '../lib/config.mjs';

const KIT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const results = [];
const check = (name, pass, detail = '') => results.push({ name, pass: Boolean(pass), detail });

function exists(rel) { return fs.existsSync(path.join(KIT, rel)); }
function read(rel) { return fs.readFileSync(path.join(KIT, rel), 'utf8'); }
function walk(dir, acc = []) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) { if (e.name === 'node_modules') continue; walk(p, acc); } else acc.push(p);
  }
  return acc;
}

const required = [
  'BRIEF.md', 'EVAL.md', 'STATE.md', 'manifest.json', 'SKILL.md', 'INDEX.md', 'START-HERE.md', 'README.md',
  'REVIEW_REPORT.md',
  'orchestrator.mjs', 'config/orchestrator.config.json', 'orchestration/stages.json', 'orchestration/prompts/_protocol.md',
  'config/providers/opencode-go.json', 'config/providers/opencode-go.headless.patch.yml',
  'seed/PRODUCT_BRIEF.md', 'seed/GAMEPLAY_SPEC.md', 'seed/ART_DIRECTION.md', 'seed/TECH_AND_ACCEPTANCE.md',
  'checks/verify-delivery.mjs', 'checks/check-kit.mjs', 'tests/fake-dsh.mjs', 'tests/helpers.mjs',
  'tests/orchestrator.test.mjs', 'tests/kit.test.mjs', 'docs/DESIGN_DECISIONS.md', 'docs/DSH_MECHANISMS.md',
  'docs/COST_CONTROL.md', 'docs/RUNBOOK.md', 'templates/REPORT_TEMPLATE.md', 'templates/HANDOFF_EXAMPLE.json',
  'examples/README.md',
];
for (const rel of required) {
  let ok = false;
  let detail = '';
  try {
    const st = fs.statSync(path.join(KIT, rel));
    ok = st.isFile() && st.size > 0;
    detail = st.isFile() ? `${st.size} 字节` : '不是文件';
  } catch { detail = '缺失'; }
  check(`必需文件：${rel}`, ok, detail);
}

// SKILL frontmatter
try {
  const skill = read('SKILL.md');
  const m = skill.match(/^---\n([\s\S]*?)\n---/);
  check('SKILL.md frontmatter 含 name=shenzhen-ai-orchestrator', Boolean(m && /^name:\s*shenzhen-ai-orchestrator\s*$/m.test(m[1])));
  check('SKILL.md description 存在且长度合理', Boolean(m && /^description:\s*\S.{40,500}/m.test(m[1])));
} catch (e) { check('SKILL.md 可读', false, e.message); }

// Stage config
let stages = [];
try {
  const raw = JSON.parse(read('orchestration/stages.json'));
  const v = validateStages(raw, KIT);
  check('stages.json 结构/依赖/环检测通过', v.errors.length === 0, v.errors.join('；'));
  stages = await loadStages(KIT);
  check('阶段数量为 12', stages.length === 12, `实际 ${stages.length}`);
  check('默认只有 qa 并行组', [...new Set(stages.filter((s) => s.parallelGroup).map((s) => s.parallelGroup))].join(',') === 'qa');
  check('阶段表不提供任何子代理放开字段', stages.every((s) => !('delegation' in s)));
  check('守卫硬禁止会话内子代理（不会因参数/配置放开）', read('lib/dsh.mjs').includes('禁止嵌套子代理'));
  check('90-final-verify 只读且为最终验收', stages.find((s) => s.id === '90-final-verify')?.finalVerification === true && stages.find((s) => s.id === '90-final-verify')?.repairs === 0);
  check('95-delivery 依赖 90 并调用 verify-delivery', stages.find((s) => s.id === '95-delivery')?.dependsOn.includes('90-final-verify') && stages.find((s) => s.id === '95-delivery')?.gate.commands.some((c) => c.includes('verify-delivery.mjs')));
  for (const s of stages) {
    check(`任务书存在：${s.id}`, exists(path.join('orchestration/prompts', s.prompt)));
    check(`写范围非空：${s.id}`, Array.isArray(s.writes) && s.writes.length > 0);
    check(`预算完整：${s.id}`, Number.isFinite(s.budget?.maxTokens) && Number.isFinite(s.budget?.maxSeconds) && Number.isFinite(s.budget?.maxToolCalls));
    for (const rel of s.resetOnAttempt || []) {
      const abs = path.posix.normalize(rel).replace(/\/$/, '');
      const covered = (s.writes || []).some((w) => {
        const ww = String(w).replace(/\/$/, '');
        return ww === abs || (String(w).endsWith('/') && abs.startsWith(ww + '/')) || rel.startsWith(String(w).replace(/\*+.*$/, ''));
      });
      check(`resetOnAttempt 位于写范围内：${s.id} → ${rel}`, covered);
    }
  }
  const pkg80 = stages.find((s) => s.id === '80-platform-package');
  for (const pattern of ['release/ShenzhenAI-*-win-*.zip', 'release/ShenzhenAI-*-linux-*.tar.gz', 'release/ShenzhenAI-*-android.apk']) {
    check(`阶段 80 要求产物：${pattern}`, pkg80?.gate.globs?.includes(pattern));
  }
} catch (e) { check('阶段配置可加载', false, e.message); }

// Config
try {
  const cfg = await loadKitConfig();
  check('默认权限模式为 workspace-write', cfg.permissionMode === 'workspace-write');
  check('默认审批策略为 never', cfg.approvalPolicy === 'never');
  check('默认顶层会话上限 ≤ 24', cfg.limits.maxSessions <= 24, String(cfg.limits.maxSessions));
  check('配置不提供子代理/workflow 放开开关', !('delegationOverrides' in cfg.limits) && !('allowWorkflow' in cfg.limits) && !('defaultMaxChildren' in cfg.limits));
  check('默认串行（jobs=1）', cfg.jobs === 1);
  check('默认 prompt 上限 ≤ 30000', cfg.limits.maxPromptChars <= 30000);
  check('默认检查的凭据引用是 DEEPSEEK_API_KEY', Array.isArray(cfg.dsh.credentialRefs) && cfg.dsh.credentialRefs.includes('DEEPSEEK_API_KEY'));
  const preset = JSON.parse(read('config/providers/opencode-go.json'));
  check('opencode-go 预设使用 {kit} 的 --patch 并检查 OPENCODE_GO_API_KEY',
    preset.dsh?.extraArgs?.includes('--patch') && preset.dsh?.credentialRefs?.includes('OPENCODE_GO_API_KEY'));
  const overlay = read('config/providers/opencode-go.headless.patch.yml');
  check('opencode-go overlay 启用凭据插件并设置 apiKeyEnv', /id: credentials[\s\S]*?disabled: false/.test(overlay) && overlay.includes('OPENCODE_GO_API_KEY'));
} catch (e) { check('配置文件可读', false, e.message); }

// Seed coverage and minimum content requirements
try {
  const seed = ['PRODUCT_BRIEF.md', 'GAMEPLAY_SPEC.md', 'ART_DIRECTION.md', 'TECH_AND_ACCEPTANCE.md'].map((f) => read('seed/' + f)).join('\n');
  for (const term of ['星露谷', '深圳', 'Windows', 'Android', 'Linux', '城市大脑', 'CRITICAL_BLOCKERS: 0', '17 类', '12 项', '12 个', '5 位', '10 个主线任务', '6 个区县', '钓鱼', '独立 QA', 'release/ShenzhenAI-1.0.0-win-x64.zip', 'release/ShenzhenAI-1.0.0-linux-x64.tar.gz', 'release/ShenzhenAI-1.0.0-android.apk']) {
    check(`种子覆盖：${term}`, seed.includes(term));
  }
  const prompts = stages.map((s) => read(path.join('orchestration/prompts', s.prompt))).join('\n');
  const protocol = read('orchestration/prompts/_protocol.md');
  const orchestrationText = seed + '\n' + prompts + '\n' + protocol;
  for (const term of ['顶层会话', 'VERDICT: PASS', '子代理', 'workflow', 'token', '修复', '并行', '写范围', '不得']) {
    check(`协议/任务书覆盖：${term}`, orchestrationText.includes(term));
  }
  check('游戏最终校验脚本含真实归档/哈希/截图检查', ['SHA256SUMS', 'AndroidManifest.xml', 'ShenzhenAI', 'qa-visual', 'VERIFICATION.md'].every((x) => read('checks/verify-delivery.mjs').includes(x)));
} catch (e) { check('种子/任务书检查执行', false, e.message); }

// Manifest task_checks scripts exist
try {
  const manifest = JSON.parse(read('manifest.json'));
  check('manifest.route=FOUNDRY', manifest.route === 'FOUNDRY');
  check('manifest.task_checks 至少 1 条', Array.isArray(manifest.task_checks) && manifest.task_checks.length >= 1);
  for (const c of manifest.task_checks || []) {
    check(`task_check 声明完整：${c.name || '(无 name)'}`, Boolean(c.name && c.command));
    if (c.script) check(`task_check 脚本存在：${c.script}`, exists(c.script));
  }
} catch (e) { check('manifest.json 可读', false, e.message); }

// No platform binaries masquerading as game outputs in B
const bins = walk(KIT).filter((f) => /\.(apk|exe|msi|appimage|dmg)$/i.test(f));
check('套件内没有伪装成游戏产物的二进制（apk/exe/msi/appimage/dmg）', bins.length === 0, bins.slice(0, 5).map((f) => path.relative(KIT, f)).join(', '));

// CLI/help smoke (no model call)
try {
  const { spawnSync } = await import('node:child_process');
  const h = spawnSync(process.execPath, [path.join(KIT, 'orchestrator.mjs'), '--help'], { cwd: KIT, encoding: 'utf8' });
  check('orchestrator --help 可用', h.status === 0 && h.stdout.includes('run') && h.stdout.includes('install-skill'));
  const v = spawnSync(process.execPath, [path.join(KIT, 'checks/verify-delivery.mjs'), '--help'], { cwd: KIT, encoding: 'utf8' });
  check('verify-delivery --help 可用', v.status === 0);
} catch (e) { check('CLI 冒烟执行', false, e.message); }

let failed = 0;
console.log('== 交付物B · check-kit ==');
for (const r of results) {
  if (!r.pass) failed++;
  console.log(`${r.pass ? 'PASS' : 'FAIL'}  ${r.name}${r.detail ? `  — ${r.detail}` : ''}`);
}
console.log(`\n${results.length - failed}/${results.length} 项通过；${failed} 项失败。`);
process.exit(failed ? 1 : 0);
