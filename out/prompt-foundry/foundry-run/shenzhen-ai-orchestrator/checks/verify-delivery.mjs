#!/usr/bin/env node
// 交付物B · 游戏最终交付校验（在游戏工作区运行，由阶段 95 门禁调用）
// 用法：node checks/verify-delivery.mjs --workspace <game-dir> --run <run-dir> [--phase core|full]
//   core：阶段 90 使用——校验产品/发布包/QA/验收结论；跳过 95 才产出的 DELIVERY.md 与 SHA256SUMS。
//   full：阶段 95 使用——另校验 DELIVERY.md 与 SHA256SUMS。
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawnSync } from 'node:child_process';

function parseArgs(argv) {
  const out = { workspace: process.cwd(), run: null, phase: 'full' };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--workspace') out.workspace = argv[++i];
    else if (argv[i] === '--run') out.run = argv[++i];
    else if (argv[i] === '--phase') out.phase = argv[++i];
    else if (argv[i] === '--help' || argv[i] === '-h') { out.help = true; }
    else if (!argv[i].startsWith('--') && !out.pos) out.pos = argv[i];
  }
  if (out.pos) out.workspace = path.resolve(out.pos);
  out.workspace = path.resolve(out.workspace);
  if (out.run) out.run = path.resolve(out.run);
  return out;
}

const args = parseArgs(process.argv.slice(2));
if (args.help) {
  console.log(`用法：node checks/verify-delivery.mjs --workspace <游戏工作区> --run <运行目录> [--phase core|full]

校验交付文档、三端产物、Web 构建、独立验收结论、QA 报告与 SHA256SUMS。
--phase core 供阶段 90 使用：跳过 95 才生成的 DELIVERY.md 与 SHA256SUMS；
--phase full（默认）供阶段 95 使用：完整校验。
退出码：0 全部通过；1 有未通过项；2 用法错误。`);
  process.exit(0);
}
if (!['core', 'full'].includes(args.phase)) {
  console.error('--phase 只能是 core 或 full');
  process.exit(2);
}
if (!args.workspace || !fs.existsSync(args.workspace)) {
  console.error('找不到工作区：' + args.workspace);
  process.exit(2);
}
if (!args.run) {
  console.error('缺少 --run <运行目录>：verify-delivery 需要读取独立 QA 报告。');
  process.exit(2);
}

const ws = args.workspace;
const runDir = args.run;
const results = [];
function check(name, pass, detail = '') {
  results.push({ name, pass: Boolean(pass), detail });
}
async function existsNonEmpty(file, minBytes = 1) {
  try {
    const st = await fsp.stat(file);
    return st.isFile() && st.size >= minBytes;
  } catch { return false; }
}
async function readText(file) {
  try { return await fsp.readFile(file, 'utf8'); } catch { return ''; }
}
function sha256File(file) {
  return new Promise((resolve, reject) => {
    const hash = crypto.createHash('sha256');
    const s = fs.createReadStream(file);
    s.on('data', (c) => hash.update(c));
    s.on('end', () => resolve(hash.digest('hex')));
    s.on('error', reject);
  });
}
function walkFiles(dir, base = dir, acc = []) {
  let entries;
  try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch { return acc; }
  for (const e of entries) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) {
      if (e.name === 'node_modules' || e.name === '.git') continue;
      walkFiles(p, base, acc);
    } else if (e.isFile()) acc.push(path.relative(base, p).split(path.sep).join('/'));
  }
  return acc;
}
function toolExists(name) {
  const r = spawnSync(process.platform === 'win32' ? 'where' : 'which', [name], { encoding: 'utf8' });
  return r.status === 0;
}
function runTool(cmd, argv) {
  const r = spawnSync(cmd, argv, { encoding: 'utf8', maxBuffer: 32 * 1024 * 1024 });
  return { status: r.status, stdout: r.stdout || '', stderr: r.stderr || '', error: r.error };
}

/** 读取 PNG 头并验证尺寸；比仅按扩展名数文件更难被空文件/文本冒充分镜。 */
async function pngInfo(file) {
  try {
    const st = await fsp.stat(file);
    if (!st.isFile() || st.size < 4096) return { ok: false, reason: `大小 ${st.size}` };
    const fh = await fsp.open(file, 'r');
    const head = Buffer.alloc(24);
    await fh.read(head, 0, 24, 0);
    await fh.close();
    const sig = head.subarray(0, 8).toString('hex');
    if (sig !== '89504e470d0a1a0a') return { ok: false, reason: '不是 PNG 签名' };
    const width = head.readUInt32BE(16);
    const height = head.readUInt32BE(20);
    if (width < 300 || height < 300) return { ok: false, reason: `尺寸过小 ${width}×${height}` };
    return { ok: true, width, height, size: st.size };
  } catch (e) {
    return { ok: false, reason: e.message };
  }
}

// 1) 文档
const docs = [
  'docs/GDD.md', 'docs/ART_BIBLE.md', 'docs/TECH_ARCHITECTURE.md', 'docs/ACCEPTANCE.md',
  'docs/CONTENT_MATRIX.md', 'docs/QA_RESPONSE.md', 'docs/PLATFORM_BUILD.md', 'docs/VERIFICATION.md',
  'README.md',
];
if (args.phase === 'full') docs.push('DELIVERY.md');
for (const rel of docs) {
  check(`文档存在且非空：${rel}`, await existsNonEmpty(path.join(ws, rel), 120), rel);
}

// 2) Web 构建与构建引用
const distIndex = path.join(ws, 'dist', 'index.html');
const webIndex = path.join(ws, 'release', 'web', 'index.html');
check('构建产物 dist/index.html 存在', await existsNonEmpty(distIndex, 100));
check('发布 Web 入口 release/web/index.html 存在', await existsNonEmpty(webIndex, 100));
for (const [label, file] of [['dist/index.html', distIndex], ['release/web/index.html', webIndex]]) {
  const html = await readText(file);
  const refs = [...html.matchAll(/(?:src|href)=["'](\.\/[^"']+)["']/g)].map((m) => m[1]);
  const missing = [];
  for (const ref of refs) {
    if (ref.startsWith('data:') || ref.startsWith('#')) continue;
    const target = path.normalize(path.join(path.dirname(file), ref.split('?')[0].split('#')[0]));
    if (!fs.existsSync(target)) missing.push(ref);
  }
  check(`${label} 的相对资源引用存在`, refs.length > 0 && missing.length === 0, refs.length ? `引用 ${refs.length} 个；缺失 ${missing.length}` : '未发现相对资源引用');
}

// 3) 三端产物（文件名模式）
const releaseDir = path.join(ws, 'release');
const releaseFiles = fs.existsSync(releaseDir) ? walkFiles(releaseDir).map((f) => 'release/' + f) : [];
function matchFiles(re) { return releaseFiles.filter((f) => re.test(f)); }
// 版本与文件名按验收契约固定为 1.0.0；不接受任意版本号来“凑数”。
const winFiles = matchFiles(/^release\/ShenzhenAI-1\.0\.0-win-x64\.zip$/);
const linuxFiles = matchFiles(/^release\/ShenzhenAI-1\.0\.0-linux-x64\.tar\.gz$/);
const apkFiles = matchFiles(/^release\/ShenzhenAI-1\.0\.0-android\.apk$/);
for (const [label, files] of [['Windows zip', winFiles], ['Linux tar.gz', linuxFiles], ['Android APK', apkFiles]]) {
  check(`平台产物存在：${label}`, files.length > 0, files.join(', '));
  for (const f of files) {
    const abs = path.join(ws, f);
    const st = fs.statSync(abs);
    check(`${f} 大小合理（>1MB，非空壳）`, st.size > 1024 * 1024, `${st.size} 字节`);
    const head = Buffer.alloc(4);
    const fd = fs.openSync(abs, 'r');
    fs.readSync(fd, head, 0, 4, 0);
    fs.closeSync(fd);
    if (f.endsWith('.tar.gz')) check(`${f} 是 gzip 文件`, head[0] === 0x1f && head[1] === 0x8b, head.toString('hex'));
    else check(`${f} 是 zip/apk 容器`, head[0] === 0x50 && head[1] === 0x4b, head.toString('hex'));
  }
}

// 4) 归档内容
const hasUnzip = toolExists('unzip');
const hasTar = toolExists('tar');
for (const f of winFiles) {
  if (hasUnzip) {
    const r = runTool('unzip', ['-Z1', path.join(ws, f)]);
    const names = r.stdout.split(/\r?\n/).filter(Boolean);
    check(`${f} 含 Windows 可执行文件`, r.status === 0 && names.some((n) => /\.exe$/i.test(n)), names.filter((n) => /\.exe$/i.test(n)).slice(0, 3).join(', '));
    check(`${f} 含 Electron resources/app.asar`, r.status === 0 && names.some((n) => /(^|\/)resources\/app\.asar$/i.test(n)), '');
    const leaks = names.filter((n) => /(^|\/)(\.cache|\.orchestrator)(\/|$)|(^|\/)\.env$/i.test(n));
    check(`${f} 不包含 .cache/.orchestrator/.env`, leaks.length === 0, leaks.slice(0, 5).join(', '));
  } else {
    check(`${f} 归档内容检查（需要 unzip）`, false, '环境中缺少 unzip，无法校验归档内容（fail-closed）；请安装 unzip 后重跑');
  }
}
for (const f of linuxFiles) {
  if (hasTar) {
    const r = runTool('tar', ['-tzf', path.join(ws, f)]);
    const names = r.stdout.split(/\r?\n/).filter(Boolean);
    check(`${f} 含 Linux 可执行/应用文件`, r.status === 0 && names.some((n) => /(^|\/)(ShenzhenAI|shenzhenai|shenzhen-ai)(\.bin)?$/i.test(n) || /\.AppImage$/i.test(n)), names.slice(0, 4).join(', '));
    check(`${f} 含 Electron resources/app.asar`, r.status === 0 && names.some((n) => /(^|\/)resources\/app\.asar$/i.test(n)), '');
    const leaks = names.filter((n) => /(^|\/)(\.cache|\.orchestrator)(\/|$)|(^|\/)\.env$/i.test(n));
    check(`${f} 不包含 .cache/.orchestrator/.env`, leaks.length === 0, leaks.slice(0, 5).join(', '));
  } else {
    check(`${f} 归档内容检查（需要 tar）`, false, '环境中缺少 tar，无法校验归档内容（fail-closed）；请安装 tar 后重跑');
  }
}
for (const f of apkFiles) {
  if (hasUnzip) {
    const r = runTool('unzip', ['-Z1', path.join(ws, f)]);
    const names = r.stdout.split(/\r?\n/).filter(Boolean);
    check(`${f} 含 AndroidManifest.xml`, r.status === 0 && names.includes('AndroidManifest.xml'), '');
    check(`${f} 含离线 Web 资源`, r.status === 0 && names.some((n) => /assets\/public\/index\.html$/i.test(n) || /assets\/public\/.*index\.html$/i.test(n)), names.filter((n) => /index\.html$/i.test(n)).slice(0, 3).join(', '));
    check(`${f} 含 classes.dex`, r.status === 0 && names.some((n) => /classes\d*\.dex$/i.test(n)), '');
    const leaks = names.filter((n) => /(^|\/)(\.cache|\.orchestrator)(\/|$)|(^|\/)\.env$/i.test(n));
    check(`${f} 不包含 .cache/.orchestrator/.env`, leaks.length === 0, leaks.slice(0, 5).join(', '));
  } else {
    check(`${f} 归档内容检查（需要 unzip）`, false, '环境中缺少 unzip，无法校验归档内容（fail-closed）；请安装 unzip 后重跑');
  }
}

// 5) 独立验收结论（必须独立成行）
const verification = await readText(path.join(ws, 'docs/VERIFICATION.md'));
const verdictPass = /^VERDICT:\s*PASS\s*$/m.test(verification);
const blockersZero = /^CRITICAL_BLOCKERS:\s*0\s*$/m.test(verification);
check('独立验收结论 VERDICT: PASS', verdictPass);
check('独立验收阻断缺陷 CRITICAL_BLOCKERS: 0', blockersZero);

// 6) QA 报告与视觉证据
if (runDir) {
  for (const id of ['60a-functional-qa', '60b-visual-ux-qa']) {
    const report = path.join(runDir, 'reports', `${id}.md`);
    const handoff = path.join(runDir, 'handoffs', `${id}.json`);
    check(`独立 QA 报告存在：${id}`, await existsNonEmpty(report, 200));
    check(`独立 QA handoff 存在：${id}`, await existsNonEmpty(handoff, 20));
  }
} else {
  check('已提供运行目录以核对 QA 报告', false, '缺少 --run');
}
const verifyShots = walkFiles(path.join(ws, '.artifacts', 'verify')).filter((f) => /\.png$/i.test(f));
const validVerifyShots = [];
for (const f of verifyShots) {
  const info = await pngInfo(path.join(ws, '.artifacts', 'verify', f));
  if (info.ok) validVerifyShots.push(`${f}(${info.width}×${info.height})`);
}
check('最终验收有效 PNG 截图存在（≥300×300、文件非空壳）', validVerifyShots.length > 0, validVerifyShots.join(', ') || '没有通过 PNG 头/尺寸/大小校验的截图');
const qaShots = walkFiles(path.join(ws, '.artifacts', 'qa-visual')).filter((f) => /\.png$/i.test(f));
const validQaShots = [];
for (const f of qaShots) {
  const info = await pngInfo(path.join(ws, '.artifacts', 'qa-visual', f));
  if (info.ok) validQaShots.push(`${f}(${info.width}×${info.height})`);
}
check('视觉 QA 有效 PNG 截图 ≥8 张（≥300×300、非空壳）', validQaShots.length >= 8, `有效 ${validQaShots.length} 张，共 .png ${qaShots.length} 张：${validQaShots.slice(0, 6).join(', ')}`);

// 7) 8) 仅 full 阶段检查：SHA256SUMS 与 DELIVERY.md 的产物覆盖
if (args.phase === 'full') {
  const sumsPath = path.join(ws, 'release', 'SHA256SUMS.txt');
  const sumsText = await readText(sumsPath);
  const sumEntries = sumsText.split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith('#'));
  let sumsOk = sumEntries.length > 0;
  const sumsDetail = [];
  for (const pkgPattern of [winFiles, linuxFiles, apkFiles]) {
    for (const rel of pkgPattern) {
      const line = sumEntries.find((l) => l.endsWith('  ' + rel) || l.endsWith('  ' + rel.replace(/^release\//, '')) || l.endsWith('*' + rel));
      if (!line) { sumsDetail.push(`${rel} 缺少校验和`); sumsOk = false; continue; }
      const [hash, ...rest] = line.split(/\s+/);
      const hashPathRel = rest.join(' ').replace(/^\*/, '');
      const abs = hashPathRel.startsWith('release/') ? path.join(ws, hashPathRel) : path.join(releaseDir, hashPathRel);
      try {
        const actual = await sha256File(abs);
        if (actual !== hash) { sumsOk = false; sumsDetail.push(`${rel} 哈希不匹配`); }
      } catch { sumsOk = false; sumsDetail.push(`${rel} 对应文件不存在`); }
    }
  }
  check('release/SHA256SUMS.txt 覆盖三端产物且哈希匹配', sumsOk, sumsDetail.join('；'));

  const delivery = await readText(path.join(ws, 'DELIVERY.md'));
  for (const [label, files] of [['Windows', winFiles], ['Linux', linuxFiles], ['Android', apkFiles]]) {
    check(`DELIVERY.md 提及 ${label} 产物`, files.length === 0 ? false : files.every((f) => delivery.includes(f) || delivery.includes(path.basename(f))), files.join(', '));
  }
}

// 输出
let failed = 0;
console.log('== 交付物B · verify-delivery ==');
console.log(`阶段：${args.phase}`);
console.log(`工作区：${ws}`);
console.log(`运行目录：${runDir || '(未提供)'}`);
for (const r of results) {
  if (!r.pass) failed++;
  console.log(`${r.pass ? 'PASS' : 'FAIL'}  ${r.name}${r.detail ? `  — ${r.detail}` : ''}`);
}
console.log(`\n${results.length - failed}/${results.length} 项通过；${failed} 项失败。`);
if (failed > 0) {
  console.log('提示：缺失的产物/文档不能被伪造。补齐真实内容后重跑本脚本；环境无法验证的平台请在 docs/PLATFORM_BUILD.md 与 docs/VERIFICATION.md 中如实标注。');
  process.exit(1);
}
process.exit(0);
