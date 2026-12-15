#!/usr/bin/env node
// 测试用假 DSH 运行器：不调用任何模型，只按场景脚本消费 prompt、发出 NDJSON 事件并写产物。
// 真实 DSH 的事件格式依据：安装包 dsh-headless/src/json-stream.ts（session/status/tool_call/tool_result/text/final）。
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import zlib from 'node:zlib';
import { spawnSync } from 'node:child_process';

const args = process.argv.slice(2);
const prompt = fs.readFileSync(0, 'utf8');

function fail(msg) {
  process.stderr.write(`fake-dsh: ${msg}\n`);
  process.exit(2);
}
const stageMatch = prompt.match(/^# 阶段任务书：([a-zA-Z0-9_-]+) ·/m);
if (!stageMatch) fail('无法从 prompt 解析阶段 id');
const stageId = stageMatch[1];
const attemptMatch = prompt.match(/第 (\d+) 次尝试/);
const attemptNo = attemptMatch ? Number(attemptMatch[1]) : 1;
const reportPath = (prompt.match(/阶段报告（写到[^`\n]*?）[：:]\s*`([^`]+)`/) || prompt.match(/阶段报告写入：`([^`]+)`/) || [])[1];
const handoffPath = (prompt.match(/handoff（写到[^`\n]*?）[：:]\s*`([^`]+)`/) || prompt.match(/handoff 写入：`([^`]+)`/) || [])[1];
if (!reportPath || !handoffPath) fail('无法从 prompt 解析报告/handoff 路径');

const scenarioPath = process.env.FAKE_DSH_SCENARIO;
if (!scenarioPath) fail('缺少 FAKE_DSH_SCENARIO');
let scenario;
try { scenario = JSON.parse(fs.readFileSync(scenarioPath, 'utf8')); } catch (e) { fail('场景文件读取失败：' + e.message); }
const stagePlan = scenario.stages?.[stageId];
if (!stagePlan) fail(`场景缺少阶段 ${stageId}`);
const attempts = stagePlan.attempts || stagePlan;
const behavior = (Array.isArray(attempts) ? attempts[attemptNo - 1] : attempts) || (Array.isArray(attempts) ? attempts.at(-1) : attempts) || {};
if (!behavior) fail(`阶段 ${stageId} 没有第 ${attemptNo} 次尝试的场景`);
if (behavior.skip) fail('场景要求失败退出');

const cwd = process.cwd();
const sessionId = `session-fake-${crypto.randomUUID()}`;
const logFile = process.env.FAKE_DSH_LOG;
const startedAt = Date.now();
function logObj(obj) {
  if (!logFile) return;
  try {
    fs.mkdirSync(path.dirname(logFile), { recursive: true });
    fs.appendFileSync(logFile, JSON.stringify(obj) + '\n');
  } catch { /* ignore */ }
}
function emit(obj) {
  process.stdout.write(JSON.stringify(obj) + '\n');
}
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
function writeFileSafe(rel, content) {
  const abs = path.resolve(cwd, rel);
  const root = path.resolve(cwd);
  if (!(abs === root || abs.startsWith(root + path.sep))) fail(`路径越界：${rel}`);
  fs.mkdirSync(path.dirname(abs), { recursive: true });
  fs.writeFileSync(abs, content);
}
function defaultReport(files) {
  return `# 阶段报告 · ${stageId}\n\n## 完成内容\n本阶段（${stageId}）由假 DSH 运行器按测试场景执行。它写入了本阶段场景要求的文件，并由编排器独立检查 handoff、报告与门禁。这里记录实际产出，作为交付物B流程自测的一部分，不冒充真实游戏实现。\n\n## 验证证据\n- 假运行器 session：${sessionId}\n- 写入文件数：${files.length}\n- 实际命令与退出码以 handoff 为准。\n\n## 遗留问题\n无。并非真实游戏内容，仅用于编排器自测。\n\n## 交接说明\n以 handoff.json 为准；测试场景不涉及真实产品实现。\n`;
}

// 生成一张真实可解码的 PNG（640×400、彩色纹理），供假 DSH 测试 verify-delivery 的图片校验。
let pngCache = null;
function makeTestPng() {
  if (pngCache) return pngCache;
  const width = 640;
  const height = 400;
  const crcTable = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    crcTable[n] = c >>> 0;
  }
  const crc32 = (buf) => {
    let c = 0xffffffff;
    for (let i = 0; i < buf.length; i++) c = crcTable[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  };
  const chunk = (type, data) => {
    const len = Buffer.alloc(4);
    len.writeUInt32BE(data.length, 0);
    const typeBuf = Buffer.from(type, 'ascii');
    const crcBuf = Buffer.alloc(4);
    crcBuf.writeUInt32BE(crc32(Buffer.concat([typeBuf, data])), 0);
    return Buffer.concat([len, typeBuf, data, crcBuf]);
  };
  const raw = Buffer.alloc((width * 3 + 1) * height);
  for (let y = 0; y < height; y++) {
    const row = y * (width * 3 + 1);
    raw[row] = 0;
    for (let x = 0; x < width; x++) {
      const i = row + 1 + x * 3;
      raw[i] = (x * 255 / width + (x * y) % 23) & 0xff;
      raw[i + 1] = (y * 255 / height + (x * 7) % 31) & 0xff;
      raw[i + 2] = ((x + y + ((x * 13) ^ (y * 5))) & 0xff);
    }
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8; ihdr[9] = 2; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
  const text = chunk('tEXt', Buffer.from('Comment\0' + 'fake DSH test screenshot, not a real game frame. '.repeat(20), 'latin1'));
  pngCache = Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', ihdr),
    chunk('IDAT', zlib.deflateSync(raw, { level: 6 })),
    text,
    chunk('IEND', Buffer.alloc(0)),
  ]);
  return pngCache;
}

function makeZip(kind, rel) {
  const outAbs = path.resolve(cwd, rel);
  fs.mkdirSync(path.dirname(outAbs), { recursive: true });
  fs.rmSync(outAbs, { force: true });
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'fake-dsh-'));
  const rand = (n) => crypto.randomBytes(n);
  let zipRoot = tmp;
  if (kind === 'win') {
    fs.mkdirSync(path.join(tmp, 'ShenzhenAI-win-x64', 'resources'), { recursive: true });
    fs.writeFileSync(path.join(tmp, 'ShenzhenAI-win-x64', 'ShenzhenAI.exe'), Buffer.concat([Buffer.from('MZ'), rand(300 * 1024)]));
    fs.writeFileSync(path.join(tmp, 'ShenzhenAI-win-x64', 'resources', 'app.asar'), rand(1200 * 1024));
    const r = spawnSync('zip', ['-q', '-r', outAbs, '.'], { cwd: path.join(tmp, 'ShenzhenAI-win-x64') });
    if (r.status !== 0) throw new Error('zip 创建失败：' + (r.stderr?.toString() || ''));
  } else if (kind === 'apk') {
    fs.mkdirSync(path.join(tmp, 'assets', 'public'), { recursive: true });
    fs.writeFileSync(path.join(tmp, 'AndroidManifest.xml'), rand(4 * 1024));
    fs.writeFileSync(path.join(tmp, 'classes.dex'), rand(24 * 1024));
    fs.writeFileSync(path.join(tmp, 'resources.arsc'), rand(1400 * 1024));
    fs.writeFileSync(path.join(tmp, 'assets', 'public', 'index.html'), '<!doctype html><html><body>fake apk</body></html>');
    const r = spawnSync('zip', ['-q', '-r', outAbs, '.'], { cwd: tmp });
    if (r.status !== 0) throw new Error('zip 创建失败：' + (r.stderr?.toString() || ''));
  } else if (kind === 'linux') {
    const dir = path.join(tmp, 'ShenzhenAI-linux-x64');
    fs.mkdirSync(path.join(dir, 'resources'), { recursive: true });
    fs.writeFileSync(path.join(dir, 'ShenzhenAI'), '#!/bin/sh\necho fake\n');
    fs.chmodSync(path.join(dir, 'ShenzhenAI'), 0o755);
    fs.writeFileSync(path.join(dir, 'resources', 'app.asar'), rand(1400 * 1024));
    const r = spawnSync('tar', ['-czf', outAbs, '-C', tmp, 'ShenzhenAI-linux-x64']);
    if (r.status !== 0) throw new Error('tar 创建失败：' + (r.stderr?.toString() || ''));
  } else {
    throw new Error('未知归档类型：' + kind);
  }
  fs.rmSync(tmp, { recursive: true, force: true });
  zipRoot = null;
  return outAbs;
}

async function main() {
  logObj({
    event: 'start', stageId, attemptNo, sessionId, cwd, pid: process.pid, args, startedAt,
    npmCache: process.env.npm_config_cache || null,
    playwrightBrowsers: process.env.PLAYWRIGHT_BROWSERS_PATH || null,
  });
  emit({ type: 'session', sessionId, cwd });
  emit({ type: 'status', phase: 'turn_start', turn: 1 });

  const tools = behavior.tools || [];
  for (const t of tools) {
    const tool = typeof t === 'string' ? t : t.tool;
    emit({ type: 'tool_call', callId: crypto.randomUUID(), tool, input: {} });
    emit({ type: 'tool_result', callId: crypto.randomUUID(), status: 'completed', result: 'fake tool result' });
  }

  // step usage 事件
  if (!behavior.noUsage) {
    const tokens = behavior.tokens !== undefined ? behavior.tokens : 1200;
    const chunks = Array.isArray(tokens) ? tokens : [tokens];
    chunks.forEach((totalTokens, i) => {
      emit({ type: 'status', phase: 'step_end', turn: 1, step: i + 1, usage: { totalTokens } });
    });
  } else {
    emit({ type: 'status', phase: 'step_end', turn: 1, step: 1 });
  }

  if (behavior.delayMs) await sleep(behavior.delayMs);

  if (behavior.exitCode && behavior.exitCode !== 0) {
    logObj({ event: 'end', stageId, attemptNo, sessionId, exitCode: behavior.exitCode, endedAt: Date.now() });
    process.exit(behavior.exitCode);
  }

  const written = [];
  for (const [rel, content] of Object.entries(behavior.files || {})) {
    // .png 始终写一张真实可解码的 PNG（测试场景文件里只放占位文字，不把文本伪装成图片）
    writeFileSafe(rel, /\.png$/i.test(rel) ? makeTestPng() : content);
    written.push(rel);
  }
  for (const a of behavior.archives || []) {
    makeZip(a.type, a.path);
    written.push(a.path);
  }
  if (behavior.sha256s) {
    const lines = [];
    for (const rel of behavior.sha256s) {
      const abs = path.resolve(cwd, rel);
      const hash = crypto.createHash('sha256').update(fs.readFileSync(abs)).digest('hex');
      lines.push(`${hash}  ${rel}`);
    }
    writeFileSafe('release/SHA256SUMS.txt', lines.join('\n') + '\n');
    written.push('release/SHA256SUMS.txt');
  }

  if (!behavior.omitReport) {
    fs.mkdirSync(path.dirname(reportPath), { recursive: true });
    fs.writeFileSync(reportPath, behavior.report || defaultReport(written));
  }
  if (!behavior.omitHandoff) {
    const handoff = {
      stage: stageId,
      status: 'done',
      summary: behavior.summary || `假 DSH 场景完成阶段 ${stageId} 的第 ${attemptNo} 次执行，写入 ${written.length} 个文件供编排器门禁与交付校验。`,
      files_changed: written,
      decisions: behavior.decisions || ['这是假 DSH 自测场景，不是真实游戏实现'],
      interfaces: behavior.interfaces || [],
      checks: behavior.checks || [{ command: 'fake-dsh scenario', exit_code: 0 }],
      known_issues: behavior.known_issues || [],
      next_stage_notes: behavior.next_stage_notes || `继续阶段 ${stageId} 之后的流程；详见报告与产物。`,
      ...(behavior.handoff || {}),
    };
    fs.mkdirSync(path.dirname(handoffPath), { recursive: true });
    fs.writeFileSync(handoffPath, JSON.stringify(handoff, null, 2) + '\n');
  }

  const text = behavior.finalText || `状态：done。阶段 ${stageId} 自测场景完成。`;
  emit({ type: 'text', text });
  emit({ type: 'status', phase: 'turn_end', turn: 1, reason: { kind: 'completed' } });
  emit({ type: 'final', sessionId, reason: { kind: 'completed' }, text });
  logObj({ event: 'end', stageId, attemptNo, sessionId, exitCode: 0, endedAt: Date.now() });
  process.exit(0);
}

main().catch((e) => {
  fail(e?.stack || e?.message || String(e));
});
