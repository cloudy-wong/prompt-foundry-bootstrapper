// 交付物B · 配置默认值与合并
import path from 'node:path';
import { KIT_ROOT, readJson, writeJson, ensureDir, asBool, asInt } from './util.mjs';

export const DEFAULT_CONFIG = {
  version: 1,
  profile: 'headless',
  approvalPolicy: 'never',
  permissionMode: 'workspace-write',
  permissionOverrides: {},
  jobs: 1,
  dsh: {
    command: null,
    extraArgs: [],
    addDirs: [],
    // 就绪检查要看的凭据引用（不读取/不打印值）。provider 预设可替换它。
    credentialRefs: ['DEEPSEEK_API_KEY'],
  },
  // 自动模式下注入给 headless 进程（其 bash 工具会继承），让 npm/Gradle/Electron/Playwright
  // 的缓存放进工作区，避免 workspace-write 沙箱禁止写宿主缓存目录。已有环境变量优先，可覆盖。
  workerEnv: {},
  limits: {
    maxSessions: 24,
    maxTotalTokens: 3500000,
    maxPromptChars: 30000,
    gateCommandTimeoutSec: 600,
    maxReportChars: 40000,
    budgetOverrides: {},
  },
  repairs: 2,
  finalVerificationCycles: 1,
  scopeIgnore: [
    'node_modules/',
    '.git/',
    'dist/',
    'build/',
    'coverage/',
    'test-results/',
    'playwright-report/',
    '.vite/',
    '.cache/',
    '.orchestrator/',
    '.artifacts/e2e/',
    '.DS_Store',
    'npm-debug.log*',
  ],
};

export function deepMerge(base, override) {
  if (override === undefined) return structuredClone(base);
  if (Array.isArray(base) || Array.isArray(override)) return structuredClone(override);
  if (base && typeof base === 'object' && override && typeof override === 'object') {
    const out = structuredClone(base);
    for (const [k, v] of Object.entries(override)) {
      out[k] = k in base ? deepMerge(base[k], v) : structuredClone(v);
    }
    return out;
  }
  return structuredClone(override);
}

export async function loadKitConfig() {
  const file = path.join(KIT_ROOT, 'config', 'orchestrator.config.json');
  const user = await readJson(file, {});
  return deepMerge(DEFAULT_CONFIG, user);
}

export async function loadRunConfig(runDir) {
  const file = path.join(runDir, 'config.json');
  const user = await readJson(file, {});
  return deepMerge(DEFAULT_CONFIG, user);
}

export async function writeRunConfig(runDir, config) {
  await ensureDir(runDir);
  await writeJson(path.join(runDir, 'config.json'), config);
}

/** CLI 一次性覆盖：--jobs、--dsh-command、--permission */
export function applyCliOverrides(config, flags) {
  const c = structuredClone(config);
  if (flags.jobs !== undefined) c.jobs = Math.max(1, asInt(flags.jobs, 1));
  if (flags['dsh-command'] !== undefined && flags['dsh-command'] !== true) {
    const raw = String(flags['dsh-command']);
    if (raw.startsWith('[')) {
      try { c.dsh.command = JSON.parse(raw); } catch { c.dsh.command = raw; }
    } else if (raw.startsWith('node:')) {
      // "node:/path/to/dsh/lib/bin.js" → 用当前 Node 运行该脚本
      c.dsh.command = [process.execPath, raw.slice('node:'.length)];
    } else {
      c.dsh.command = raw;
    }
  }
  if (flags.permission !== undefined && flags.permission !== true) c.permissionMode = String(flags.permission);
  return c;
}

export function effectiveRepairs(stage, config) {
  return Math.max(0, asInt(stage.repairs ?? config.repairs, 2));
}

export function effectiveBudget(stage, config = null) {
  const base = {
    maxSeconds: Math.max(30, asInt(stage.budget?.maxSeconds, 1800)),
    maxTokens: Math.max(1000, asInt(stage.budget?.maxTokens, 150000)),
    maxToolCalls: Math.max(5, asInt(stage.budget?.maxToolCalls, 150)),
  };
  const outer = config?.limits?.budgetOverrides;
  const over = { ...(outer?.['*'] || {}), ...(outer?.[stage.id] || {}) };
  return {
    maxSeconds: Math.max(1, asInt(over.maxSeconds, base.maxSeconds)),
    maxTokens: Math.max(1, asInt(over.maxTokens, base.maxTokens)),
    maxToolCalls: Math.max(1, asInt(over.maxToolCalls, base.maxToolCalls)),
  };
}

export function effectivePermission(stage, config) {
  return config.permissionOverrides?.[stage.id] || config.permissionOverrides?.['*'] || config.permissionMode || 'workspace-write';
}

export function parseManualFlag(flags) {
  return asBool(flags.manual, false);
}
