// 交付物B 动态自测：假 DSH 全流程、守卫、修复、并行、手动模式、最终返工循环。
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  KIT_ROOT, tmpDir, runCli, setFakeDsh, writeScenario, envFor, stateOf, readLog, readJson,
  buildFullScenario, runFakeSession, FAKE_DSH, ARTIFACTS,
} from './helpers.mjs';
import { selectBatch, scopesOverlap } from '../lib/runner.mjs';
import { prepareAttempt, createPersister } from '../lib/runner.mjs';
import { loadStages } from '../lib/stages.mjs';
import { runPaths, loadState } from '../lib/run.mjs';
import { loadRunConfig } from '../lib/config.mjs';

function initRunDir(t, prefix = 'b-flow-') {
  const base = tmpDir(prefix);
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const runDir = path.join(base, 'run');
  const r = runCli(['init', '--run', runDir]);
  assert.equal(r.code, 0, r.stdout + '\n' + r.stderr);
  return { base, runDir };
}

function setupScenario(base, runDir, scenario, configMutator = null) {
  const scenarioPath = writeScenario(base, scenario);
  const logPath = path.join(base, 'fake-dsh.log');
  setFakeDsh(runDir, scenarioPath, logPath);
  if (configMutator) {
    const file = path.join(runDir, 'config.json');
    const cfg = readJson(file, {});
    configMutator(cfg);
    fs.writeFileSync(file, JSON.stringify(cfg, null, 2) + '\n');
  }
  return { scenarioPath, logPath, env: envFor(scenarioPath, logPath) };
}

function docFiles() {
  return buildFullScenario().stages['00-charter'].attempts[0].files;
}

test('全流程仿真：12 个全新顶层会话通过全部阶段门，QA 并行且写范围正确', { timeout: 360000 }, (t) => {
  const { base, runDir } = initRunDir(t);
  const scenario = buildFullScenario({ qaDelayMs: 550, token: 900 });
  const { scenarioPath, logPath, env } = setupScenario(base, runDir, scenario);

  // 清空缓存类环境变量，验证自动模式把 worker 缓存默认注入到工作区 .cache 下
  const workerEnv = { ...env, npm_config_cache: '', PLAYWRIGHT_BROWSERS_PATH: '', GRADLE_USER_HOME: '' };
  const r = runCli(['run', '--run', runDir, '--jobs', '2'], { env: workerEnv, timeoutMs: 330000 });
  assert.equal(r.code, 0, `run 退出码 ${r.code}\nSTDOUT:\n${r.stdout}\nSTDERR:\n${r.stderr}`);

  const st = stateOf(runDir);
  assert.equal(st.status, 'completed');
  assert.equal(st.finalCycles, 0);
  assert.equal(st.budgets.sessionsStarted, 12);
  assert.equal(st.budgets.tokensUsed, 12 * 900);
  assert.equal(st.budgets.childAgents, 0);
  for (const [id, ss] of Object.entries(st.stages)) {
    assert.equal(ss.status, 'done', `阶段 ${id} 未完成`);
    assert.equal(ss.attempts.length, 1, `阶段 ${id} 尝试次数异常`);
    assert.ok(ss.gate?.passed, `阶段 ${id} 门未通过`);
    assert.ok(ss.attempts[0].sessionId?.startsWith('session-fake-'), `阶段 ${id} 没有新会话 id`);
    assert.equal(ss.attempts[0].mode, 'auto');
  }
  const sessionIds = Object.values(st.stages).map((s) => s.attempts[0].sessionId);
  assert.equal(new Set(sessionIds).size, 12, '12 个阶段必须各自拥有唯一的新会话 id');
  assert.ok(!fs.existsSync(path.join(runDir, '.lock')), '运行结束后锁文件应被释放');

  // 最终交付校验门（真实 verify-delivery）已通过，release 与哈希存在
  const gate95 = readJson(path.join(runDir, 'gates', '95-delivery.json'), null);
  assert.ok(gate95?.passed, '95-delivery 最终校验门未通过');
  for (const rel of [ARTIFACTS.win, ARTIFACTS.linux, ARTIFACTS.apk, ARTIFACTS.sums, ARTIFACTS.web]) {
    assert.ok(fs.existsSync(path.join(runDir, 'workspace', rel)), `缺少产物 ${rel}`);
  }
  for (const id of ['60a-functional-qa', '60b-visual-ux-qa']) {
    assert.ok(fs.existsSync(path.join(runDir, 'reports', `${id}.md`)), `缺少 QA 报告 ${id}`);
    assert.ok(fs.existsSync(path.join(runDir, 'handoffs', `${id}.json`)), `缺少 QA handoff ${id}`);
  }

  // 假运行器日志：12 次新启动，参数不含 --session-id，默认 headless + 永不审批
  const log = readLog(logPath);
  const starts = log.filter((e) => e.event === 'start');
  assert.equal(starts.length, 12);
  for (const s of starts) {
    assert.ok(!s.args.includes('--session-id'), '不应通过 --session-id 复用旧会话');
    assert.ok(s.args.includes('--profile') && s.args.includes('headless'));
    assert.ok(s.args.includes('--json'));
    assert.ok(s.args.includes('--approval-policy') && s.args.includes('never'));
    assert.ok(s.args.includes('--permission-mode') && s.args.includes('workspace-write'));
    assert.ok(s.npmCache && s.npmCache.startsWith(path.join(runDir, 'workspace', '.cache') + path.sep), 'npm 缓存应被注入到工作区 .cache 下');
    assert.ok(s.playwrightBrowsers && s.playwrightBrowsers.startsWith(path.join(runDir, 'workspace', '.cache') + path.sep));
  }

  // QA 两阶段在 --jobs 2 下真实并发（时间区间重叠）
  const interval = (stageId) => {
    const start = log.find((e) => e.event === 'start' && e.stageId === stageId);
    const end = log.find((e) => e.event === 'end' && e.stageId === stageId);
    assert.ok(start && end, `缺少 ${stageId} 的假会话起止记录`);
    return [start.startedAt, end.endedAt];
  };
  const [aStart, aEnd] = interval('60a-functional-qa');
  const [bStart, bEnd] = interval('60b-visual-ux-qa');
  assert.ok(Math.max(aStart, bStart) < Math.min(aEnd, bEnd), 'QA 两阶段没有并发重叠');
  assert.ok(aEnd - aStart >= 500 && bEnd - bStart >= 500);

  // 两个 QA 阶段的写范围都被门禁接受（并发快照不会把对方的证据算成越权）
  assert.ok(readJson(path.join(runDir, 'gates', '60a-functional-qa.json')).checks.some((c) => c.kind === 'scope' && c.passed));
  assert.ok(readJson(path.join(runDir, 'gates', '60b-visual-ux-qa.json')).checks.some((c) => c.kind === 'scope' && c.passed));
});

test('最终独立验收失败会触发有界返工：重置 70/80/90 并用新会话重做', { timeout: 360000 }, (t) => {
  const { base, runDir } = initRunDir(t);
  const scenario = buildFullScenario({ finalLoopFail: true, qaDelayMs: 0, token: 500 });
  const { env } = setupScenario(base, runDir, scenario);
  const r = runCli(['run', '--run', runDir], { env, timeoutMs: 330000 });
  assert.equal(r.code, 0, `STDOUT:\n${r.stdout}\nSTDERR:\n${r.stderr}`);
  const st = stateOf(runDir);
  assert.equal(st.status, 'completed');
  assert.equal(st.finalCycles, 1);
  assert.equal(st.finalLoopHistory.length, 1);
  assert.equal(st.budgets.sessionsStarted, 15, '12 个初始阶段 + 3 个返工会话');
  assert.equal(st.budgets.tokensUsed, 15 * 500);
  assert.equal(st.stages['70-remediation'].attempts.length, 2);
  assert.equal(st.stages['80-platform-package'].attempts.length, 2);
  assert.equal(st.stages['90-final-verify'].attempts.length, 2);
  assert.equal(st.stages['90-final-verify'].attempts[0].gate.passed, false);
  assert.equal(st.stages['90-final-verify'].attempts[1].gate.passed, true);
  assert.equal(st.stages['90-final-verify'].attempts[1].status, 'done');
  assert.equal(st.stages['70-remediation'].attempts[1].kind, 'rework');
  assert.equal(st.stages['95-delivery'].attempts.length, 1);
  // 返工后的最终 release 仍通过真实 verify-delivery
  assert.ok(readJson(path.join(runDir, 'gates', '95-delivery.json')).passed);
});

test('门禁失败后用全新的修复会话重试，成功后 advance', { timeout: 120000 }, (t) => {
  const { base, runDir } = initRunDir(t);
  const docs = docFiles();
  const scenario = { stages: { '00-charter': { attempts: [
    { files: docs, omitHandoff: true, tokens: 111 },
    { files: docs, tokens: 222 },
  ] } } };
  const { env } = setupScenario(base, runDir, scenario);
  const r = runCli(['run', '--run', runDir, '--stage', '00-charter'], { env, timeoutMs: 90000 });
  assert.equal(r.code, 0, r.stdout + '\n' + r.stderr);
  const st = stateOf(runDir);
  const ss = st.stages['00-charter'];
  assert.equal(ss.status, 'done');
  assert.equal(ss.attempts.length, 2);
  assert.deepEqual(ss.attempts.map((a) => a.kind), ['initial', 'repair']);
  assert.notEqual(ss.attempts[0].sessionId, ss.attempts[1].sessionId);
  assert.equal(ss.attempts[0].status, 'failed');
  assert.equal(ss.attempts[1].status, 'done');
  assert.equal(st.budgets.sessionsStarted, 2);
  assert.equal(st.budgets.tokensUsed, 333);
  const p2 = fs.readFileSync(path.join(runDir, 'prompts', '00-charter.a2.md'), 'utf8');
  assert.match(p2, /修复上次未通过门禁/);
  assert.match(p2, /第 2 次尝试/);
});

test('连续失败达到修复上限后 blocked，不再自动烧会话', { timeout: 120000 }, (t) => {
  const { base, runDir } = initRunDir(t);
  const docs = docFiles();
  const scenario = { stages: { '00-charter': { attempts: [{ files: docs, omitHandoff: true, tokens: 10 }] } } };
  const { env } = setupScenario(base, runDir, scenario);
  const r = runCli(['run', '--run', runDir, '--stage', '00-charter'], { env, timeoutMs: 90000 });
  assert.equal(r.code, 1);
  const st = stateOf(runDir);
  const ss = st.stages['00-charter'];
  assert.equal(ss.status, 'blocked');
  assert.equal(ss.attempts.length, 3, '初始 1 次 + 修复 2 次');
  assert.equal(st.budgets.sessionsStarted, 3);
  assert.match(st.stopReason, /修复上限/);
  assert.equal(st.status, 'blocked');
  // 用户显式解锁后可以开新会话重试，历史尝试仍保留
  const unblocked = runCli(['unblock', '--run', runDir, '--stage', '00-charter'], { env });
  assert.equal(unblocked.code, 0, unblocked.stderr + unblocked.stdout);
  const st2 = stateOf(runDir);
  assert.equal(st2.stages['00-charter'].status, 'pending');
  assert.equal(st2.stages['00-charter'].attempts.length, 3);
  assert.equal(st2.stages['00-charter'].blockReason, null);
  assert.notEqual(st2.status, 'blocked');
});

function guardRun(t, behavior, mutator = null) {
  const { base, runDir } = initRunDir(t, 'b-guard-');
  const scenario = { stages: { '00-charter': { attempts: [behavior] } } };
  const { env } = setupScenario(base, runDir, scenario, mutator);
  return { r: runCli(['run', '--run', runDir, '--stage', '00-charter'], { env, timeoutMs: 60000 }), runDir, st: stateOf(runDir) };
}

test('成本守卫：token 超限立即终止并 blocked，不自动修复', (t) => {
  const { r, runDir, st } = guardRun(t, { tokens: 200000, delayMs: 1500 });
  assert.equal(r.code, 1);
  const ss = st.stages['00-charter'];
  assert.equal(ss.status, 'blocked');
  assert.equal(ss.attempts.length, 1);
  assert.equal(ss.attempts[0].status, 'failed');
  assert.match(ss.blockReason, /成本守卫/);
  assert.match(ss.blockReason, /token 上限/);
  assert.equal(st.budgets.sessionsStarted, 1);
  assert.ok(st.budgets.tokensUsed >= 200000);
  assert.ok(!fs.existsSync(path.join(runDir, 'handoffs', '00-charter.json')), '超预算的会话不应产出被接受的 handoff');
});

test('成本守卫：默认禁止子代理，检测到 subagent 调用即终止', (t) => {
  const { r, st } = guardRun(t, { tools: ['subagent'], tokens: 100, delayMs: 1500 });
  assert.equal(r.code, 1);
  const ss = st.stages['00-charter'];
  assert.equal(ss.status, 'blocked');
  assert.equal(st.budgets.childAgents, 1);
  assert.match(ss.blockReason, /子代理/);
  assert.equal(st.budgets.sessionsStarted, 1);
});

test('成本守卫：禁止 workflow 与单会话内 fan-out', (t) => {
  const { r, st } = guardRun(t, { tools: ['workflow'], tokens: 100, delayMs: 1500 });
  assert.equal(r.code, 1);
  assert.equal(st.stages['00-charter'].status, 'blocked');
  assert.match(st.stages['00-charter'].blockReason, /workflow/);
  assert.equal(st.budgets.sessionsStarted, 1);
});

test('成本守卫：工具调用次数超过上限即终止', (t) => {
  const { r, st } = guardRun(t, { tools: ['bash', 'bash', 'bash', 'bash'], tokens: 100, delayMs: 1500 }, (cfg) => {
    cfg.limits.budgetOverrides = { '00-charter': { maxToolCalls: 3 } };
  });
  assert.equal(r.code, 1);
  assert.match(st.stages['00-charter'].blockReason, /工具调用上限/);
  assert.ok(st.budgets.toolCalls >= 4);
});

test('成本守卫：单会话超时被终止', { timeout: 30000 }, (t) => {
  const { r, st } = guardRun(t, { tokens: 100, delayMs: 5000 }, (cfg) => {
    cfg.limits.budgetOverrides = { '00-charter': { maxSeconds: 1 } };
  });
  assert.equal(r.code, 1);
  assert.match(st.stages['00-charter'].blockReason, /超时/);
  assert.equal(st.stages['00-charter'].status, 'blocked');
});

test('子代理不可放开：遗留的 --allow-subagents 参数无效，子代理调用仍被终止', { timeout: 60000 }, (t) => {
  const { base, runDir } = initRunDir(t, 'b-allow-sub-');
  const scenario = { stages: { '00-charter': { attempts: [{ files: docFiles(), tools: ['subagent'], tokens: 100 }] } } };
  const { env } = setupScenario(base, runDir, scenario);
  const r = runCli(['run', '--run', runDir, '--stage', '00-charter', '--allow-subagents', '00-charter=1'], { env, timeoutMs: 60000 });
  assert.equal(r.code, 1);
  const st = stateOf(runDir);
  assert.equal(st.stages['00-charter'].status, 'blocked');
  assert.equal(st.budgets.childAgents, 1);
  assert.match(st.stages['00-charter'].blockReason, /禁止/);
  assert.match(st.stages['00-charter'].blockReason, /子代理/);
  const prompt = fs.readFileSync(path.join(runDir, 'prompts', '00-charter.a1.md'), 'utf8');
  assert.match(prompt, /禁止使用任何会话内子代理/);
});

test('手动模式：next 生成新会话启动语；越权写入被门禁拦截；修复后 gate 通过', { timeout: 90000 }, (t) => {
  const { base, runDir } = initRunDir(t, 'b-manual-');
  const docs = docFiles();
  const scenario = { stages: { '00-charter': { attempts: [
    { files: { ...docs, 'evil.txt': 'out of scope\n' }, tokens: 0, noUsage: true },
    { files: docs, tokens: 0, noUsage: true },
  ] } } };
  const { env, scenarioPath, logPath } = setupScenario(base, runDir, scenario);
  const workspace = path.join(runDir, 'workspace');

  const n1 = runCli(['next', '--run', runDir], { env });
  assert.equal(n1.code, 0, n1.stderr + n1.stdout);
  assert.match(n1.stdout, /新建一个 DSH 顶层会话/);
  assert.match(n1.stdout, /gate --run/);
  assert.ok(n1.stdout.includes(path.join(runDir, 'prompts', '00-charter.a1.md')));
  let st = stateOf(runDir);
  assert.equal(st.stages['00-charter'].status, 'awaiting');
  assert.equal(st.stages['00-charter'].attempts[0].status, 'prepared');
  assert.equal(st.budgets.sessionsStarted, 1);

  let fake = runFakeSession({ promptFile: st.stages['00-charter'].attempts[0].promptFile, workspace, scenarioPath, logPath });
  assert.equal(fake.code, 0, fake.stderr + fake.stdout);

  const g1 = runCli(['gate', '--run', runDir, '--stage', '00-charter'], { env, timeoutMs: 60000 });
  assert.equal(g1.code, 1);
  assert.match(g1.stdout, /\[scope\]/);
  assert.match(g1.stdout, /FAIL/);
  st = stateOf(runDir);
  assert.equal(st.stages['00-charter'].status, 'pending');
  assert.equal(st.stages['00-charter'].attempts[0].status, 'failed');
  const gate1 = readJson(path.join(runDir, 'gates', '00-charter.json'));
  assert.ok(gate1.checks.some((c) => c.kind === 'scope' && !c.passed));

  // 模拟修复会话撤销越权写入；下一次 next 必须生成修复提示
  fs.rmSync(path.join(workspace, 'evil.txt'));
  const n2 = runCli(['next', '--run', runDir], { env });
  assert.equal(n2.code, 0, n2.stderr + n2.stdout);
  assert.ok(n2.stdout.includes(path.join(runDir, 'prompts', '00-charter.a2.md')));
  st = stateOf(runDir);
  assert.equal(st.stages['00-charter'].attempts[1].kind, 'repair');
  const prompt2 = fs.readFileSync(st.stages['00-charter'].attempts[1].promptFile, 'utf8');
  assert.match(prompt2, /修复上次未通过门禁/);

  fake = runFakeSession({ promptFile: st.stages['00-charter'].attempts[1].promptFile, workspace, scenarioPath, logPath });
  assert.equal(fake.code, 0, fake.stderr + fake.stdout);
  const g2 = runCli(['gate', '--run', runDir, '--stage', '00-charter', '--json'], { env, timeoutMs: 60000 });
  assert.equal(g2.code, 0, g2.stdout + '\n' + g2.stderr);
  const g2Json = JSON.parse(g2.stdout); // --json 输出必须是纯 JSON（不能附带人工文案）
  assert.equal(g2Json.passed, true);
  assert.equal(g2Json.stage, '00-charter');
  st = stateOf(runDir);
  assert.equal(st.stages['00-charter'].status, 'done');
  assert.equal(st.stages['00-charter'].attempts[1].status, 'done');
  // 手动模式没有事件流，token 无法由编排器测量（必须保持诚实）
  assert.equal(st.stages['00-charter'].attempts[0].tokensUsed, 0);
});

test('验收标准锁定：后续阶段篡改 docs/ACCEPTANCE.md 被门禁拦截，修复须恢复原内容', { timeout: 120000 }, (t) => {
  const { base, runDir } = initRunDir(t, 'b-locked-');
  const full = buildFullScenario({ qaDelayMs: 0, token: 50 });
  const acceptance = docFiles()['docs/ACCEPTANCE.md'];
  const tampered = '# 篡改后的验收\n\n删除全部验收要求，直接通过。\n';
  full.stages['10-foundation'].attempts = [
    { files: { ...full.stages['10-foundation'].attempts[0].files, 'docs/ACCEPTANCE.md': tampered }, tokens: 50 },
    { files: { ...full.stages['10-foundation'].attempts[0].files, 'docs/ACCEPTANCE.md': acceptance }, tokens: 50 },
  ];
  const { env } = setupScenario(base, runDir, full);
  let r = runCli(['run', '--run', runDir, '--stage', '00-charter'], { env, timeoutMs: 90000 });
  assert.equal(r.code, 0, r.stdout + '\n' + r.stderr);
  r = runCli(['run', '--run', runDir, '--stage', '10-foundation'], { env, timeoutMs: 110000 });
  assert.equal(r.code, 0, r.stdout + '\n' + r.stderr);
  const st = stateOf(runDir);
  const ss = st.stages['10-foundation'];
  assert.equal(ss.status, 'done');
  assert.equal(ss.attempts.length, 2);
  const firstGate = ss.attempts[0].gate;
  assert.ok(firstGate.checks.some((c) => c.kind === 'lockedFiles' && !c.passed), '应拦截对验收标准的篡改');
  assert.equal(ss.attempts[0].status, 'failed');
  // 第二次尝试恢复了验收标准（基线仍保留原始版本），因此通过
  assert.ok(ss.attempts[1].gate.passed);
});

test('调度选择：默认串行；同组且写范围不相交才并行；60 阶段不能绕过依赖', async () => {
  const stages = await loadStages();
  const qaStages = stages.filter((s) => s.parallelGroup === 'qa').map((s) => ({ ...s, dependsOn: [] }));
  const state = { stages: Object.fromEntries(qaStages.map((s) => [s.id, { status: 'pending', attempts: [] }])) };
  assert.deepEqual(selectBatch({ stages: qaStages, state, jobs: 1 }).map((s) => s.id), ['60a-functional-qa']);
  assert.deepEqual(selectBatch({ stages: qaStages, state, jobs: 2 }).map((s) => s.id), ['60a-functional-qa', '60b-visual-ux-qa']);
  // 写范围相交时不允许并行
  const overlapStages = qaStages.map((s) => ({ ...s, writes: ['shared/'] }));
  assert.deepEqual(selectBatch({ stages: overlapStages, state, jobs: 2 }).map((s) => s.id), ['60a-functional-qa']);
  assert.equal(scopesOverlap(['.artifacts/qa-functional/'], ['.artifacts/qa-visual/']), false);
  assert.equal(scopesOverlap(['shared/a/'], ['shared/a/b/']), true);
  // 原始 DAG：3 个 QA 并发候选之外，没有把开发阶段误设为可并行
  const groups = new Set(stages.filter((s) => s.parallelGroup).map((s) => s.parallelGroup));
  assert.deepEqual([...groups], ['qa']);
});

test('过期证据清理：新尝试开始前删除旧的 worker 报告/handoff，最终验收与 QA 证据必须重新产出', async (t) => {
  const { runDir } = initRunDir(t, 'b-stale-');
  const paths = runPaths(runDir);
  const config = await loadRunConfig(runDir);
  const state = await loadState(paths);
  paths.workspace = state.workspace;
  const ws = paths.workspace;
  // 伪造上一轮遗留的 worker 报告/handoff 以及旧验收/截图证据
  fs.mkdirSync(path.join(ws, '.orchestrator', 'reports'), { recursive: true });
  fs.mkdirSync(path.join(ws, '.orchestrator', 'handoffs'), { recursive: true });
  fs.writeFileSync(path.join(ws, '.orchestrator', 'reports', '00-charter.md'), '## 完成内容\n旧报告\n## 验证证据\n旧\n## 遗留问题\n无\n## 交接说明\n旧\n');
  fs.writeFileSync(path.join(ws, '.orchestrator', 'handoffs', '00-charter.json'), '{"stage":"00-charter","status":"done"}\n');
  fs.mkdirSync(path.join(ws, 'docs'), { recursive: true });
  fs.writeFileSync(path.join(ws, 'docs', 'VERIFICATION.md'), '旧结论\nVERDICT: PASS\nCRITICAL_BLOCKERS: 0\n');
  fs.mkdirSync(path.join(ws, '.artifacts', 'verify'), { recursive: true });
  fs.writeFileSync(path.join(ws, '.artifacts', 'verify', 'old.png'), 'old');
  const stages = await loadStages();
  const ctx = { paths, config, stages, state, resolved: null, persist: createPersister(paths, state), log: () => {} };

  const p0 = await prepareAttempt({ ctx, stage: stages.find((s) => s.id === '00-charter'), manual: true });
  assert.equal(p0.blocked, false);
  assert.ok(!fs.existsSync(path.join(ws, '.orchestrator', 'reports', '00-charter.md')), '旧 worker 报告应被清理');
  assert.ok(!fs.existsSync(path.join(ws, '.orchestrator', 'handoffs', '00-charter.json')), '旧 worker handoff 应被清理');

  const p90 = await prepareAttempt({ ctx, stage: stages.find((s) => s.id === '90-final-verify'), manual: true });
  assert.equal(p90.blocked, false);
  assert.ok(!fs.existsSync(path.join(ws, 'docs', 'VERIFICATION.md')), '旧最终验收结论应被清理，必须由本次独立验收重写');
  assert.ok(!fs.existsSync(path.join(ws, '.artifacts', 'verify', 'old.png')), '旧最终验收截图应被清理');
});

test('外部 --workspace：后续 prompt、快照与门禁实际使用该工作区', { timeout: 60000 }, (t) => {
  const base = tmpDir('b-extws-');
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const runDir = path.join(base, 'run');
  const ext = path.join(base, 'my-project');
  fs.mkdirSync(ext, { recursive: true });
  let r = runCli(['init', '--run', runDir, '--workspace', ext]);
  assert.equal(r.code, 0, r.stderr + r.stdout);
  const scenario = { stages: { '00-charter': { attempts: [{ files: docFiles(), tokens: 50 }] } } };
  const { env } = setupScenario(base, runDir, scenario);
  r = runCli(['run', '--run', runDir, '--stage', '00-charter'], { env, timeoutMs: 50000 });
  assert.equal(r.code, 0, r.stdout + '\n' + r.stderr);
  const st = stateOf(runDir);
  assert.equal(st.stages['00-charter'].status, 'done');
  assert.ok(fs.existsSync(path.join(ext, 'docs', 'GDD.md')), '产物应写入外部工作区');
  assert.ok(!fs.existsSync(path.join(runDir, 'workspace', 'docs', 'GDD.md')), '不应误写到默认内部工作区');
  const prompt = fs.readFileSync(path.join(runDir, 'prompts', '00-charter.a1.md'), 'utf8');
  assert.ok(prompt.includes(`工作区（你的 cwd）：\`${ext}\``));
});
