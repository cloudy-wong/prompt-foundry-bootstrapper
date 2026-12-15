#!/usr/bin/env node
// 交付物B · DSH 顶层会话编排器（零依赖 Node）
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import {
  KIT_ROOT, exists, parseArgs, asBool, asInt, ensureDir, copyTree, nowIso, truncate, readJson, isInside, formatBytes, runShell,
} from './lib/util.mjs';
import {
  loadKitConfig, loadRunConfig, applyCliOverrides, effectiveBudget, effectivePermission,
} from './lib/config.mjs';
import { loadStages, stageById, doneIds } from './lib/stages.mjs';
import {
  runPaths, initRun, loadState, saveState, acquireLock, stageState,
} from './lib/run.mjs';
import {
  resolveDsh, dshDisplay, credentialHints, probeDshHelp,
} from './lib/dsh.mjs';
import {
  createPersister, runStageAuto, prepareManualNext, gatePreparedAttempt, computeReadyStages, allDone,
  refreshRunStatus, awaitingAttempt, kickoffForAttempt, selectBatch, FINAL_LOOP_STAGES,
} from './lib/runner.mjs';

const VERSION = '1.0.0';

const HELP = `深圳AI之都 · 交付物B 编排器 v${VERSION}

用法：node orchestrator.mjs <命令> [选项]

命令：
  init        初始化一次运行（复制种子与配置，创建独立工作区）
  doctor      检查本机 DSH CLI / 凭据提示 / 工具链；可加 --run 检查某次运行的工作区；不发起模型调用
  status      查看运行状态、阶段、token 与尝试记录
  next        为下一个可执行阶段准备任务书（手动顶层会话的启动语）
  gate        校验一个手动完成的阶段（独立重跑门禁）
  run         自动调度：默认串行；--jobs N 可并行同一并行组的独立阶段
  unblock     解除某个 blocked 阶段，允许用新会话重试
  install-skill  将交付物B安装为 DSH 本地 skill（项目级或用户级）
  help        显示本帮助

常用选项：
  --run <dir>            运行目录（init 时创建；其他命令必填）
  --workspace <dir>      init 时指定外部工作区（默认 <run>/workspace）
  --force                init 覆盖已有运行；install-skill 覆盖已有安装
  --json                 以 JSON 输出（status/doctor/gate）
  --stage <id>           run/next/gate/unblock 指定阶段
  --jobs <n>             run 的并行顶层会话上限（默认 1，串行）
  --manual               run 只生成下一个阶段的任务书与启动语，不启动模型
  --provider <name>      init 时选择 provider 预设（当前支持 opencode-go；默认 headless/DeepSeek）
  --dsh-command <cmd>    指定 DSH CLI（可执行文件路径、JSON 数组、或 node:/path/to/cli.js；也可用环境变量 DSH_CLI 或 run 的 config.json）
  --permission <mode>    覆盖本次运行的权限模式（默认 workspace-write）

说明：
  - 自动模式为每个阶段/修复启动新的 DSH headless 顶层会话（不传 --session-id），
    阶段间只靠磁盘 handoff/报告交接。会话内子代理、workflow、ralph 与 connector_subagent 一律禁止
    （嵌套子代理的消耗不进父会话守卫，无法严格记账）；多智能体通过独立顶层会话并行（如 QA 双会话）实现。
  - 没有 headless 凭据时，用 next / "run --manual" 生成提示，在新顶层会话中执行，
    完成后运行 gate 校验。手动模式无法硬拦截子代理与 token 消耗。
  - 若 DSH Desktop 已配置 OpenCode Go，可用 init --provider opencode-go 让 headless 复用
    DSH 凭据存储中已保存的 OPENCODE_GO_API_KEY（不修改 DSH profile；无需另给 DEEPSEEK_API_KEY）。
  - 文档：START-HERE.md（上手）、INDEX.md（路由）、docs/DSH_MECHANISMS.md（事实依据）。
`;

function out(line = '') { process.stdout.write(String(line) + '\n'); }
function err(line = '') { process.stderr.write(String(line) + '\n'); }

async function loadContext(runDir, flags, { resolve = false } = {}) {
  if (!runDir) throw new UsageError('缺少 --run <dir>');
  const paths = runPaths(runDir);
  if (!exists(paths.state)) throw new UsageError(`运行目录不存在或未初始化：${paths.root}\n先执行：node orchestrator.mjs init --run ${paths.root}`);
  const config = applyCliOverrides(await loadRunConfig(paths.root), flags);
  const state = await loadState(paths);
  if (state.workspace) {
    // init 可能指定了外部 --workspace；后续所有 prompt、快照与门禁都必须使用它。
    paths.workspace = path.resolve(state.workspace);
  }
  const stages = await loadStages();
  for (const s of stages) {
    if (!state.stages[s.id]) state.stages[s.id] = { status: 'pending', attempts: [], attemptsInCycle: 0, completedAt: null, gate: null };
  }
  const ctx = { paths, config, stages, state, resolved: null, persist: createPersister(paths, state), log: (msg) => err(`[B] ${msg}`), runArg: String(runDir) };
  if (resolve) ctx.resolved = await resolveDsh(config);
  return ctx;
}

class UsageError extends Error {}

async function cmdInit(flags) {
  if (!flags.run || flags.run === true) throw new UsageError('缺少 --run <dir>');
  const workspace = flags.workspace && flags.workspace !== true ? path.resolve(flags.workspace) : null;
  const existing = runPaths(String(flags.run));
  if (exists(existing.state) && !asBool(flags.force, false)) {
    throw new UsageError(`运行目录已有 state.json：${existing.root}\n为避免覆盖已有进度，请换一个目录，或确认后加 --force。`);
  }
  if (exists(existing.root) && !exists(existing.state)) {
    let entries = [];
    try { entries = await fsp.readdir(existing.root); } catch { /* ignore */ }
    if (entries.length > 0) {
      throw new UsageError(`目标目录非空，且没有可识别的 state.json：${existing.root}\n为避免误删/覆盖，拒绝在此初始化（即使加 --force 也不会清理它）。请换一个空目录。`);
    }
  }
  let provider = null;
  let providerConfig = null;
  if (flags.provider !== undefined && flags.provider !== true) {
    provider = String(flags.provider).trim();
    if (!/^[a-z0-9][a-z0-9-]*$/i.test(provider)) {
      throw new UsageError(`provider 名称不合法：${provider}（只允许字母、数字、连字符）`);
    }
    const presetFile = path.join(KIT_ROOT, 'config', 'providers', `${provider}.json`);
    if (!exists(presetFile)) {
      throw new UsageError(`未知 provider 预设：${provider}\n可用预设位于 config/providers/<name>.json；当前套件提供 opencode-go。`);
    }
    providerConfig = await readJson(presetFile, null);
    if (!providerConfig) throw new UsageError(`provider 预设无法读取：${presetFile}`);
  }
  const { paths, state } = await initRun({ runDir: String(flags.run), workspace, force: asBool(flags.force, false), providerConfig });
  const runArg = String(flags.run);
  out(`已初始化运行：${paths.root}`);
  out(`  工作区：${state.workspace}`);
  out(`  种子：${paths.seed}`);
  out(`  阶段：12 个（00-charter → 95-delivery）`);
  out(`  provider：${provider || 'default（headless / DeepSeek，凭据引用 DEEPSEEK_API_KEY）'}`);
  out('');
  out('下一步（任选其一）：');
  out(`  自动：node orchestrator.mjs doctor --run ${runArg} && node orchestrator.mjs run --run ${runArg}`);
  out(`  手动：node orchestrator.mjs next --run ${runArg}   （按打印的启动语在新顶层会话执行，再用 gate 校验）`);
}

async function cmdDoctor(flags) {
  let config = await loadKitConfig();
  const nodeMajor = Number(process.versions.node.split('.')[0]);
  // doctor 无 --run 时以当前目录近似工作区；有 --run 时精确检查该运行的真实工作区
  // （worker 的 cwd 是 <run>/workspace，headless 只会读它的 .env，不会读 <run>/.env）。
  const warnings = [];
  let checkedWorkspace = process.cwd();
  let runNote = '';
  if (flags.run && flags.run !== true) {
    const runRoot = runPaths(String(flags.run)).root;
    try {
      const st = await readJson(path.join(runRoot, 'state.json'), null);
      if (st?.workspace) {
        checkedWorkspace = path.resolve(st.workspace);
        runNote = `（来自运行 ${st.runId}）`;
        // 运行配置可能带 provider 预设（例如 opencode-go 的 --patch 与凭据引用）。
        config = await loadRunConfig(runRoot);
      } else {
        warnings.push(`--run 指定的目录没有 state.json：${runRoot}；凭据检查改为当前目录`);
      }
    } catch {
      warnings.push(`--run 指定的目录无法读取：${runRoot}；凭据检查改为当前目录`);
    }
  }
  const resolved = await resolveDsh(config);
  let help = null;
  if (resolved) help = await probeDshHelp(resolved);
  const refs = Array.isArray(config?.dsh?.credentialRefs) && config.dsh.credentialRefs.length
    ? config.dsh.credentialRefs.map(String)
    : ['DEEPSEEK_API_KEY'];
  const creds = await credentialHints(checkedWorkspace, refs);
  const npm = await runShell(process.platform === 'win32' ? 'where npm' : 'command -v npm', { timeoutMs: 8000, maxCapture: 2000 });
  const git = await runShell(process.platform === 'win32' ? 'where git' : 'command -v git', { timeoutMs: 8000, maxCapture: 2000 });
  const java = await runShell(process.platform === 'win32' ? 'where java' : 'command -v java', { timeoutMs: 8000, maxCapture: 2000 });
  const adb = await runShell('adb version', { timeoutMs: 8000, maxCapture: 2000 });
  const nodeOk = nodeMajor >= 20;
  const cliOk = Boolean(resolved) && help?.helpExitCode === 0;
  const credentialsDetected = creds.some((c) => c.present);
  const autoReady = cliOk && credentialsDetected;
  if (!nodeOk) warnings.push('Node 版本低于 20（编排器需要 Node ≥20）');
  if (!resolved) warnings.push('未找到 DSH CLI：可配置环境变量 DSH_CLI，或在 run 的 config.json 中设置 dsh.command');
  else if (help?.helpExitCode !== 0) warnings.push('已找到 DSH CLI，但 headless --help 探测失败；请检查 profile 与启动环境');
  if (!creds.some((c) => c.present)) warnings.push(`未发现配置的凭据引用：${refs.join('、')}（环境变量/工作区 .env/$DSH_HOME/.env/DSH 凭据存储）。headless 默认不读取 GUI 保存的凭据；OpenCode Go 预设会复用 DSH 凭据存储；否则配置凭据或改用手动模式。`);
  const report = {
    node: { version: process.versions.node, ok: nodeOk },
    platform: `${process.platform}-${process.arch}`,
    dsh: resolved ? {
      found: true, source: resolved.source, command: dshDisplay(resolved), helpExitCode: help?.helpExitCode ?? null,
      helpPreview: truncate(help?.helpOutput || '', 1600),
    } : { found: false },
    credentials: creds,
    credentialRefs: refs,
    checkedWorkspace,
    tools: {
      npm: { present: npm.exitCode === 0 },
      git: { present: git.exitCode === 0 },
      java: { present: java.exitCode === 0 },
      adb: { present: adb.exitCode === 0, version: truncate(((adb.output || '').split(/\r?\n/)[0] || ''), 80) },
    },
    cliReady: cliOk,
    credentialsDetected,
    autoReady,
    warnings,
    manualMode: '若自动模式不可用：在新顶层会话中执行 node orchestrator.mjs next --run <dir> 打印的启动语；完成后 node orchestrator.mjs gate --run <dir> --stage <id>。',
  };
  if (flags.json) {
    out(JSON.stringify(report, null, 2));
  } else {
    out(`交付物B 环境检查（v${VERSION}）`);
    out(`- Node：${process.versions.node}${nodeOk ? ' ✓' : ' ✗（需要 ≥20）'}`);
    out(`- 平台：${report.platform}`);
    if (resolved) {
      out(`- DSH CLI：已找到（来源 ${resolved.source}）`);
      out(`  ${dshDisplay(resolved)}`);
      out(`  headless --help：exit=${help?.helpExitCode} ${help?.helpExitCode === 0 ? '✓' : '✗'}`);
    } else {
      out('- DSH CLI：未找到（可使用手动模式，或配置 DSH_CLI / dsh.command）');
    }
    out('- headless 凭据提示（不读取/打印值）：');
    out(`  （检查工作区：${checkedWorkspace}${runNote}）`);
    for (const c of creds) out(`  ${c.present ? '✓' : '·'} ${c.name}${c.present ? '' : '（未发现）'}`);
    out(`- 工具：npm ${report.tools.npm.present ? '✓' : '✗'}、git ${report.tools.git.present ? '✓' : '✗'}、java ${report.tools.java.present ? '✓' : '✗'}、adb ${report.tools.adb.present ? '✓' : '✗'}（adb/java 仅打包阶段需要）`);
    if (warnings.length) {
      out('- 注意：');
      for (const w of warnings) out(`  · ${w}`);
    }
    out(`- 自动模式就绪：${report.autoReady
      ? '是（CLI + 检测到凭据提示）'
      : report.cliReady
        ? '否 — CLI 可用但未检测到凭据提示（若用自定义 provider 可忽略此提示；否则配置凭据或用手动模式）'
        : '否 — 缺少可用 DSH CLI；请修复启动环境或用手动模式'}`);
    out(`- 手动模式：${report.manualMode}`);
  }
  return nodeOk && cliOk ? 0 : 1;
}

async function cmdStatus(flags) {
  const ctx = await loadContext(String(flags.run || ''), flags);
  const { state, stages } = ctx;
  if (flags.json) {
    out(JSON.stringify({
      runId: state.runId, status: state.status, workspace: state.workspace, budgets: state.budgets,
      finalCycles: state.finalCycles, stopReason: state.stopReason, current: state.current,
      stages: stages.map((s) => {
        const st = stageState(state, s.id);
        return { id: s.id, title: s.title, status: st.status, attempts: st.attempts.length, lastTokens: st.attempts.at(-1)?.tokensUsed ?? 0, gate: st.gate?.passed ?? null };
      }),
    }, null, 2));
    return 0;
  }
  out(`运行 ${state.runId} · 状态 ${state.status} · 工作区 ${state.workspace}`);
  out(`顶层会话：${state.budgets.sessionsStarted}/${ctx.config.limits.maxSessions}；token：${state.budgets.tokensUsed}/${ctx.config.limits.maxTotalTokens}；tool calls：${state.budgets.toolCalls}；子代理：${state.budgets.childAgents}；usage 未知步骤：${state.budgets.unknownUsageSteps ?? 0}`);
  if (state.finalCycles) out(`最终验收返工周期：${state.finalCycles}/${ctx.config.finalVerificationCycles}`);
  if (state.stopReason) out(`阻塞原因：${state.stopReason}`);
  out('');
  out('阶段状态：');
  for (const s of stages) {
    const st = stageState(state, s.id);
    const last = st.attempts.at(-1);
    const tokenInfo = last ? ` 最新尝试 token=${last.tokensUsed ?? 0}/${effectiveBudget(s, ctx.config).maxTokens}` : '';
    const lastKind = last ? ` a${last.n}(${last.kind})` : '';
    out(`  ${st.status.padEnd(8)} ${s.id.padEnd(24)} 尝试 ${String(st.attempts.length).padStart(2)}${lastKind}${tokenInfo}`);
    if (st.blockReason && st.status === 'blocked') out(`           ↳ ${st.blockReason}`);
  }
  return allDone(stages, state) ? 0 : 0;
}

async function printNextResult(ctx, result) {
  const { paths, state, stages } = ctx;
  if (result.existing || result.awaiting) {
    const { stage, attempt } = result.awaiting ? result.awaiting : { stage: result.stage, attempt: result.attempt };
    out(`阶段 ${stage.id} 已有一份待校验的手动尝试（a${attempt.n}）。`);
    out('如果还没执行，请在新顶层会话执行： ' + (attempt.promptFile || ''));
    out(`完成后校验：node orchestrator.mjs gate --run ${ctx.runArg} --stage ${stage.id}`);
    return 0;
  }
  if (result.none) {
    if (result.done) {
      out('全部阶段已完成。可查看交付说明与最终验收：' + path.join(paths.workspace, 'DELIVERY.md'));
      return 0;
    }
    out('当前没有可执行的阶段：存在未完成依赖或被阻塞的阶段。');
    if (state.stopReason) out('阻塞原因：' + state.stopReason);
    out('可用 status 查看详情；解锁 blocked 阶段：unblock --run <dir> --stage <id>。');
    return 1;
  }
  if (result.blocked) {
    out('无法准备下一次尝试：' + (state.stopReason || '请查看 status'));
    return 1;
  }
  const { stage, attempt } = result;
  refreshRunStatus(state, stages);
  await ctx.persist();
  out(`下一次阶段：${stage.id} · ${stage.title}`);
  out(`任务书：${attempt.promptFile}`);
  out('');
  out('方式 A（手动，新建顶层会话）：');
  out(kickoffForAttempt({ ctx, stage, attempt }));
  out('');
  out(`执行完成后校验：node orchestrator.mjs gate --run ${ctx.runArg} --stage ${stage.id}`);
  out('');
  out('方式 B（自动，有 headless 凭据时）：node orchestrator.mjs run --run ' + ctx.runArg);
  return 0;
}

async function cmdNext(flags) {
  const ctx = await loadContext(String(flags.run || ''), flags, { resolve: true });
  const lock = await acquireLock(ctx.paths, 'next');
  try {
    const stageId = flags.stage && flags.stage !== true ? String(flags.stage) : null;
    const result = await prepareManualNext({ ctx, stageId });
    return await printNextResult(ctx, result);
  } finally {
    await lock.release();
  }
}

async function cmdGate(flags) {
  if (!flags.stage || flags.stage === true) throw new UsageError('gate 需要 --stage <id>');
  const ctx = await loadContext(String(flags.run || ''), flags, { resolve: false });
  const lock = await acquireLock(ctx.paths, 'gate');
  try {
    let result;
    try {
      result = await gatePreparedAttempt({ ctx, stageId: String(flags.stage) });
    } catch (err) {
      if (err?.message?.includes('没有等待校验的手动尝试') || err?.message?.includes('依赖尚未完成')) {
        if (flags.json) out(JSON.stringify({ stage: flags.stage, passed: false, error: err.message, checks: [] }, null, 2));
        else out(err.message);
        return 1;
      }
      throw err;
    }
    const { gateResult, attempt } = result;
    if (flags.json) {
      const ss = stageState(ctx.state, String(flags.stage));
      out(JSON.stringify({
        stage: flags.stage, passed: gateResult.passed, checks: gateResult.checks, attempt: attempt.n,
        finalLoop: !!result.finalLoop, stageStatus: ss.status, blockReason: ss.blockReason || null,
      }, null, 2));
      return gateResult.passed ? 0 : 1;
    }
    out(`门禁结果：${flags.stage} 第 ${attempt.n} 次尝试 ${gateResult.passed ? 'PASS' : 'FAIL'}`);
    for (const c of gateResult.checks) {
      out(`  ${c.passed ? 'PASS' : 'FAIL'}  [${c.kind}] ${c.name}${c.detail ? ' — ' + truncate(c.detail.replace(/\n/g, ' '), 320) : ''}`);
    }
    if (result.finalLoop) {
      out('最终验收未通过：已启动返工周期（重置 70/80/90）。请继续 next 或 run。');
      return 1;
    }
    if (!gateResult.passed) {
      const ss = stageState(ctx.state, String(flags.stage));
      if (ss.status === 'blocked') out('该阶段已 blocked：' + (ss.blockReason || ''));
      else out('可再次运行 next 为该阶段生成修复任务书（必须是新的顶层会话）。');
      return 1;
    }
    out('阶段完成。继续：node orchestrator.mjs next --run ' + ctx.runArg);
    return 0;
  } finally {
    await lock.release();
  }
}

function printOutcome(ctx, stage, outcome) {
  const ss = stageState(ctx.state, stage.id);
  if (outcome?.awaiting) { out(`阶段 ${stage.id} 正在等待手动校验，请先 gate。`); return; }
  if (outcome?.blocked) {
    out(`阶段 ${stage.id} 已阻塞：${ss.blockReason || ctx.state.stopReason || '未知原因'}`);
    return;
  }
  if (outcome?.finalLoop) {
    out(`阶段 ${stage.id} 触发最终验收返工：已重置 70/80/90，本次运行未全部完成。`);
    return;
  }
  if (ss.status === 'done') {
    const last = ss.attempts.at(-1);
    out(`阶段 ${stage.id} 完成（第 ${last?.n ?? '-'} 次，token ${last?.tokensUsed ?? '-'}）。`);
  } else {
    out(`阶段 ${stage.id} 当前状态：${ss.status}`);
  }
}

async function cmdRun(flags) {
  if (!flags.run || flags.run === true) throw new UsageError('缺少 --run <dir>');
  const ctx = await loadContext(String(flags.run), flags, { resolve: true });
  const lock = await acquireLock(ctx.paths, 'run');
  try {
    const { state, stages, config, paths } = ctx;
    const jobs = Math.max(1, asInt(flags.jobs, config.jobs || 1));
    const manual = asBool(flags.manual, false);
    const stageId = flags.stage && flags.stage !== true ? String(flags.stage) : null;
    if (flags['allow-subagents'] !== undefined) {
      err('注意：--allow-subagents 已移除且无效。会话内子代理与 workflow/ralph 始终禁止；多智能体通过编排器另开独立顶层会话实现。');
    }

    if (manual) {
      const result = await prepareManualNext({ ctx, stageId });
      return await printNextResult(ctx, result);
    }

    if (!ctx.resolved) {
      err('未找到可用的 DSH CLI（headless）。');
      err('  · 请先运行 doctor 检查，并配置 DSH_CLI 或 run 的 config.json → dsh.command；');
      err('  · 或使用手动模式：node orchestrator.mjs run --manual --run ' + ctx.runArg);
      return 1;
    }

    const awaiting = awaitingAttempt(stages, state);
    if (awaiting) {
      err(`阶段 ${awaiting.stage.id} 有待校验的手动尝试；请先 gate --stage ${awaiting.stage.id}，再继续自动运行。`);
      return 1;
    }

    if (stageId) {
      const stage = stageById(stages, stageId);
      const ss = stageState(state, stage.id);
      if (ss.status === 'done') {
        err(`阶段 ${stage.id} 已完成，不能重复执行。`);
        return 1;
      }
      if (ss.status === 'awaiting') {
        err(`阶段 ${stage.id} 正在等待手动校验，请先 gate。`);
        return 1;
      }
      const done = doneIds(state);
      const missing = (stage.dependsOn || []).filter((d) => !done.has(d));
      if (missing.length) {
        err(`阶段 ${stage.id} 的依赖尚未完成：${missing.join('、')}`);
        return 1;
      }
      out(`执行阶段 ${stage.id}（${stage.title}）…`);
      const outcome = await runStageAuto({ ctx, stage });
      refreshRunStatus(state, stages, { keepRunning: false });
      await ctx.persist();
      printOutcome(ctx, stage, outcome);
      return outcome?.blocked ? 1 : 0;
    }

    out(`开始运行 ${state.runId}（jobs=${jobs}，默认串行/同组并行，每阶段/修复均为新顶层会话）`);
    let lastBatchKey = '';
    for (;;) {
      if (state.status === 'blocked') break;
      const ready = computeReadyStages(stages, state);
      if (ready.length === 0) break;
      const batch = selectBatch({ stages, state, jobs });
      if (!batch.length) break;
      const key = batch.map((s) => s.id).join('+');
      const msg = `▶ ${batch.map((s) => s.id).join(' + ')}${batch.length > 1 ? `（并行 ${batch.length} 个顶层会话）` : ''}`;
      if (key !== lastBatchKey) out(msg);
      lastBatchKey = key;
      const outcomes = await Promise.all(batch.map(async (stage) => {
        const ignoreScopes = batch.filter((b) => b.id !== stage.id).flatMap((b) => b.writes || []);
        const o = await runStageAuto({ ctx, stage, ignoreScopes });
        return { stage, outcome: o };
      }));
      for (const { stage, outcome } of outcomes) {
        printOutcome(ctx, stage, outcome);
      }
      if (state.status === 'blocked') break;
    }
    refreshRunStatus(state, stages, { keepRunning: false });
    await ctx.persist();
    out('');
    out(`运行结束：状态=${state.status}；阶段完成 ${stages.filter((s) => state.stages[s.id]?.status === 'done').length}/${stages.length}；顶层会话 ${state.budgets.sessionsStarted}/${config.limits.maxSessions}；token ${state.budgets.tokensUsed}/${config.limits.maxTotalTokens}`);
    if (state.stopReason) out('阻塞原因：' + state.stopReason);
    if (state.status === 'completed') {
      out('全部阶段完成。交付说明：' + path.join(state.workspace, 'DELIVERY.md'));
      return 0;
    }
    if (state.finalCycles > 0 && stages.some((s) => ['pending', 'failed'].includes(state.stages[s.id]?.status))) {
      out('存在待继续的阶段（例如最终验收返工后重置的 70/80/90）；可再次 run 继续。');
      return 0;
    }
    return state.status === 'blocked' ? 1 : 0;
  } finally {
    await lock.release();
  }
}

async function cmdUnblock(flags) {
  if (!flags.stage || flags.stage === true) throw new UsageError('unblock 需要 --stage <id>');
  const ctx = await loadContext(String(flags.run || ''), flags, { resolve: false });
  const lock = await acquireLock(ctx.paths, 'unblock');
  try {
    const stage = stageById(ctx.stages, String(flags.stage));
    const ss = stageState(ctx.state, stage.id);
    if (ss.status !== 'blocked' && ss.status !== 'failed') {
      out(`阶段 ${stage.id} 当前不是 blocked（状态 ${ss.status}），无需解锁。`);
      return 0;
    }
    ss.status = 'pending';
    ss.attemptsInCycle = 0;
    ss.gate = null;
    ss.blockReason = null;
    if (ctx.state.stopReason && ctx.state.stopReason.startsWith(stage.id)) ctx.state.stopReason = null;
    for (const s of ctx.stages) {
      if (stageState(ctx.state, s.id).status === 'blocked') { ctx.state.status = 'blocked'; break; }
    }
    if (!ctx.state.stopReason) {
      refreshRunStatus(ctx.state, ctx.stages, { keepRunning: false });
      ctx.state.stopReason = null;
    }
    await ctx.persist();
    out(`已解除阶段 ${stage.id} 的阻塞（保留此前尝试记录）。下一步：run --stage ${stage.id}（自动）或 next --stage ${stage.id}（手动）。`);
    out('提示：若阻塞来自缺少 headless 凭据，请改用手动模式；若来自成本守卫，请先调高配置上限并确认成本。');
    return 0;
  } finally {
    await lock.release();
  }
}

async function cmdInstallSkill(flags) {
  const scope = flags.scope === 'user' ? 'user' : 'project';
  const projectRoot = flags['project-root'] && flags['project-root'] !== true ? path.resolve(String(flags['project-root'])) : process.cwd();
  const destBase = scope === 'user'
    ? path.join(process.env.DSH_HOME || path.join(os.homedir(), '.dsh'), 'skills')
    : path.join(projectRoot, '.dsh', 'skills');
  const dest = path.join(destBase, 'shenzhen-ai-orchestrator');
  if (isInside(KIT_ROOT, dest)) throw new UsageError('安装目标位于套件目录内部，会导致递归复制；请选择其他项目根目录。');
  if (exists(dest) && !asBool(flags.force, false)) {
    throw new UsageError(`目标已存在：${dest}\n确认要替换请加 --force。`);
  }
  if (exists(dest) && asBool(flags.force, false)) await fsp.rm(dest, { recursive: true, force: true });
  await ensureDir(destBase);
  // 复制整个套件（排除运行目录/缓存/依赖/版本库），让安装副本也能独立跑 check-kit 与自测。
  const skip = new Set(['runs', 'node_modules', '.git', '.cache', '.dsh', '.lock']);
  const items = (await fsp.readdir(KIT_ROOT, { withFileTypes: true }))
    .map((e) => e.name)
    .filter((name) => !skip.has(name));
  for (const item of items) {
    const src = path.join(KIT_ROOT, item);
    if (item === 'runs' || item === '.git' || item === 'node_modules') continue;
    if (!exists(src)) continue;
    await copyTree(src, path.join(dest, item), (p, isDir) => {
      const name = path.basename(p);
      if (isDir && ['node_modules', '.git', 'runs', '.cache'].includes(name)) return false;
      return true;
    });
  }
  const skillFile = path.join(dest, 'SKILL.md');
  const text = await fsp.readFile(skillFile, 'utf8');
  if (!/^---\n[\s\S]*?name:\s*shenzhen-ai-orchestrator[\s\S]*?\n---/.test(text)) {
    throw new Error('安装后的 SKILL.md 校验失败：缺少合法 frontmatter');
  }
  out(`已安装 DSH skill：${dest}`);
  out(`  scope=${scope}${scope === 'project' ? `（项目根 ${projectRoot}）` : ''}`);
  out('DSH 将在下一次技能目录刷新时发现它（无需重启；新会话中可直接 /shenzhen-ai-orchestrator 或由模型加载）。');
  out(`该副本自带可执行编排器：node ${path.join(dest, 'orchestrator.mjs')} --help`);
  return 0;
}

async function main() {
  const { positional, flags } = parseArgs(process.argv.slice(2));
  const cmd = positional[0] || (flags.help ? 'help' : '');
  if (!cmd || cmd === 'help' || flags.help) { out(HELP); return 0; }
  switch (cmd) {
    case 'init': return cmdInit(flags);
    case 'doctor': return cmdDoctor(flags);
    case 'status': return cmdStatus(flags);
    case 'next': return cmdNext(flags);
    case 'gate': return cmdGate(flags);
    case 'run': return cmdRun(flags);
    case 'unblock': return cmdUnblock(flags);
    case 'install-skill': return cmdInstallSkill(flags);
    default:
      err(`未知命令：${cmd}\n`);
      err(HELP);
      return 2;
  }
}

main().then((code) => { process.exitCode = typeof code === 'number' ? code : 0; }).catch((e) => {
  if (e instanceof UsageError) {
    err('错误：' + e.message);
    process.exitCode = 2;
  } else {
    err('错误：' + (e?.stack || e?.message || String(e)));
    process.exitCode = 1;
  }
});
