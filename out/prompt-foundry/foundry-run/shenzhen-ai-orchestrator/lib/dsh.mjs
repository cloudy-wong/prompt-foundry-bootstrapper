// 交付物B · DSH CLI 解析与 headless 顶层会话驱动
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { spawn } from 'node:child_process';
import {
  KIT_ROOT, ensureDirSync, killTree, platformCommandExists, IS_WIN, exists, truncate,
} from './util.mjs';

const SUBAGENT_TOOLS = new Set(['subagent', 'subagent_fork']);
const ALWAYS_BANNED_TOOLS = new Set(['ralph', 'connector_subagent']);

/**
 * 解析如何调用 DSH CLI。返回 { source, command, baseArgs, env, shell } 或 null。
 * 顺序：config.dsh.command > 环境变量 DSH_CLI > PATH 上的 dsh > 桌面安装环境里的 CLI 入口。
 */
export async function resolveDsh(config) {
  const extra = Array.isArray(config?.dsh?.extraArgs)
    ? config.dsh.extraArgs.map((arg) => String(arg).replaceAll('{kit}', KIT_ROOT))
    : [];
  const normalize = (raw, source, env = {}) => {
    if (Array.isArray(raw)) {
      if (!raw.length) return null;
      const command = String(raw[0]);
      return { source, command, baseArgs: [...raw.slice(1).map(String), ...extra], env, shell: false };
    }
    if (typeof raw === 'string' && raw.trim()) {
      let cmd = raw.trim();
      if (/\.(mjs|cjs|js)$/i.test(cmd)) {
        return { source, command: process.execPath, baseArgs: [cmd, ...extra], env, shell: false };
      }
      return { source, command: cmd, baseArgs: [...extra], env, shell: IS_WIN && /\.(cmd|bat)$/i.test(cmd) };
    }
    return null;
  };

  if (config?.dsh?.command) {
    const r = normalize(config.dsh.command, 'config.dsh.command');
    if (r) return r;
  }
  if (process.env.DSH_CLI) {
    const r = normalize(process.env.DSH_CLI, 'env.DSH_CLI');
    if (r) return r;
  }
  const which = await platformCommandExists('dsh');
  if (which.ok) {
    return { source: 'PATH:dsh', command: 'dsh', baseArgs: [...extra], env: {}, shell: IS_WIN };
  }
  const nodeExe = process.env.DSH_NODE_EXECUTABLE;
  const installDir = process.env.DSH_INSTALL_DIR;
  if (nodeExe && installDir) {
    const cli = path.join(installDir, 'node_modules', '@deepseek-ai', 'dsh', 'lib', 'bin.js');
    // 桌面版安装目录位于 app.asar 时，普通 Node 无法 stat 包内路径；只要
    // DSH_NODE_EXECUTABLE 存在且安装目录看起来有效，就交给该运行时解析 ASAR。
    if (exists(nodeExe) && (exists(cli) || exists(path.join(installDir, 'package.json')) || /app\.asar$/i.test(installDir))) {
      return {
        source: 'desktop-env',
        command: nodeExe,
        baseArgs: [cli, ...extra],
        env: { ELECTRON_RUN_AS_NODE: '1' },
        shell: false,
      };
    }
  }
  return null;
}

export function dshDisplay(resolved) {
  if (!resolved) return '(未找到)';
  const parts = [resolved.command, ...resolved.baseArgs];
  return parts.map((p) => (/\s/.test(p) ? JSON.stringify(p) : p)).join(' ');
}

function envRefPresent(text, ref) {
  const escaped = ref.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return new RegExp(`^\\s*${escaped}\\s*=\\s*\\S+`, 'm').test(text);
}

/** 只解析 DSH 凭据存储的 refs 键名；绝不保留或打印键值。 */
function credentialStoreRefNames(text) {
  const found = new Set();
  let inRefs = false;
  for (const raw of text.split(/\r?\n/)) {
    if (/^refs:\s*$/.test(raw)) { inRefs = true; continue; }
    if (!inRefs) continue;
    if (/^\S/.test(raw)) { inRefs = false; continue; }
    const m = raw.match(/^\s+([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$/);
    if (m && m[2].trim()) found.add(m[1]);
  }
  return found;
}

/**
 * 列出指定凭据引用是否存在（绝不读取/打印值）。
 * 检查：进程环境、worker 工作区 .env、$DSH_HOME/.env、$DSH_HOME/.credentials.yaml 的 refs。
 * refs 默认是 DEEPSEEK_API_KEY；OpenCode Go 等 DSH 已配置的 provider 可换成自己的引用名。
 */
export async function credentialHints(workspace, refs = ['DEEPSEEK_API_KEY']) {
  const list = (Array.isArray(refs) && refs.length ? refs : ['DEEPSEEK_API_KEY'])
    .map((r) => String(r).trim()).filter(Boolean);
  const unique = [...new Set(list)];
  const checks = [];
  const home = process.env.DSH_HOME || path.join(process.env.HOME || process.env.USERPROFILE || '', '.dsh');
  const cwdEnv = path.join(workspace, '.env');
  const homeEnv = path.join(home, '.env');
  const storePath = path.join(home, '.credentials.yaml');
  let cwdText = null;
  let homeText = null;
  let storeText = null;
  try { cwdText = await fsp.readFile(cwdEnv, 'utf8'); } catch { /* absent */ }
  try { homeText = await fsp.readFile(homeEnv, 'utf8'); } catch { /* absent */ }
  try { storeText = await fsp.readFile(storePath, 'utf8'); } catch { /* absent */ }
  const storeRefs = storeText ? credentialStoreRefNames(storeText) : new Set();
  for (const ref of unique) {
    checks.push({
      ref, optional: true, source: 'env',
      name: `环境变量 ${ref}`, present: Boolean(process.env[ref]),
    });
    checks.push({
      ref, optional: true, source: 'workspace-env',
      name: `${cwdEnv} 中的 ${ref}`, present: Boolean(cwdText && envRefPresent(cwdText, ref)),
    });
    checks.push({
      ref, optional: true, source: 'dsh-home-env',
      name: `${homeEnv} 中的 ${ref}`, present: Boolean(homeText && envRefPresent(homeText, ref)),
    });
    checks.push({
      ref, optional: true, source: 'dsh-credentials',
      name: `${storePath} 中的 ${ref}`, present: storeRefs.has(ref),
    });
  }
  return checks;
}

/**
 * 启动一个新的 DSH headless 顶层会话（不传 --session-id），消费 NDJSON 事件流。
 * 这是“新开顶层会话”的执行原语。
 */
export function runHeadlessSession({
  resolved,
  config,
  prompt,
  cwd,
  permissionMode,
  logPath,
  stderrPath,
  budget,
}) {
  const args = [
    ...resolved.baseArgs,
    '--profile', String(config.profile || 'headless'),
    '--json',
    '--permission-mode', String(permissionMode),
    '--approval-policy', String(config.approvalPolicy || 'never'),
  ];
  for (const dir of config?.dsh?.addDirs || []) args.push('--add-dir', String(dir));
  args.push('-');

  ensureDirSync(path.dirname(logPath));
  ensureDirSync(path.dirname(stderrPath));
  const logStream = fs.createWriteStream(logPath, { flags: 'w' });
  const errStream = fs.createWriteStream(stderrPath, { flags: 'w' });

  return new Promise((resolve) => {
    let child;
    try {
      const cacheRoot = path.join(cwd, '.cache');
      const cacheDefaults = {
        npm_config_cache: path.join(cacheRoot, 'npm'),
        XDG_CACHE_HOME: path.join(cacheRoot, 'xdg'),
        GRADLE_USER_HOME: path.join(cacheRoot, 'gradle'),
        ELECTRON_CACHE: path.join(cacheRoot, 'electron'),
        electron_config_cache: path.join(cacheRoot, 'electron'),
        PLAYWRIGHT_BROWSERS_PATH: path.join(cacheRoot, 'ms-playwright'),
      };
      const baseEnv = { ...process.env };
      for (const [k, v] of Object.entries(cacheDefaults)) {
        if (!baseEnv[k]) baseEnv[k] = v;
      }
      const childEnv = {
        ...baseEnv,
        ...resolved.env,
        ...(config?.workerEnv || {}),
        NO_COLOR: '1',
      };
      child = spawn(resolved.command, args, {
        cwd,
        env: childEnv,
        shell: resolved.shell,
        windowsHide: true,
        detached: !IS_WIN,
        stdio: ['pipe', 'pipe', 'pipe'],
      });
    } catch (err) {
      logStream.end();
      errStream.end();
      resolve({
        ok: false, error: `无法启动 DSH：${err.message}`, guardViolation: null, exitCode: 127,
        sessionId: null, tokensUsed: 0, toolCalls: 0, childAgents: 0, finalText: '', finalReason: null,
      });
      return;
    }

    const state = {
      startedAt: Date.now(),
      sessionId: null,
      finalText: '',
      finalReason: null,
      finalSeen: false,
      tokensUsed: 0,
      unknownUsageSteps: 0,
      toolCalls: 0,
      childAgents: 0,
      guardViolation: null,
      timedOut: false,
      parseErrors: 0,
      stderrTail: '',
      stdoutBuf: '',
      spawnError: null,
      closed: false,
    };
    let killTimer = null;
    let forceKillTimer = null;

    const finishGuard = (reason) => {
      if (state.guardViolation) return;
      state.guardViolation = reason;
      killTree(child, 'SIGTERM');
      forceKillTimer = setTimeout(() => killTree(child, 'SIGKILL'), 3000);
      forceKillTimer.unref?.();
    };

    const budgetMaxSeconds = budget?.maxSeconds ?? 1800;
    const budgetMaxTokens = budget?.maxTokens ?? 150000;
    const budgetMaxCalls = budget?.maxToolCalls ?? 150;

    const wallTimer = setTimeout(() => {
      state.timedOut = true;
      finishGuard(`超过单会话时长上限 ${budgetMaxSeconds}s`);
    }, Math.max(1000, budgetMaxSeconds * 1000));
    wallTimer.unref?.();

    const inspect = (event) => {
      if (!event || typeof event !== 'object') return;
      if (event.type === 'session' && event.sessionId) {
        state.sessionId = event.sessionId;
      } else if (event.type === 'status' && event.phase === 'step_end') {
        if (event.usage) {
          const u = event.usage;
          const total = Number.isFinite(u.totalTokens)
            ? u.totalTokens
            : (Number(u.inputTokens) || 0) + (Number(u.outputTokens) || 0);
          state.tokensUsed += Number(total) || 0;
        } else {
          state.unknownUsageSteps += 1;
        }
        if (state.tokensUsed > budgetMaxTokens) {
          finishGuard(`超过单会话 token 上限：${state.tokensUsed} > ${budgetMaxTokens}`);
        }
      } else if (event.type === 'tool_call') {
        state.toolCalls += 1;
        const tool = String(event.tool || '');
        if (SUBAGENT_TOOLS.has(tool)) {
          state.childAgents += 1;
          // 嵌套子代理的消耗不进入父会话 usage/tool_call 流，无法用本守卫严格记账。
          // 为了让 token/工具上限是真实硬限制，B 始终禁止会话内子代理；多智能体通过独立顶层会话（并行 QA 等）实现。
          finishGuard(`检测到会话内 ${tool} 调用；交付物B 禁止嵌套子代理（其消耗无法进入本会话的 token/tool 守卫）`);
        } else if (tool === 'workflow') {
          finishGuard('检测到 workflow 调用；交付物B 禁止在单会话内 fan-out 工作流');
        } else if (ALWAYS_BANNED_TOOLS.has(tool)) {
          finishGuard(`检测到被禁止的 ${tool} 调用`);
        }
        if (state.toolCalls > budgetMaxCalls) {
          finishGuard(`超过单会话工具调用上限 ${budgetMaxCalls}`);
        }
      } else if (event.type === 'final') {
        state.finalSeen = true;
        state.finalText = typeof event.text === 'string' ? event.text : '';
        state.finalReason = event.reason ?? null;
        if (event.sessionId) state.sessionId = event.sessionId;
      } else if (event.type === 'error') {
        state.spawnError = event.message || 'headless 报告错误事件';
      }
    };

    child.stdout.on('data', (chunk) => {
      const text = chunk.toString('utf8');
      logStream.write(text);
      state.stdoutBuf += text;
      let idx;
      while ((idx = state.stdoutBuf.indexOf('\n')) >= 0) {
        const line = state.stdoutBuf.slice(0, idx).trim();
        state.stdoutBuf = state.stdoutBuf.slice(idx + 1);
        if (!line) continue;
        try {
          inspect(JSON.parse(line));
        } catch {
          state.parseErrors += 1;
        }
      }
    });
    child.stderr.on('data', (chunk) => {
      const text = chunk.toString('utf8');
      errStream.write(text);
      state.stderrTail = (state.stderrTail + text).slice(-16000);
    });
    child.on('error', (err) => {
      state.spawnError = err.message || String(err);
    });
    child.on('close', (code, signal) => {
      if (state.closed) return;
      state.closed = true;
      clearTimeout(wallTimer);
      clearTimeout(killTimer);
      clearTimeout(forceKillTimer);
      if (state.stdoutBuf.trim()) {
        try { inspect(JSON.parse(state.stdoutBuf.trim())); } catch { state.parseErrors += 1; }
      }
      logStream.end();
      errStream.end();
      const reasonKind = state.finalReason && typeof state.finalReason === 'object' ? state.finalReason.kind : state.finalReason;
      const completed = code === 0 && state.finalSeen && reasonKind === 'completed';
      let error = null;
      if (state.guardViolation) error = `GUARD: ${state.guardViolation}`;
      else if (state.timedOut) error = 'TIMEOUT';
      else if (state.spawnError) error = `DSH 错误：${state.spawnError}`;
      else if (!completed) error = `DSH 未正常完成（exit=${code}, signal=${signal || '-'}, final=${state.finalSeen ? reasonKind : 'missing'}）`;
      resolve({
        ok: completed && !state.guardViolation && !state.timedOut,
        error,
        exitCode: code,
        signal: signal || null,
        sessionId: state.sessionId,
        tokensUsed: state.tokensUsed,
        unknownUsageSteps: state.unknownUsageSteps,
        toolCalls: state.toolCalls,
        childAgents: state.childAgents,
        wallMs: Date.now() - state.startedAt,
        finalText: state.finalText,
        finalReason: state.finalReason,
        guardViolation: state.guardViolation,
        timedOut: state.timedOut,
        parseErrors: state.parseErrors,
        stderrTail: state.stderrTail,
        logPath,
        stderrPath,
      });
    });

    try {
      child.stdin.write(prompt);
      child.stdin.end();
    } catch {
      // 如果进程已经退出，close/error 会给出原因
    }
  });
}

/** 只跑 CLI 帮助类命令，不启动模型会话；用于 doctor 检查。 */
export function probeDshHelp(resolved) {
  return new Promise((resolve) => {
    const probe = (extraArgs) => new Promise((res) => {
      let child;
      try {
        child = spawn(resolved.command, [...resolved.baseArgs, '--profile', 'headless', ...extraArgs], {
          env: { ...process.env, ...resolved.env, NO_COLOR: '1' },
          shell: resolved.shell,
          windowsHide: true,
          detached: !IS_WIN,
          stdio: ['ignore', 'pipe', 'pipe'],
        });
      } catch (err) {
        res({ exitCode: 127, output: String(err.message || err) });
        return;
      }
      let out = '';
      let err = '';
      const timer = setTimeout(() => killTree(child), 20000);
      child.stdout.on('data', (c) => { out += c.toString('utf8'); });
      child.stderr.on('data', (c) => { err += c.toString('utf8'); });
      child.on('error', (e) => { clearTimeout(timer); res({ exitCode: 127, output: String(e.message || e) }); });
      child.on('close', (code) => {
        clearTimeout(timer);
        res({ exitCode: code ?? 1, output: truncate(out + '\n' + err, 6000) });
      });
    });
    probe(['--help']).then((help) => {
      resolve({ helpExitCode: help.exitCode, helpOutput: help.output });
    });
  });
}
