// 交付物B · 通用工具（Node 标准库，跨平台）
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

/** 套件根目录（lib 的上一级） */
export const KIT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const IS_WIN = process.platform === 'win32';

export function nowIso() {
  return new Date().toISOString();
}

export function stampCompact(date = new Date()) {
  const p = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}${p(date.getMonth() + 1)}${p(date.getDate())}-${p(date.getHours())}${p(date.getMinutes())}${p(date.getSeconds())}`;
}

export function toPosix(p) {
  return p.split(path.sep).join('/');
}

export function relPosix(root, target) {
  return toPosix(path.relative(root, target));
}

export function isInside(parent, child) {
  const rel = path.relative(parent, child);
  return rel === '' || (!rel.startsWith('..') && !path.isAbsolute(rel));
}

export async function ensureDir(dir) {
  await fsp.mkdir(dir, { recursive: true });
}

export function ensureDirSync(dir) {
  fs.mkdirSync(dir, { recursive: true });
}

export function exists(p) {
  try {
    fs.accessSync(p);
    return true;
  } catch {
    return false;
  }
}

export async function readJson(file, fallback) {
  try {
    const raw = await fsp.readFile(file, 'utf8');
    return JSON.parse(raw);
  } catch (err) {
    if (fallback !== undefined) return fallback;
    throw new Error(`无法读取 JSON：${file}（${err.message}）`);
  }
}

export function readJsonSync(file, fallback) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (err) {
    if (fallback !== undefined) return fallback;
    throw new Error(`无法读取 JSON：${file}（${err.message}）`);
  }
}

export async function writeJson(file, value) {
  await ensureDir(path.dirname(file));
  const tmp = `${file}.${process.pid}.tmp`;
  await fsp.writeFile(tmp, JSON.stringify(value, null, 2) + '\n', 'utf8');
  await fsp.rename(tmp, file);
}

export function writeJsonSync(file, value) {
  ensureDirSync(path.dirname(file));
  const tmp = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(value, null, 2) + '\n', 'utf8');
  fs.renameSync(tmp, file);
}

export async function writeText(file, text) {
  await ensureDir(path.dirname(file));
  await fsp.writeFile(file, text, 'utf8');
}

export async function readText(file, fallback = '') {
  try {
    return await fsp.readFile(file, 'utf8');
  } catch {
    return fallback;
  }
}

export function truncate(text, max, more = '\n…[已截断]') {
  if (typeof text !== 'string') return '';
  if (max <= 0) return '';
  if (text.length <= max) return text;
  return text.slice(0, Math.max(0, max - more.length)) + more;
}

export function byteLength(text) {
  return Buffer.byteLength(String(text), 'utf8');
}

export function sha1(text) {
  return crypto.createHash('sha1').update(text).digest('hex');
}

/** 递归复制目录；filter(src, isDir) 返回 false 跳过。 */
export async function copyTree(src, dest, filter = () => true) {
  const stat = await fsp.stat(src);
  if (stat.isDirectory()) {
    await ensureDir(dest);
    const entries = await fsp.readdir(src, { withFileTypes: true });
    for (const entry of entries) {
      const s = path.join(src, entry.name);
      const d = path.join(dest, entry.name);
      if (!filter(s, entry.isDirectory())) continue;
      await copyTree(s, d, filter);
    }
  } else if (stat.isFile()) {
    await ensureDir(path.dirname(dest));
    await fsp.copyFile(src, dest);
  }
}

export function parseArgs(argv) {
  const positional = [];
  const flags = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--') {
      positional.push(...argv.slice(i + 1));
      break;
    }
    if (a.startsWith('--')) {
      const eq = a.indexOf('=');
      let key = eq >= 0 ? a.slice(2, eq) : a.slice(2);
      let value;
      if (eq >= 0) value = a.slice(eq + 1);
      else if (i + 1 < argv.length && !argv[i + 1].startsWith('--')) value = argv[++i];
      else value = true;
      if (key.startsWith('no-')) {
        key = key.slice(3);
        value = false;
      }
      flags[key] = value;
    } else if (a.startsWith('-') && a.length > 1 && !a.startsWith('--')) {
      const key = a.slice(1);
      if (i + 1 < argv.length && !argv[i + 1].startsWith('-')) flags[key] = argv[++i];
      else flags[key] = true;
    } else {
      positional.push(a);
    }
  }
  return { positional, flags };
}

export function asArray(value, fallback = []) {
  if (value === undefined) return fallback;
  return Array.isArray(value) ? value : [value];
}

export function asInt(value, fallback) {
  if (value === undefined || value === true || value === false) return fallback;
  const n = Number(value);
  return Number.isFinite(n) ? Math.trunc(n) : fallback;
}

export function asBool(value, fallback = false) {
  if (value === undefined) return fallback;
  if (typeof value === 'boolean') return value;
  return ['1', 'true', 'yes', 'on'].includes(String(value).toLowerCase());
}

/** 将 glob 转成正则：支持 *、?、**；路径一律用 /。 */
export function globToRegExp(glob) {
  let g = String(glob).replaceAll('\\', '/');
  let re = '^';
  for (let i = 0; i < g.length; i++) {
    const c = g[i];
    if (c === '*') {
      if (g[i + 1] === '*') {
        if (g[i + 2] === '/') {
          re += '(?:.*/)?';
          i += 2;
        } else {
          re += '.*';
          i += 1;
        }
      } else {
        re += '[^/]*';
      }
    } else if (c === '?') {
      re += '[^/]';
    } else {
      re += c.replace(/[.+^${}()|[\]\\]/g, '\\$&');
    }
  }
  re += '$';
  return new RegExp(re);
}

export function matchGlob(relPath, glob) {
  return globToRegExp(glob).test(relPath);
}

/** 写范围匹配：完整文件、目录前缀（以 / 结尾）或 glob。 */
export function inScope(relPath, scopes) {
  for (const raw of scopes || []) {
    const scope = String(raw).replaceAll('\\', '/').replace(/^\.\//, '');
    if (scope === '**' || scope === '*') return true;
    if (scope.endsWith('/')) {
      if (relPath === scope.slice(0, -1) || relPath.startsWith(scope)) return true;
    } else if (!/[*?]/.test(scope)) {
      if (relPath === scope) return true;
    } else if (matchGlob(relPath, scope)) {
      return true;
    }
  }
  return false;
}

export function isIgnoredPath(relPath, ignore = []) {
  const r = relPath.replaceAll('\\', '/');
  for (const pat of ignore || []) {
    let p = String(pat).replaceAll('\\', '/');
    if (p.endsWith('/')) p = p + '**';
    if (inScope(r, [p])) return true;
  }
  return false;
}

/** 对工作区做一个轻量快照（路径→大小+mtime），用于写范围检查。 */
export async function snapshotWorkspace(workspace, ignore = []) {
  const files = {};
  async function walk(dir) {
    let entries;
    try {
      entries = await fsp.readdir(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      const abs = path.join(dir, entry.name);
      const rel = relPosix(workspace, abs);
      if (isIgnoredPath(rel, ignore)) continue;
      if (entry.isDirectory()) {
        await walk(abs);
      } else if (entry.isFile()) {
        try {
          const st = await fsp.stat(abs);
          let digest = null;
          if (st.size <= 2 * 1024 * 1024) {
            digest = crypto.createHash('sha1').update(await fsp.readFile(abs)).digest('hex');
          }
          files[rel] = { size: st.size, mtimeMs: Math.trunc(st.mtimeMs), sha1: digest };
        } catch {
          // 并发删除/移动导致读取失败：忽略
        }
      }
    }
  }
  await walk(workspace);
  return { createdAt: nowIso(), files };
}

export function diffSnapshots(before, after) {
  const changed = [];
  const a = before?.files || {};
  const b = after?.files || {};
  for (const [p, v] of Object.entries(b)) {
    const old = a[p];
    if (!old) changed.push({ path: p, change: 'added' });
    else {
      // 小文件比对 sha1；>2MB 的文件没有 hash，则至少比较 size+mtime，避免同尺寸覆盖大文件时漏检。
      const changedContent = old.sha1 && v.sha1
        ? (old.size !== v.size || old.sha1 !== v.sha1)
        : (old.size !== v.size || old.mtimeMs !== v.mtimeMs);
      if (changedContent) changed.push({ path: p, change: 'modified' });
    }
  }
  for (const p of Object.keys(a)) {
    if (!b[p]) changed.push({ path: p, change: 'deleted' });
  }
  return changed.sort((x, y) => x.path.localeCompare(y.path));
}

/** 杀掉一个子进程及其进程组（POSIX）或进程树（Windows）。 */
export function killTree(child, signal = 'SIGTERM') {
  if (!child || child.exitCode !== null || child.killed) return;
  const pid = child.pid;
  if (!pid) return;
  try {
    if (IS_WIN) {
      spawn('taskkill', ['/pid', String(pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true });
    } else {
      try {
        process.kill(-pid, signal);
      } catch {
        try { child.kill(signal); } catch { /* ignore */ }
      }
    }
  } catch {
    try { child.kill(signal); } catch { /* ignore */ }
  }
}

/**
 * 运行 shell 命令，输出落到日志；返回值包含退出码、超时标志、耗时、截断输出。
 * 用于阶段门命令与 doctor 探测。
 */
export function runShell(command, options = {}) {
  const {
    cwd = process.cwd(),
    timeoutMs = 600000,
    env = process.env,
    logPath = null,
    maxCapture = 200000,
    shell = true,
  } = options;
  return new Promise((resolve) => {
    const started = Date.now();
    let child;
    try {
      child = spawn(command, {
        cwd,
        env,
        shell,
        windowsHide: true,
        detached: !IS_WIN,
        stdio: ['ignore', 'pipe', 'pipe'],
      });
    } catch (err) {
      resolve({ exitCode: 127, signal: null, timedOut: false, durationMs: 0, output: String(err.message || err), logPath });
      return;
    }
    let out = '';
    let stderr = '';
    let timedOut = false;
    let finished = false;
    let logStream = null;
    if (logPath) {
      ensureDirSync(path.dirname(logPath));
      logStream = fs.createWriteStream(logPath, { flags: 'w' });
    }
    const cap = (s) => {
      if (out.length < maxCapture) out += s;
    };
    child.stdout.on('data', (chunk) => {
      const s = chunk.toString('utf8');
      cap(s);
      logStream?.write(chunk);
    });
    child.stderr.on('data', (chunk) => {
      const s = chunk.toString('utf8');
      if (stderr.length < 50000) stderr += s;
      logStream?.write(chunk);
    });
    const timer = setTimeout(() => {
      timedOut = true;
      killTree(child, 'SIGTERM');
      setTimeout(() => killTree(child, 'SIGKILL'), 2000).unref?.();
    }, Math.max(1000, timeoutMs));
    const done = (exitCode, signal, error) => {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      if (error) {
        out += `\n[spawn error] ${error.message || error}`;
      }
      logStream?.end();
      resolve({
        exitCode: typeof exitCode === 'number' ? exitCode : 1,
        signal: signal || null,
        timedOut,
        durationMs: Date.now() - started,
        output: out.slice(0, maxCapture),
        stderr: stderr.slice(0, 50000),
        logPath,
        error: error ? String(error.message || error) : undefined,
      });
    };
    child.on('error', (err) => done(127, null, err));
    child.on('close', (code, signal) => done(code ?? (timedOut ? 124 : 1), signal));
  });
}

export function platformCommandExists(name) {
  return new Promise((resolve) => {
    const cmd = IS_WIN ? `where ${name}` : `command -v ${name}`;
    runShell(cmd, { timeoutMs: 8000, maxCapture: 4000 }).then((r) => {
      resolve({ ok: r.exitCode === 0, path: (r.output || '').split(/\r?\n/).find(Boolean) || null });
    }).catch(() => resolve({ ok: false, path: null }));
  });
}

export function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function homeDir() {
  return process.env.DSH_HOME ? path.dirname(process.env.DSH_HOME) : os.homedir();
}

export function formatBytes(n) {
  if (!Number.isFinite(n)) return '-';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}
