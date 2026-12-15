// 交付物B 静态与入口自测：渐进加载、DAG、种子覆盖、CLI 帮助、doctor、skill 安装。
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import {
  KIT_ROOT, ORCH, tmpDir, runCli, stateOf, readJson, writeJson,
} from './helpers.mjs';
import { loadStages } from '../lib/stages.mjs';
import { initRun } from '../lib/run.mjs';
import { loadRunConfig } from '../lib/config.mjs';
import { buildStagePrompt } from '../lib/prompts.mjs';

function read(rel) {
  return fs.readFileSync(path.join(KIT_ROOT, rel), 'utf8');
}
function walk(dir, acc = []) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) walk(p, acc); else acc.push(p);
  }
  return acc;
}

test('SKILL.md 有合法 frontmatter，入口文件存在', () => {
  const skill = read('SKILL.md');
  const m = skill.match(/^---\n([\s\S]*?)\n---/);
  assert.ok(m, 'SKILL.md 缺少 YAML frontmatter');
  assert.match(m[1], /^name:\s*shenzhen-ai-orchestrator\s*$/m);
  assert.match(m[1], /^description:\s*\S.{40,}/m);
  for (const rel of ['INDEX.md', 'START-HERE.md', 'README.md', 'orchestrator.mjs', 'checks/verify-delivery.mjs']) {
    assert.ok(fs.existsSync(path.join(KIT_ROOT, rel)), `缺少 ${rel}`);
  }
});

test('阶段 DAG 完整：12 个阶段、依赖/并行/写范围/门禁约定', async () => {
  const stages = await loadStages();
  const ids = stages.map((s) => s.id);
  assert.deepEqual(ids, [
    '00-charter', '10-foundation', '20-simulation', '30-art', '40-gameplay-ui', '50-integration-content',
    '60a-functional-qa', '60b-visual-ux-qa', '70-remediation', '80-platform-package', '90-final-verify', '95-delivery',
  ]);
  const byId = Object.fromEntries(stages.map((s) => [s.id, s]));
  for (const s of stages) {
    assert.ok(!('delegation' in s), `${s.id} 不应提供子代理放开字段`);
    for (const dep of s.dependsOn) assert.ok(byId[dep], `${s.id} 依赖未知阶段 ${dep}`);
  }
  assert.equal(byId['60a-functional-qa'].parallelGroup, 'qa');
  assert.equal(byId['60b-visual-ux-qa'].parallelGroup, 'qa');
  assert.equal(byId['60b-visual-ux-qa'].gate.imageRules?.[0]?.minCount, 8);
  assert.equal(byId['60a-functional-qa'].gate.imageRules?.[0]?.minCount, 2);
  assert.ok(!byId['60a-functional-qa'].writes.some((w) => byId['60b-visual-ux-qa'].writes.includes(w)));
  assert.deepEqual(byId['70-remediation'].dependsOn.sort(), ['60a-functional-qa', '60b-visual-ux-qa']);
  assert.equal(byId['90-final-verify'].finalVerification, true);
  assert.equal(byId['90-final-verify'].repairs, 0);
  assert.deepEqual(byId['95-delivery'].dependsOn, ['90-final-verify']);
  assert.ok(byId['30-art'].dependsOn.includes('20-simulation'));
  assert.ok(byId['80-platform-package'].gate.globs.includes('release/ShenzhenAI-*-win-*.zip'));
  assert.ok(byId['80-platform-package'].gate.globs.includes('release/ShenzhenAI-*-linux-*.tar.gz'));
  assert.ok(byId['80-platform-package'].gate.globs.includes('release/ShenzhenAI-*-android.apk'));
  assert.ok(byId['90-final-verify'].gate.docContains[0].all.includes('VERDICT: PASS'));
  assert.ok(byId['90-final-verify'].gate.commands.some((c) => c.includes('verify-delivery.mjs') && c.includes('--phase core')));
  assert.ok(JSON.stringify(byId['50-integration-content'].gate.commands).includes('npm run e2e'));
  assert.ok(JSON.stringify(byId['50-integration-content'].gate.commands).includes('npm run verify:content'));
  assert.ok(JSON.stringify(byId['80-platform-package'].gate.commands).includes('npm run verify:release'));
  assert.ok(byId['95-delivery'].gate.commands.some((c) => c.includes('verify-delivery.mjs')));
  // 种子文件齐全
  for (const f of ['PRODUCT_BRIEF.md', 'GAMEPLAY_SPEC.md', 'ART_DIRECTION.md', 'TECH_AND_ACCEPTANCE.md']) {
    assert.ok(fs.existsSync(path.join(KIT_ROOT, 'seed', f)), `缺少种子 ${f}`);
  }
  // 所有阶段任务书存在
  for (const s of stages) assert.ok(fs.existsSync(path.join(KIT_ROOT, 'orchestration', 'prompts', s.prompt)));
});

test('阶段提示按需构建且不超过上限、不残留占位 token', async (t) => {
  const base = tmpDir('b-kit-prompt-');
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const dir = path.join(base, 'run');
  const { paths, state } = await initRun({ runDir: dir });
  const config = await loadRunConfig(paths.root);
  const stages = await loadStages();
  for (const stage of stages) {
    const r = await buildStagePrompt({ stage, paths, config, state, attempt: 1, kind: 'initial' });
    assert.ok(r.chars <= config.limits.maxPromptChars, `${stage.id} 提示超长：${r.chars}`);
    assert.ok(r.chars > 2000, `${stage.id} 提示过短`);
    const leftovers = [...new Set(r.prompt.match(/\{[a-zA-Z_][a-zA-Z0-9_]*\}/g) || [])];
    assert.deepEqual(leftovers, [], `${stage.id} 残留未替换占位：${leftovers.join(',')}`);
    assert.match(r.prompt, /^# 阶段任务书：/);
    assert.match(r.prompt, /子代理/);
    assert.ok(r.prompt.includes('## 输出契约（必须执行）'));
  }
  // 单独阶段卡不应包含其他阶段的专属标题（防止把全部任务书塞进每个会话）
  const p0 = fs.readFileSync(path.join(KIT_ROOT, 'orchestration/prompts/00-charter.md'), 'utf8');
  assert.ok(!p0.includes('# 阶段 80'));
  assert.ok(p0.includes('## 输出（写入工作区）') || p0.includes('输出'));
});

test('游戏需求种子与编排要求被覆盖（防需求缩水）', () => {
  const seed = ['PRODUCT_BRIEF.md', 'GAMEPLAY_SPEC.md', 'ART_DIRECTION.md', 'TECH_AND_ACCEPTANCE.md']
    .map((f) => read('seed/' + f)).join('\n');
  const prompts = fs.readdirSync(path.join(KIT_ROOT, 'orchestration/prompts'))
    .filter((f) => f.endsWith('.md')).map((f) => fs.readFileSync(path.join(KIT_ROOT, 'orchestration/prompts', f), 'utf8')).join('\n');
  const combined = seed + '\n' + prompts;
  for (const term of [
    '星露谷', '像素', '深圳', 'Windows', 'Android', 'Linux', '城市大脑', '独立 QA', 'VERDICT: PASS',
    'CRITICAL_BLOCKERS: 0', 'release/ShenzhenAI-1.0.0-win-x64.zip', 'release/ShenzhenAI-1.0.0-linux-x64.tar.gz',
    'release/ShenzhenAI-1.0.0-android.apk', '子代理', 'workflow', 'token', '顶层会话', '并行', '自动通关', '防软锁',
    'npm run verify:content', 'npm run e2e', 'npm run simulate', 'npm run verify:release',
  ]) {
    assert.ok(combined.includes(term), `种子/任务书缺少关键要求词：${term}`);
  }
  const payload = read('seed/GAMEPLAY_SPEC.md');
  for (const term of ['17 类', '12 项', '12 个', '5 位', '10 个主线任务', '6 个区县', '钓鱼']) {
    assert.ok(payload.includes(term), `玩法规格缺少：${term}`);
  }
});

test('CLI 帮助、未知命令与 verify-delivery 帮助可用', () => {
  const help = spawnSync(process.execPath, [ORCH, '--help'], { cwd: KIT_ROOT, encoding: 'utf8' });
  assert.equal(help.status, 0, help.stderr);
  for (const s of ['init', 'doctor', 'status', 'next', 'gate', 'run', 'unblock', 'install-skill']) {
    assert.ok(help.stdout.includes(s), `帮助缺少命令 ${s}`);
  }
  const unknown = spawnSync(process.execPath, [ORCH, 'definitely-not-a-command'], { cwd: KIT_ROOT, encoding: 'utf8' });
  assert.equal(unknown.status, 2);
  const vd = spawnSync(process.execPath, [path.join(KIT_ROOT, 'checks/verify-delivery.mjs'), '--help'], { cwd: KIT_ROOT, encoding: 'utf8' });
  assert.equal(vd.status, 0, vd.stderr);
  assert.ok(vd.stdout.includes('用法'));
});

test('install-skill 安装到临时项目并且 SKILL 可解析', (t) => {
  const base = tmpDir('b-skill-');
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  let r = runCli(['install-skill', '--scope', 'project', '--project-root', base]);
  assert.equal(r.code, 0, r.stderr + r.stdout);
  const dest = path.join(base, '.dsh', 'skills', 'shenzhen-ai-orchestrator');
  assert.ok(fs.existsSync(path.join(dest, 'SKILL.md')));
  assert.ok(fs.existsSync(path.join(dest, 'orchestrator.mjs')));
  assert.ok(fs.existsSync(path.join(dest, 'seed', 'GAMEPLAY_SPEC.md')));
  const skill = fs.readFileSync(path.join(dest, 'SKILL.md'), 'utf8');
  assert.match(skill, /^---\n[\s\S]*name:\s*shenzhen-ai-orchestrator[\s\S]*\n---/);
  const h = spawnSync(process.execPath, [path.join(dest, 'orchestrator.mjs'), '--help'], { cwd: dest, encoding: 'utf8' });
  assert.equal(h.status, 0, h.stderr);
  // 安装副本应是完整可自检的（不是缺 EVAL/tests 的半份套件）
  const ck = spawnSync(process.execPath, [path.join(dest, 'checks', 'check-kit.mjs')], { cwd: dest, encoding: 'utf8' });
  assert.equal(ck.status, 0, (ck.stdout + '\n' + ck.stderr).slice(-2500));
  // 非 --force 不覆盖
  r = runCli(['install-skill', '--scope', 'project', '--project-root', base]);
  assert.notEqual(r.code, 0);
  r = runCli(['install-skill', '--scope', 'project', '--project-root', base, '--force']);
  assert.equal(r.code, 0, r.stderr);
});

test('doctor 能发现可用 DSH CLI，且不泄露密钥值', (t) => {
  const base = tmpDir('b-doctor-');
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const stub = path.join(base, 'fake-cli.mjs');
  fs.writeFileSync(stub, "console.log('Usage: fake dsh headless --help'); process.exit(0);\n");
  const secret = 'fixture-test-secret-do-not-print-0123456789';
  const env = { ...process.env, DSH_CLI: stub, DEEPSEEK_API_KEY: secret, DSH_NODE_EXECUTABLE: '', DSH_INSTALL_DIR: '' };
  const r = spawnSync(process.execPath, [ORCH, 'doctor', '--json'], { cwd: KIT_ROOT, env, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr + r.stdout);
  assert.ok(!r.stdout.includes(secret) && !r.stderr.includes(secret), 'doctor 泄露了密钥值');
  const report = JSON.parse(r.stdout);
  assert.equal(report.dsh.found, true);
  assert.equal(report.dsh.source, 'env.DSH_CLI');
  assert.equal(report.dsh.helpExitCode, 0);
  assert.equal(report.node.ok, true);
  assert.equal(report.autoReady, true);
  assert.ok(Array.isArray(report.credentials));
  assert.ok(report.manualMode.includes('next --run'));
});

test('doctor --run 按运行的真实工作区检查 .env（不是运行根目录），且仍不泄露密钥', (t) => {
  const base = tmpDir('b-doctor-run-');
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const runDir = path.join(base, 'run');
  const init = runCli(['init', '--run', runDir]);
  assert.equal(init.code, 0, init.stderr + init.stdout);
  const secret = 'fixture-workspace-secret-do-not-print-777777';
  fs.writeFileSync(path.join(runDir, 'workspace', '.env'), `DEEPSEEK_API_KEY=${secret}\n`);
  const stub = path.join(base, 'fake-cli.mjs');
  fs.writeFileSync(stub, "console.log('Usage: fake dsh headless --help'); process.exit(0);\n");
  const env = { ...process.env, DSH_CLI: stub, DEEPSEEK_API_KEY: '', DSH_NODE_EXECUTABLE: '', DSH_INSTALL_DIR: '' };
  const r = spawnSync(process.execPath, [ORCH, 'doctor', '--json', '--run', runDir], { cwd: KIT_ROOT, env, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr + r.stdout);
  assert.ok(!r.stdout.includes(secret) && !r.stderr.includes(secret), 'doctor 泄露了 .env 中的密钥');
  const report = JSON.parse(r.stdout);
  assert.equal(path.resolve(report.checkedWorkspace), path.join(runDir, 'workspace'));
  assert.equal(report.autoReady, true);
  const fileHint = report.credentials.find((c) => c.name.includes(path.join('workspace', '.env')));
  assert.ok(fileHint && fileHint.present === true, '应识别工作区 .env 中的凭据');
});

test('init --provider opencode-go 写入 provider 预设，doctor --run 识别 DSH 凭据存储中的 OPENCODE_GO_API_KEY', (t) => {
  const base = tmpDir('b-provider-ocgo-');
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const dshHome = path.join(base, 'dsh-home');
  fs.mkdirSync(dshHome, { recursive: true });
  const secret = 'fixture-ocgo-secret-do-not-print-888888';
  fs.writeFileSync(path.join(dshHome, '.credentials.yaml'),
    `version: 1\nrefs:\n  OPENCODE_GO_API_KEY: ${secret}\nrecords: {}\n`);
  const runDir = path.join(base, 'run');
  const init = runCli(['init', '--run', runDir, '--provider', 'opencode-go'], {
    env: { ...process.env, DSH_HOME: dshHome, DEEPSEEK_API_KEY: '' },
  });
  assert.equal(init.code, 0, init.stderr + init.stdout);
  const cfg = JSON.parse(fs.readFileSync(path.join(runDir, 'config.json'), 'utf8'));
  assert.deepEqual(cfg.dsh.credentialRefs, ['OPENCODE_GO_API_KEY']);
  assert.ok(cfg.dsh.extraArgs.some((a) => a.includes('opencode-go.headless.patch.yml')), '应写入 --patch 覆盖');

  const stub = path.join(base, 'fake-cli.mjs');
  fs.writeFileSync(stub, "console.log('Usage: fake dsh headless --help'); process.exit(0);\n");
  const env = {
    ...process.env, DSH_HOME: dshHome, DSH_CLI: stub, DEEPSEEK_API_KEY: '',
    DSH_NODE_EXECUTABLE: '', DSH_INSTALL_DIR: '',
  };
  const r = runCli(['doctor', '--json', '--run', runDir], { env });
  assert.equal(r.code, 0, r.stderr + r.stdout);
  assert.ok(!r.stdout.includes(secret) && !r.stderr.includes(secret), 'doctor 泄露了 DSH 凭据存储中的值');
  const report = JSON.parse(r.stdout);
  assert.deepEqual(report.credentialRefs, ['OPENCODE_GO_API_KEY']);
  assert.equal(report.autoReady, true);
  assert.match(report.dsh.command, /opencode-go\.headless\.patch\.yml/, 'resolveDsh 应把 {kit} 展开并传入 --patch');
  const storeHint = report.credentials.find((c) => c.ref === 'OPENCODE_GO_API_KEY' && c.source === 'dsh-credentials');
  assert.ok(storeHint && storeHint.present === true, '应识别 DSH 凭据存储中的 OPENCODE_GO_API_KEY');
});

test('交付物B 不包含伪装成游戏成品的 APK/EXE/安装包', () => {
  const files = walk(KIT_ROOT).filter((f) => !f.includes(`${path.sep}tests${path.sep}`));
  const bad = files.filter((f) => /\.(apk|exe|msi|appimage)$/i.test(f));
  assert.deepEqual(bad, [], '交付物B 自身不应带游戏平台二进制；它们应由后续会话生产');
});

test('init 默认拒绝覆盖已有运行，--force 才重建且不删除外部工作区', (t) => {
  const base = tmpDir('b-init-');
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const runDir = path.join(base, 'run');
  const ext = path.join(base, 'external-wake');
  fs.mkdirSync(ext, { recursive: true });
  fs.writeFileSync(path.join(ext, 'marker.txt'), 'keep me\n');
  let r = runCli(['init', '--run', runDir, '--workspace', ext]);
  assert.equal(r.code, 0, r.stderr + r.stdout);
  const first = stateOf(runDir);
  assert.equal(first.workspace, ext);
  assert.equal(first.status, 'initialized');
  // 写入一些状态，确认第二次 init 前不会丢
  const stateFile = path.join(runDir, 'state.json');
  const saved = JSON.parse(fs.readFileSync(stateFile, 'utf8'));
  saved.marker = 'must-survive';
  fs.writeFileSync(stateFile, JSON.stringify(saved, null, 2));
  r = runCli(['init', '--run', runDir, '--workspace', ext]);
  assert.equal(r.code, 2, '无 --force 的 init 应以用法错误退出');
  assert.equal(stateOf(runDir).marker, 'must-survive', '无 --force 时不得覆盖已有运行状态');
  // --force 重建，但不得删除外部工作区
  r = runCli(['init', '--run', runDir, '--workspace', ext, '--force']);
  assert.equal(r.code, 0, r.stderr + r.stdout);
  const rebuilt = stateOf(runDir);
  assert.equal(rebuilt.workspace, ext);
  assert.equal(rebuilt.marker, undefined);
  assert.ok(fs.existsSync(path.join(ext, 'marker.txt')), '外部工作区不应被 init --force 删除');
});

test('init 拒绝非空且没有 state.json 的目录（--force 也不清理用户文件）', (t) => {
  const base = tmpDir('b-init-unsafe-');
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const dir = path.join(base, 'not-a-run');
  fs.mkdirSync(path.join(dir, 'logs'), { recursive: true });
  fs.writeFileSync(path.join(dir, 'logs', 'user-report.txt'), 'important user data\n');
  for (const extra of [[], ['--force']]) {
    const r = runCli(['init', '--run', dir, ...extra]);
    assert.equal(r.code, 2, `应以用法错误退出（${extra.join(' ') || '无 --force'}），实际 ${r.code}\n${r.stdout}\n${r.stderr}`);
    assert.ok(fs.existsSync(path.join(dir, 'logs', 'user-report.txt')), '用户文件不得被删除');
    assert.ok(!fs.existsSync(path.join(dir, 'state.json')), '不得创建 state.json');
  }
});
