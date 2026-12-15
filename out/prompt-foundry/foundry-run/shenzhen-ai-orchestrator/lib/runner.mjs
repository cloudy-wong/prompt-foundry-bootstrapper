// 交付物B · 阶段执行、修复循环、并行调度与手动门禁
import fsp from 'node:fs/promises';
import path from 'node:path';
import {
  nowIso, ensureDirSync, readJson, writeJson, writeText, snapshotWorkspace, diffSnapshots,
  truncate, exists, inScope,
} from './util.mjs';
import {
  effectiveBudget, effectivePermission, effectiveRepairs,
} from './config.mjs';
import {
  stageReportPath, stageHandoffPath, stageGatePath, stageSnapshotPath, stageState, saveState, readHandoff,
  workerStageReportPath, workerStageHandoffPath,
} from './run.mjs';
import { buildStagePrompt, promptPath, manualKickoff } from './prompts.mjs';
import { runGate, summarizeGateFailures } from './gates.mjs';
import { runHeadlessSession } from './dsh.mjs';

export const FINAL_LOOP_STAGES = ['70-remediation', '80-platform-package', '90-final-verify'];

export function createPersister(paths, state) {
  let queue = Promise.resolve();
  return () => {
    queue = queue.then(() => saveState(paths, state));
    return queue;
  };
}

export function allDone(stages, state) {
  return stages.every((s) => state.stages[s.id]?.status === 'done');
}

export function computeReadyStages(stages, state) {
  const done = new Set(stages.filter((s) => state.stages[s.id]?.status === 'done').map((s) => s.id));
  return stages.filter((s) => {
    const st = state.stages[s.id] || { status: 'pending' };
    if (!['pending', 'failed'].includes(st.status)) return false;
    return (s.dependsOn || []).every((d) => done.has(d));
  });
}

export function awaitingAttempt(stages, state) {
  for (const s of stages) {
    const st = state.stages[s.id];
    const last = st?.attempts?.at(-1);
    if (st?.status === 'awaiting' && last?.status === 'prepared') return { stage: s, attempt: last };
  }
  return null;
}

export function refreshRunStatus(state, stages, extra = {}) {
  if (allDone(stages, state)) {
    state.status = 'completed';
    state.current = null;
    state.stopReason = null;
  } else if (Object.values(state.stages).some((s) => s.status === 'blocked')) {
    state.status = 'blocked';
    state.current = null;
  } else if (awaitingAttempt(stages, state)) {
    state.status = 'awaiting_manual';
    state.current = null;
  } else if (!extra.keepRunning) {
    state.status = 'paused';
    state.current = null;
  }
}

function setBlocked(state, stage, reason, persist) {
  const ss = stageState(state, stage.id);
  ss.status = 'blocked';
  ss.blockReason = reason;
  state.stopReason = `${stage.id}：${reason}`;
  state.status = 'blocked';
  state.current = null;
  return persist();
}

function resetStageForRerun(ss) {
  if (ss.status === 'blocked' || ss.status === 'failed') {
    ss.status = 'pending';
    ss.attemptsInCycle = 0;
    ss.baselineSnapshotFile = null;
    ss.gate = null;
    ss.blockReason = null;
  }
}

export function defaultAttemptKind(stage, state, ss) {
  if (stage.id === '70-remediation' && (state.finalCycles || 0) > 0 && (ss.attemptsInCycle || 0) === 0) return 'rework';
  if ((ss.attemptsInCycle || 0) > 0) return 'repair';
  return 'initial';
}

/**
 * 生成下一次尝试的 prompt 与快照。auto=true 时状态为 running；否则为 prepared（手动）。
 */
export async function prepareAttempt({ ctx, stage, kind = null, gateFailure = '', manual = false }) {
  const { paths, config, state, persist } = ctx;
  const ss = stageState(state, stage.id);
  if (state.budgets.sessionsStarted + 1 > config.limits.maxSessions) {
    await setBlocked(state, stage, `达到全局顶层会话上限 ${config.limits.maxSessions}，已停止启动新会话`, persist);
    return { blocked: true, reason: 'maxSessions' };
  }
  if (state.budgets.tokensUsed >= config.limits.maxTotalTokens) {
    await setBlocked(state, stage, `达到全局 token 上限 ${config.limits.maxTotalTokens}，已停止启动新会话`, persist);
    return { blocked: true, reason: 'maxTotalTokens' };
  }
  const attemptNo = ss.attempts.length + 1;
  const attemptKind = kind || defaultAttemptKind(stage, state, ss);
  let built;
  try {
    built = await buildStagePrompt({ stage, paths, config, state, attempt: attemptNo, kind: attemptKind, gateFailure });
  } catch (err) {
    await setBlocked(state, stage, `构建提示失败：${err.message}`, persist);
    return { blocked: true, reason: 'prompt' };
  }
  const file = promptPath(paths, stage.id, attemptNo);
  await writeText(file, built.prompt);

  // 清理本阶段 worker 上次尝试留下的报告/handoff，确保门禁读到的是本次尝试的新输出，
  // 不会拿旧交接（尤其旧的 PASS 验收/旧 QA 报告）冒充本次结果。
  for (const stale of [
    workerStageReportPath(paths, stage.id),
    workerStageHandoffPath(paths, stage.id),
  ]) {
    await fsp.rm(stale, { force: true }).catch(() => {});
  }
  // 部分阶段要求本次尝试重新产出独立证据/结论文件（QA 截图、最终验收、QA 响应等）。
  const wsAbs = path.resolve(paths.workspace);
  for (const rel of stage.resetOnAttempt || []) {
    const abs = path.resolve(wsAbs, rel);
    if (!(abs === wsAbs || abs.startsWith(wsAbs + path.sep))) {
      throw new Error(`阶段 ${stage.id} 的 resetOnAttempt 路径越界：${rel}`);
    }
    await fsp.rm(abs, { recursive: true, force: true }).catch(() => {});
  }

  const newCycle = (ss.attemptsInCycle || 0) === 0;
  const snapshot = await snapshotWorkspace(paths.workspace, config.scopeIgnore);
  const snapshotFile = stageSnapshotPath(paths, stage.id);
  // 每次尝试一个快照备份，同时保留固定文件名作为最近基线
  await writeJson(snapshotFile, snapshot);
  await writeJson(path.join(paths.snapshots, `${stage.id}.a${attemptNo}.json`), snapshot);
  let baselineFile;
  if (newCycle) {
    // 阶段级基线：同一次激活期间的所有修复都对照它检查写范围。
    // 这样上一次越权写入的文件不会因为修复会话重新拍快照而被“洗白”。
    baselineFile = path.join(paths.snapshots, `${stage.id}.baseline.a${attemptNo}.json`);
    await writeJson(baselineFile, snapshot);
    ss.baselineSnapshotFile = baselineFile;
  } else {
    baselineFile = ss.baselineSnapshotFile || snapshotFile;
  }

  const attempt = {
    n: attemptNo,
    kind: attemptKind,
    status: manual ? 'prepared' : 'running',
    mode: manual ? 'manual' : 'auto',
    startedAt: nowIso(),
    promptFile: file,
    snapshotFile,
    baselineFile,
    reportFile: built.reportPath,
    handoffFile: built.handoffPath,
    sessionId: null,
    logFile: path.join(paths.logs, `${stage.id}.a${attemptNo}.ndjson`),
    stderrFile: path.join(paths.logs, `${stage.id}.a${attemptNo}.stderr.log`),
    tokensUsed: 0,
    toolCalls: 0,
    childAgents: 0,
    gate: null,
  };
  ss.attempts.push(attempt);
  ss.attemptsInCycle = (ss.attemptsInCycle || 0) + 1;
  ss.status = manual ? 'awaiting' : 'running';
  ss.gate = null;
  ss.blockReason = null;
  state.current = { stageId: stage.id, attempt: attemptNo, kind: attemptKind, mode: attempt.mode };
  state.status = 'running';
  state.stopReason = null;
  state.budgets.sessionsStarted += 1;
  await persist();
  ctx.log?.(`[${stage.id}] a${attemptNo} ${attemptKind}/${manual ? 'manual' : 'auto'} 已准备；任务书 ${file}`);
  return { blocked: false, attempt, promptFile: file, prompt: built.prompt };
}

export function kickoffForAttempt({ ctx, stage, attempt }) {
  return manualKickoff({ promptFile: attempt.promptFile, workspace: ctx.paths.workspace, stage, attempt: attempt.n });
}

async function applyAutoOrManualGateResult({ ctx, stage, attempt, gateResult }) {
  const { paths, config, state, persist } = ctx;
  const ss = stageState(state, stage.id);
  attempt.gate = gateResult;
  await writeJson(stageGatePath(paths, stage.id), gateResult);
  if (gateResult.passed) {
    attempt.status = 'done';
    attempt.finishedAt = nowIso();
    ss.status = 'done';
    ss.completedAt = nowIso();
    ss.gate = gateResult;
    ss.blockReason = null;
    if (state.current?.stageId === stage.id) state.current = null;
    await persist();
    return { done: true };
  }
  attempt.status = 'failed';
  attempt.finishedAt = nowIso();
  ss.gate = gateResult;

  if (stage.finalVerification) {
    const failed = (gateResult.checks || []).filter((c) => !c.passed);
    const setupFailure = failed.some((c) => ['handoff', 'report', 'requiredFiles', 'scope'].includes(c.kind));
    const verdictOrCommandFailure = failed.some((c) => ['docContains', 'command', 'globFiles'].includes(c.kind));
    if (!setupFailure && verdictOrCommandFailure && state.finalCycles < (config.finalVerificationCycles || 0)) {
      state.finalCycles += 1;
      for (const id of FINAL_LOOP_STAGES) {
        const target = stageState(state, id);
        target.status = 'pending';
        target.attemptsInCycle = 0;
        target.completedAt = null;
        target.gate = null;
        target.blockReason = null;
      }
      state.finalLoopHistory ||= [];
      state.finalLoopHistory.push({ cycle: state.finalCycles, at: nowIso(), stage: stage.id, reason: '最终验证未通过：重跑 70/80/90' });
      state.stopReason = null;
      state.current = null;
      await persist();
      ctx.log?.(`[${stage.id}] 最终验收未通过：启动返工周期 ${state.finalCycles}/${config.finalVerificationCycles}，重置 70/80/90`);
      return { finalLoop: true };
    }
    await setBlocked(state, stage, '最终独立验证未通过（返工周期已用尽或验收文件/报告不完整），详见 gates/90-final-verify.json', persist);
    return { blocked: true };
  }

  const repairs = effectiveRepairs(stage, config);
  if (ss.attemptsInCycle <= repairs) {
    ss.status = 'pending';
    if (state.current?.stageId === stage.id) state.current = null;
    await persist();
    return { repair: true, gateFailure: summarizeGateFailures(gateResult), repairs };
  }
  await setBlocked(state, stage, `阶段门连续未通过（${ss.attemptsInCycle} 次尝试，已达修复上限 ${repairs}），详见 gates/${stage.id}.json`, persist);
  return { blocked: true };
}

async function computeScopeChanges(ctx, attempt, ignoreScopes = []) {
  const { paths, config } = ctx;
  let before = null;
  try { before = await readJson(attempt.baselineFile || attempt.snapshotFile, null); } catch { /* absent */ }
  if (!before) return [];
  const after = await snapshotWorkspace(paths.workspace, config.scopeIgnore);
  const changes = diffSnapshots(before, after);
  // 同一并行组里，其他阶段允许写的路径不算本阶段的越权（例如两个 QA 各自写证据目录）。
  return changes.filter((c) => !ignoreScopes.some((scope) => inScope(c.path, [scope])));
}

async function launchAndGate({ ctx, stage, attempt, ignoreScopes = [] }) {
  const { paths, config, state, resolved, persist } = ctx;
  const budget = effectiveBudget(stage, config);
  let sessionResult = null;
  if (!resolved) {
    setBlocked(state, stage, '没有可用的 DSH CLI。请用 doctor 检查，或改用手动模式（next / run --manual）。', persist);
    return { blocked: true };
  }
  sessionResult = await runHeadlessSession({
    resolved,
    config,
    prompt: await fsp.readFile(attempt.promptFile, 'utf8'),
    cwd: paths.workspace,
    permissionMode: effectivePermission(stage, config),
    logPath: attempt.logFile,
    stderrPath: attempt.stderrFile,
    budget,
  });
  attempt.sessionId = sessionResult.sessionId;
  attempt.exitCode = sessionResult.exitCode;
  attempt.tokensUsed = sessionResult.tokensUsed;
  attempt.toolCalls = sessionResult.toolCalls;
  attempt.childAgents = sessionResult.childAgents;
  attempt.wallMs = sessionResult.wallMs;
  attempt.finalReason = sessionResult.finalReason;
  attempt.error = sessionResult.error || null;
  attempt.guardViolation = sessionResult.guardViolation || null;
  attempt.timedOut = Boolean(sessionResult.timedOut);
  attempt.finalText = truncate(sessionResult.finalText || '', 5000);
  state.budgets.tokensUsed += sessionResult.tokensUsed || 0;
  state.budgets.toolCalls += sessionResult.toolCalls || 0;
  state.budgets.childAgents += sessionResult.childAgents || 0;
  state.budgets.unknownUsageSteps += sessionResult.unknownUsageSteps || 0;
  await persist();
  ctx.log?.(`[${stage.id}] a${attempt.n} DSH 会话 ${sessionResult.sessionId || '(无 id)'} 结束：exit=${sessionResult.exitCode}，token=${sessionResult.tokensUsed}，工具=${sessionResult.toolCalls}，子代理=${sessionResult.childAgents}，耗时=${sessionResult.wallMs}ms${sessionResult.guardViolation ? '，GUARD=' + sessionResult.guardViolation : ''}`);

  if (!sessionResult.ok) {
    attempt.status = 'failed';
    attempt.finishedAt = nowIso();
    await setBlocked(state, stage, sessionResult.timedOut
      ? `单会话超时（${budget.maxSeconds}s），已终止（不自动重试）`
      : sessionResult.guardViolation
        ? `触发成本守卫：${sessionResult.guardViolation}（不自动重试）`
        : `DSH 会话未正常完成：${sessionResult.error || '未知错误'}（日志：${attempt.logFile}）`, persist);
    return { blocked: true, sessionResult };
  }
  if (state.budgets.tokensUsed > config.limits.maxTotalTokens) {
    await setBlocked(state, stage, `达到全局 token 上限 ${config.limits.maxTotalTokens}（已用 ${state.budgets.tokensUsed}）`, persist);
    return { blocked: true, sessionResult };
  }

  const scopeChanges = await computeScopeChanges(ctx, attempt, ignoreScopes);
  attempt.scopeChanges = scopeChanges.map((c) => c.path);
  const gateResult = await runGate({
    stage, paths, config, workspace: paths.workspace, scopeChanges, gateLogTag: `${stage.id}.a${attempt.n}`,
  });
  const applied = await applyAutoOrManualGateResult({ ctx, stage, attempt, gateResult });
  await persist();
  const failedChecks = (gateResult.checks || []).filter((c) => !c.passed);
  ctx.log?.(`[${stage.id}] a${attempt.n} 门禁 ${gateResult.passed ? 'PASS' : 'FAIL'}${failedChecks.length ? '：' + failedChecks.map((c) => `[${c.kind}] ${c.name}`).join('；') : ''}`);
  return { ...applied, gateResult, sessionResult };
}

/** 自动执行一个阶段，包括其后续修复会话；90 的最终返工由调度器接管。 */
export async function runStageAuto({ ctx, stage, ignoreScopes = [] }) {
  const { state, persist, config } = ctx;
  const ss = stageState(state, stage.id);
  if (ss.status === 'blocked') resetStageForRerun(ss);
  if (ss.status === 'awaiting') {
    return { blocked: false, awaiting: true };
  }
  let gateFailure = '';
  for (;;) {
    const prep = await prepareAttempt({ ctx, stage, kind: null, gateFailure, manual: false });
    if (prep.blocked) return { blocked: true };
    const outcome = await launchAndGate({ ctx, stage, attempt: prep.attempt, ignoreScopes });
    if (outcome.blocked) return outcome;
    if (outcome.finalLoop) return outcome;
    if (outcome.done) return outcome;
    // repair 循环
    gateFailure = outcome.gateFailure || summarizeGateFailures(outcome.gateResult);
    await persist();
  }
}

/** 手动模式：准备下一个阶段的提示，不启动模型。 */
export async function prepareManualNext({ ctx, stageId = null }) {
  const { state, stages, persist, config } = ctx;
  const awaiting = awaitingAttempt(stages, state);
  if (!stageId) {
    if (awaiting) return { awaiting, existing: true };
    const ready = computeReadyStages(stages, state);
    if (ready.length === 0) {
      refreshRunStatus(state, stages);
      await persist();
      return { none: true, done: allDone(stages, state) };
    }
    const stage = ready[0];
    const prep = await prepareAttempt({ ctx, stage, manual: true });
    return prep.blocked ? { blocked: true } : { stage, ...prep };
  }
  const stage = stages.find((s) => s.id === stageId);
  if (!stage) throw new Error(`未知阶段：${stageId}`);
  if (awaiting && awaiting.stage.id === stageId) return { awaiting, existing: true, stage };
  const doneDeps = new Set(stages.filter((s) => state.stages[s.id]?.status === 'done').map((s) => s.id));
  const missing = (stage.dependsOn || []).filter((d) => !doneDeps.has(d));
  if (missing.length) throw new Error(`阶段 ${stageId} 的依赖尚未完成：${missing.join('、')}`);
  if (awaiting && awaiting.stage.id !== stageId) {
    throw new Error(`阶段 ${awaiting.stage.id} 还有一份待校验的手动尝试；请先 gate --stage ${awaiting.stage.id}，再准备其他阶段。`);
  }
  const ss = stageState(state, stage.id);
  if (ss.status === 'done') throw new Error(`阶段 ${stageId} 已经完成；如需返工，请在 90-final-verify 或后续会话中处理。`);
  resetStageForRerun(ss);
  const prep = await prepareAttempt({ ctx, stage, manual: true });
  return prep.blocked ? { blocked: true } : { stage, ...prep };
}

/** 手动模式下校验一个 prepared 尝试，并推进/进入修复。 */
export async function gatePreparedAttempt({ ctx, stageId }) {
  const { paths, config, state, stages, persist } = ctx;
  const stage = stages.find((s) => s.id === stageId);
  if (!stage) throw new Error(`未知阶段：${stageId}`);
  const ss = stageState(state, stage.id);
  const attempt = ss.attempts.at(-1);
  if (!attempt || ss.status !== 'awaiting' || attempt.status !== 'prepared') {
    throw new Error(`阶段 ${stage.id} 没有等待校验的手动尝试。请先运行 next --run <目录>${stageId ? ` --stage ${stageId}` : ''}。`);
  }
  const scopeChanges = await computeScopeChanges(ctx, attempt);
  attempt.scopeChanges = scopeChanges.map((c) => c.path);
  const gateResult = await runGate({
    stage, paths, config, workspace: paths.workspace, scopeChanges, gateLogTag: `${stage.id}.a${attempt.n}`,
  });
  attempt.finishedAt = nowIso();
  const applied = await applyAutoOrManualGateResult({ ctx, stage, attempt, gateResult });
  refreshRunStatus(state, stages, { keepRunning: false });
  await persist();
  return { ...applied, gateResult, attempt };
}

/**
 * 按依赖与并行组选择一个批次。只有同一并行组且写范围不相交的阶段才会被并行选中。
 */
export function selectBatch({ stages, state, jobs = 1 }) {
  const ready = computeReadyStages(stages, state);
  if (ready.length === 0) return [];
  const first = ready[0];
  if (jobs <= 1 || !first.parallelGroup) return [first];
  const same = ready.filter((s) => s.parallelGroup === first.parallelGroup).slice(0, jobs);
  // 写范围相交时不并行，避免并发覆盖
  if (same.length > 1) {
    for (let i = 0; i < same.length; i++) {
      for (let j = i + 1; j < same.length; j++) {
        if (scopesOverlap(same[i].writes, same[j].writes)) return [first];
      }
    }
  }
  return same;
}

export function scopesOverlap(a = [], b = []) {
  for (const x of a) {
    for (const y of b) {
      const xs = String(x).replace(/\*+.*$/, '');
      const ys = String(y).replace(/\*+.*$/, '');
      if (!xs || !ys) return true;
      if (String(x).endsWith('/') && String(y).startsWith(x)) return true;
      if (String(y).endsWith('/') && String(x).startsWith(y)) return true;
      if (xs === ys) return true;
      if (xs.startsWith(ys) || ys.startsWith(xs)) return true;
    }
  }
  return false;
}
