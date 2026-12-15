// 交付物B · 运行目录、状态与锁
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import {
  KIT_ROOT, nowIso, ensureDir, ensureDirSync, readJson, writeJson, copyTree, exists, asInt, relPosix,
} from './util.mjs';
import { loadKitConfig, writeRunConfig, deepMerge } from './config.mjs';
import { loadStages } from './stages.mjs';

export const RUN_DIRS = [
  'seed', 'prompts', 'reports', 'handoffs', 'logs', 'gates', 'snapshots', 'plans', 'delivery', 'workspace',
];

export function runPaths(runDir) {
  const root = path.resolve(runDir);
  return {
    root,
    kitRoot: KIT_ROOT,
    state: path.join(root, 'state.json'),
    config: path.join(root, 'config.json'),
    lock: path.join(root, '.lock'),
    seed: path.join(root, 'seed'),
    prompts: path.join(root, 'prompts'),
    reports: path.join(root, 'reports'),
    handoffs: path.join(root, 'handoffs'),
    logs: path.join(root, 'logs'),
    gates: path.join(root, 'gates'),
    snapshots: path.join(root, 'snapshots'),
    plans: path.join(root, 'plans'),
    delivery: path.join(root, 'delivery'),
    workspace: path.join(root, 'workspace'),
  };
}

export function stageReportPath(paths, stageId) {
  return path.join(paths.reports, `${stageId}.md`);
}

export function stageHandoffPath(paths, stageId) {
  return path.join(paths.handoffs, `${stageId}.json`);
}

/**
 * worker 会话的写目标放在工作区内（.orchestrator/），这样在 DSH 的
 * workspace-write 沙箱（含不识别 --add-dir 的 Windows ACL 后端）下也能写入。
 * 编排器在门禁时把它们复制到运行目录的 reports/ 与 handoffs/ 作为归档证据。
 */
export function workerStageReportPath(paths, stageId) {
  return path.join(paths.workspace, '.orchestrator', 'reports', `${stageId}.md`);
}

export function workerStageHandoffPath(paths, stageId) {
  return path.join(paths.workspace, '.orchestrator', 'handoffs', `${stageId}.json`);
}

export function stageGatePath(paths, stageId) {
  return path.join(paths.gates, `${stageId}.json`);
}

export function stageSnapshotPath(paths, stageId) {
  return path.join(paths.snapshots, `${stageId}.json`);
}

export async function initRun({ runDir, workspace = null, force = false, title = '模拟城市：深圳AI之都', providerConfig = null }) {
  const paths = runPaths(runDir);
  const hasState = exists(paths.state);
  if (hasState && !force) {
    throw new Error(`运行目录已有 state.json：${paths.root}\n为避免覆盖已有进度，请换一个目录，或确认后加 --force。`);
  }
  // 只有“已初始化的 B 运行目录（有 state.json）”才允许 --force 清理其受管文件。
  // 非空但没有 state.json 的普通目录一律拒绝（即使 --force），避免把用户文件当运行草稿删掉。
  let existingEntries = [];
  if (exists(paths.root)) {
    try { existingEntries = await fsp.readdir(paths.root); } catch { existingEntries = []; }
  }
  if (existingEntries.length > 0 && !hasState) {
    throw new Error(`目标目录非空，且没有可识别的 state.json：${paths.root}\n为避免误删/覆盖，拒绝在此初始化（即使加 --force 也不会清理它）。请换一个空目录。`);
  }
  if (force && hasState && exists(paths.root)) {
    // 只清理本工具管理的运行文件；不触碰外部 --workspace。
    for (const name of ['state.json', 'config.json', 'seed', 'prompts', 'reports', 'handoffs', 'logs', 'gates', 'snapshots', 'plans', 'delivery']) {
      await fsp.rm(path.join(paths.root, name), { recursive: true, force: true });
    }
    if (!workspace) await fsp.rm(paths.workspace, { recursive: true, force: true });
  }
  await ensureDir(paths.root);
  for (const d of RUN_DIRS) await ensureDir(path.join(paths.root, d));
  const ws = workspace ? path.resolve(workspace) : paths.workspace;
  await ensureDir(ws);

  const baseConfig = await loadKitConfig();
  const config = providerConfig ? deepMerge(baseConfig, providerConfig) : baseConfig;
  await writeRunConfig(paths.root, config);

  const seedSrc = path.join(KIT_ROOT, 'seed');
  if (!exists(seedSrc)) throw new Error(`套件缺少 seed 目录：${seedSrc}`);
  await copyTree(seedSrc, paths.seed);

  const state = {
    version: 1,
    runId: path.basename(paths.root),
    title,
    createdAt: nowIso(),
    updatedAt: nowIso(),
    status: 'initialized',
    kitRoot: KIT_ROOT,
    workspace: ws,
    current: null,
    finalCycles: 0,
    budgets: { sessionsStarted: 0, tokensUsed: 0, toolCalls: 0, childAgents: 0, unknownUsageSteps: 0 },
    stages: {},
    stopReason: null,
  };
  for (const stage of await loadStages()) {
    state.stages[stage.id] = { status: 'pending', attempts: [], attemptsInCycle: 0, completedAt: null, gate: null };
  }
  await saveState(paths, state);
  return { paths, state };
}

export async function loadState(paths) {
  const state = await readJson(paths.state);
  state.stages ||= {};
  state.budgets ||= { sessionsStarted: 0, tokensUsed: 0, toolCalls: 0, childAgents: 0, unknownUsageSteps: 0 };
  return state;
}

export async function saveState(paths, state) {
  state.updatedAt = nowIso();
  await writeJson(paths.state, state);
}

export function stageState(state, stageId) {
  if (!state.stages[stageId]) {
    state.stages[stageId] = { status: 'pending', attempts: [], attemptsInCycle: 0, completedAt: null, gate: null };
  }
  return state.stages[stageId];
}

export async function acquireLock(paths, label = 'orchestrator') {
  try {
    await fsp.writeFile(paths.lock, JSON.stringify({ pid: process.pid, at: nowIso(), label }), { flag: 'wx' });
  } catch (err) {
    let info = null;
    try { info = JSON.parse(await fsp.readFile(paths.lock, 'utf8')); } catch { /* damaged lock */ }
    let alive = false;
    if (info?.pid) {
      try { process.kill(info.pid, 0); alive = true; } catch { alive = false; }
    }
    if (alive && info.pid !== process.pid) {
      throw new Error(`该运行目录正被另一个编排器进程占用（pid=${info.pid}，${info.at || '未知时间'}）。`);
    }
    // 过期锁：删除后重试一次
    await fsp.rm(paths.lock, { force: true });
    await fsp.writeFile(paths.lock, JSON.stringify({ pid: process.pid, at: nowIso(), label }), { flag: 'wx' });
  }
  return {
    async release() {
      try {
        const info = JSON.parse(await fsp.readFile(paths.lock, 'utf8'));
        if (info.pid === process.pid) await fsp.rm(paths.lock, { force: true });
      } catch { /* ignore */ }
    },
  };
}

/** 根据 state 里记录的阶段列表，建立初始阶段占位（init 时已经建立；这里作为兼容补全）。 */
export function ensureStageStates(state, stageIds) {
  for (const id of stageIds) {
    if (!state.stages[id]) state.stages[id] = { status: 'pending', attempts: [], attemptsInCycle: 0, completedAt: null, gate: null };
  }
}

export function runSummary(state, stages) {
  const rows = stages.map((s) => {
    const st = state.stages[s.id] || { status: 'pending', attempts: [] };
    const done = st.attempts.filter((a) => a.status === 'done' || a.status === 'failed').length;
    return {
      id: s.id,
      title: s.title,
      status: st.status,
      attempts: st.attempts.length,
      lastTokens: st.attempts.at(-1)?.tokens ?? 0,
      maxTokens: s.budget?.maxTokens ?? 0,
    };
  });
  return {
    runId: state.runId,
    status: state.status,
    workspace: state.workspace,
    budgets: state.budgets,
    finalCycles: state.finalCycles,
    stopReason: state.stopReason,
    completed: rows.filter((r) => r.status === 'done').length,
    total: rows.length,
    stages: rows,
  };
}

export async function readHandoff(paths, stageId) {
  return readJson(stageHandoffPath(paths, stageId), null);
}

export async function recentStageReports(paths, stageIds) {
  const out = [];
  for (const id of stageIds) {
    const file = stageReportPath(paths, id);
    try {
      out.push({ id, text: await fsp.readFile(file, 'utf8') });
    } catch { /* absent */ }
  }
  return out;
}
