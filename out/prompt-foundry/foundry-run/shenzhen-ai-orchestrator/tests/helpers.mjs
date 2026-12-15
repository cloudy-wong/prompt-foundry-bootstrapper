// 交付物B 自测辅助：假 DSH 场景、CLI 调用、临时运行目录
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const KIT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const ORCH = path.join(KIT_ROOT, 'orchestrator.mjs');
export const FAKE_DSH = path.join(KIT_ROOT, 'tests', 'fake-dsh.mjs');
export const VERSION = '1.0.0';
export const ARTIFACTS = {
  win: `release/ShenzhenAI-${VERSION}-win-x64.zip`,
  linux: `release/ShenzhenAI-${VERSION}-linux-x64.tar.gz`,
  apk: `release/ShenzhenAI-${VERSION}-android.apk`,
  web: 'release/web/index.html',
  sums: 'release/SHA256SUMS.txt',
};

export function tmpDir(prefix = 'b-test-') {
  return fs.mkdtempSync(path.join(os.tmpdir(), prefix));
}

export function writeJson(file, value) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, JSON.stringify(value, null, 2) + '\n');
}

export function readJson(file, fallback) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return fallback; }
}

export function writeScenario(dir, scenario) {
  const file = path.join(dir, 'scenario.json');
  writeJson(file, scenario);
  return file;
}

export function stateOf(runDir) {
  return readJson(path.join(runDir, 'state.json'), null);
}

export function setFakeDsh(runDir, scenarioPath, logPath) {
  const file = path.join(runDir, 'config.json');
  const cfg = readJson(file, {});
  cfg.dsh = cfg.dsh || {};
  cfg.dsh.command = [process.execPath, FAKE_DSH];
  // 缩短测试时长，同时保留测试门的超时保护
  cfg.limits = cfg.limits || {};
  writeJson(file, cfg);
  return { scenarioPath, logPath };
}

export function envFor(scenarioPath, logPath) {
  return {
    ...process.env,
    FAKE_DSH_SCENARIO: scenarioPath || '',
    FAKE_DSH_LOG: logPath || '',
  };
}

export function runCli(args, { env = {}, cwd = KIT_ROOT, timeoutMs = 240000 } = {}) {
  const r = spawnSync(process.execPath, [ORCH, ...args], {
    cwd, env: { ...process.env, ...env }, encoding: 'utf8', timeout: timeoutMs, maxBuffer: 64 * 1024 * 1024,
  });
  return { code: r.status, stdout: r.stdout || '', stderr: r.stderr || '', error: r.error };
}

export function runFakeSession({ promptFile, workspace, scenarioPath, logPath }) {
  const prompt = fs.readFileSync(promptFile, 'utf8');
  const r = spawnSync(process.execPath, [FAKE_DSH, '--json', '-'], {
    cwd: workspace, input: prompt, env: envFor(scenarioPath, logPath), encoding: 'utf8', timeout: 60000,
  });
  return { code: r.status, stdout: r.stdout || '', stderr: r.stderr || '' };
}

export function readLog(logFile) {
  if (!logFile || !fs.existsSync(logFile)) return [];
  return fs.readFileSync(logFile, 'utf8').split(/\r?\n/).filter(Boolean).map((l) => {
    try { return JSON.parse(l); } catch { return null; }
  }).filter(Boolean);
}

const fakeCheckSource = `// 假 DSH 测试项目的最小脚本；仅用于验证编排器门禁，不是游戏实现。
import fs from 'node:fs';
const cmd = process.argv[2] || 'test';
if (cmd === 'build') {
  fs.mkdirSync('dist', { recursive: true });
  fs.writeFileSync('dist/index.html', '<!doctype html><html lang="zh"><head><meta charset="utf-8"><link rel="stylesheet" href="./style.css"></head><body><div id="app">Fake build</div><script type="module" src="./main.js"></script></body></html>');
  fs.writeFileSync('dist/style.css', 'body{background:#1c1c28;color:#fff}');
  fs.writeFileSync('dist/main.js', 'console.log("fake build");');
}
console.log('fake-check ' + cmd + ': OK');
`;

const packageJson = {
  name: 'shenzhen-ai-capital-fake-selftest',
  version: VERSION,
  private: true,
  type: 'module',
  scripts: {
    test: 'node scripts/fake-check.mjs test',
    build: 'node scripts/fake-check.mjs build',
    dev: 'node scripts/fake-check.mjs dev',
    simulate: 'node scripts/fake-check.mjs simulate',
    'verify:content': 'node scripts/fake-check.mjs content',
    e2e: 'node scripts/fake-check.mjs e2e',
    'verify:release': 'node scripts/fake-check.mjs release',
  },
};

function docs() {
  return {
    'docs/GDD.md': '# GDD（假 DSH 自测）\n\n核心循环、资源、建筑、科技、事件、NPC、任务与终局的最小验收占位内容。此文件仅用于验证交付物B的门禁流程，不代表真实游戏设计。\n\n- 6 区县 / 17 建筑 / 12 科技 / 12 事件 / 5 NPC / 10 任务。\n- 终局：城市大脑。\n',
    'docs/ART_BIBLE.md': '# 美术圣经（假 DSH 自测）\n\n星露谷气质的温暖像素风与深圳科技元素，包含标题、等距城市、昼夜灯光、建筑辨识与 UI 规范。本文件只用于流程自测。\n',
    'docs/TECH_ARCHITECTURE.md': '# 技术架构（假 DSH 自测）\n\nTypeScript + Vite + Canvas 2D + DOM UI；Electron 桌面壳与 Capacitor Android 打包；npm 脚本 test/build/simulate/verify:content/e2e/verify:release。\n',
    'docs/ACCEPTANCE.md': '# 验收矩阵（假 DSH 自测）\n\nT1 构建与启动；T2 核心闭环；T3 内容广度；T4 深度与平衡；T5 美术；T6 交互；T7 音频；T8 存档；T9 三端产物；T10 交付文档与诚实性。\n',
    'docs/DEV_SETUP.md': '# 开发环境（假 DSH 自测）\n\nNode 20+、npm；`npm test`、`npm run build`。本文件仅用于编排器自测，不代表真实项目。\n',
    'docs/SIM_RULES.md': '# 模拟规则（假 DSH 自测）\n\n资源结算、道路连通、电力/算力/人才约束、科技前置、事件选择、NPC 关系、任务与存档。机器人正常 API 通关 ≤40 天。\n',
    'docs/ART_HANDOFF.md': '# 美术交接（假 DSH 自测）\n\n渲染接口、标题/世界场景、昼夜天气、建筑造型与截图证据路径。假运行器生成的图片仅为占位证据。\n',
    'docs/PLAY_HANDOFF.md': '# 玩法交接（假 DSH 自测）\n\n标题、HUD、建造、科技、任务、居民、事件、钓鱼、存档与触屏输入；本文件仅用于流程自测。\n',
    'docs/CONTENT_MATRIX.md': '# 内容矩阵（假 DSH 自测）\n\n逐项映射内容与验证方式；本文件由假运行器写入，仅用于测试交付物B的门禁与最终校验。\n',
    'docs/QA_RESPONSE.md': '# QA 响应（假 DSH 自测）\n\n模拟 QA 发现与修复对应表；不存在真实缺陷修复，仅用于验证返工/交付流程。\n',
    'docs/PLATFORM_BUILD.md': '# 平台构建（假 DSH 自测）\n\n模拟 Windows zip、Linux tar.gz 与 Android APK 产物；假归档仅用于验证 verify-delivery 脚本。\n',
  };
}

function baseFiles() {
  return {
    ...docs(),
    'package.json': JSON.stringify(packageJson, null, 2) + '\n',
    'index.html': '<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>深圳AI之都（自测）</title></head><body><div id="app">自测入口</div><script type="module" src="/src/main.ts"></script></body></html>\n',
    'src/main.ts': 'export const boot = true;\n',
    'src/ui/style.css': 'body{margin:0;background:#1c1c28;color:#fff}\n',
    'tests/smoke.test.mjs': '// fake test\n',
    'scripts/fake-check.mjs': fakeCheckSource,
    'src/sim/engine.ts': 'export const simulate = () => true;\n',
    'scripts/simulate.mjs': 'export const fake = true;\n',
    'src/render/world.ts': 'export const renderWorld = () => true;\n',
    'docs/DEV_SETUP.md': docs()['docs/DEV_SETUP.md'],
  };
}

/**
 * 生成覆盖全流程的假 DSH 场景。每个阶段写入刚好满足本阶段门与最终校验的文件。
 * 这些是编排器自测数据，不是游戏代码/美术。
 */
export function buildFullScenario({ finalLoopFail = false, qaDelayMs = 450, token = 900 } = {}) {
  const base = baseFiles();
  const releaseWebFiles = {
    'release/web/index.html': '<!doctype html><html lang="zh"><head><meta charset="utf-8"><link rel="stylesheet" href="./style.css"></head><body><div id="app">发布 Web 自测</div><script type="module" src="./main.js"></script></body></html>',
    'release/web/style.css': 'body{background:#1c1c28;color:#fff}',
    'release/web/main.js': 'console.log("fake release web");',
  };
  const passVerification = '# 最终独立验收（假 DSH 自测）\n\n方法：假运行器写入 PASS 标记以验证阶段门与返工循环；不代表真实游戏通过验收。\n\nVERDICT: PASS\nCRITICAL_BLOCKERS: 0\n\nT1–T10 模拟通过；所有命令由编排器独立执行。\n';
  const failVerification = '# 最终独立验收（假 DSH 自测）\n\n方法：假运行器模拟发现 1 个阻断缺陷，以触发最终返工循环。\n\nVERDICT: FAIL\nCRITICAL_BLOCKERS: 1\n\n阻断项：模拟的视觉/交互缺陷（仅用于编排器自测）。\n';
  const delivery = `# 交付说明（假 DSH 自测）\n\n本文件用于验证交付物B的最终交付校验，不代表真实游戏产物。\n\n- Windows：${ARTIFACTS.win}\n- Linux：${ARTIFACTS.linux}\n- Android：${ARTIFACTS.apk}\n- Web：${ARTIFACTS.web}\n\n所有平台均已在模拟环境验证包结构；真实设备的运行验证由真实执行阶段负责。\n${'补充说明：'.repeat(10)}\n`;
  const readme95 = `# 模拟城市：深圳AI之都（假 DSH 自测）\n\n这是编排器自测项目，不是真实游戏交付。用于验证 README 生成与最终交付校验。\n\n## 操作\n\n模拟操作说明。\n${'说明文字。'.repeat(15)}\n`;
  const qaVisualFiles = {};
  for (let i = 1; i <= 8; i++) qaVisualFiles[`.artifacts/qa-visual/shot-${i}.png`] = `fake png ${i}\n`;
  qaVisualFiles['.artifacts/qa-visual/notes.md'] = '# 视觉 QA 假证据\n\n用于验证截图数量门槛。\n';

  const s = {
    '00-charter': { attempts: [{ files: {
      'docs/GDD.md': docs()['docs/GDD.md'], 'docs/ART_BIBLE.md': docs()['docs/ART_BIBLE.md'],
      'docs/TECH_ARCHITECTURE.md': docs()['docs/TECH_ARCHITECTURE.md'], 'docs/ACCEPTANCE.md': docs()['docs/ACCEPTANCE.md'],
    }, tokens: token }] },
    '10-foundation': { attempts: [{ files: {
      'package.json': JSON.stringify(packageJson, null, 2) + '\n', 'index.html': base['index.html'],
      'docs/DEV_SETUP.md': docs()['docs/DEV_SETUP.md'], 'src/main.ts': base['src/main.ts'],
      'tests/smoke.test.mjs': base['tests/smoke.test.mjs'], 'scripts/fake-check.mjs': fakeCheckSource,
    }, tokens: token }] },
    '20-simulation': { attempts: [{ files: {
      'docs/SIM_RULES.md': docs()['docs/SIM_RULES.md'], 'src/sim/engine.ts': base['src/sim/engine.ts'], 'scripts/simulate.mjs': base['scripts/simulate.mjs'],
    }, tokens: token }] },
    '30-art': { attempts: [{ files: {
      'docs/ART_HANDOFF.md': docs()['docs/ART_HANDOFF.md'], 'src/render/world.ts': base['src/render/world.ts'],
      '.artifacts/art/title.png': 'fake title png\n', '.artifacts/art/world-day.png': 'fake day png\n', '.artifacts/art/world-night.png': 'fake night png\n',
    }, tokens: token }] },
    '40-gameplay-ui': { attempts: [{ files: {
      'docs/PLAY_HANDOFF.md': docs()['docs/PLAY_HANDOFF.md'], 'src/ui/style.css': base['src/ui/style.css'],
    }, tokens: token }] },
    '50-integration-content': { attempts: [{ files: {
      'docs/CONTENT_MATRIX.md': docs()['docs/CONTENT_MATRIX.md'], '.artifacts/e2e/desktop.png': 'fake e2e desktop\n',
      '.artifacts/e2e/mobile.png': 'fake e2e mobile\n',
      'README.md': '# 模拟城市：深圳AI之都（自测 README）\n\n本文件仅用于验证构建与运行说明、交付校验门禁；它是假 DSH 测试数据，不代表真实游戏。\n\n## 运行\n\nnpm test / npm run build / npm run simulate / npm run e2e。\n\n## 说明\n\n真实游戏说明由后续阶段 95 重写；此处只保证满足文档存在性与最低字节数检查。\n',
    }, tokens: token }] },
    '60a-functional-qa': { attempts: [{ files: {
      '.artifacts/qa-functional/summary.md': '# 功能 QA 假摘要\n\n用于验证 QA 证据与报告门；不代表真实 QA 结果。\n',
      '.artifacts/qa-functional/core-loop.png': 'fake png\n',
      '.artifacts/qa-functional/save-restore.png': 'fake png\n',
    }, tokens: token, delayMs: qaDelayMs }] },
    '60b-visual-ux-qa': { attempts: [{ files: qaVisualFiles, tokens: token, delayMs: qaDelayMs }] },
    '70-remediation': { attempts: [{ files: {
      'docs/QA_RESPONSE.md': docs()['docs/QA_RESPONSE.md'],
    }, tokens: token }] },
    '80-platform-package': { attempts: [{ files: {
      'docs/PLATFORM_BUILD.md': docs()['docs/PLATFORM_BUILD.md'], ...releaseWebFiles,
    }, archives: [
      { type: 'win', path: ARTIFACTS.win }, { type: 'linux', path: ARTIFACTS.linux }, { type: 'apk', path: ARTIFACTS.apk },
    ], tokens: token }] },
    '90-final-verify': { attempts: [{ files: {
      'docs/VERIFICATION.md': passVerification, '.artifacts/verify/title.png': 'fake verify png\n',
    }, tokens: token }] },
    '95-delivery': { attempts: [{
      files: { 'README.md': readme95, 'DELIVERY.md': delivery },
      sha256s: [ARTIFACTS.win, ARTIFACTS.linux, ARTIFACTS.apk],
      tokens: token,
    }] },
  };
  if (finalLoopFail) {
    s['90-final-verify'] = { attempts: [
      { files: { 'docs/VERIFICATION.md': failVerification, '.artifacts/verify/title.png': 'fake verify png\n' }, tokens: token },
      { files: { 'docs/VERIFICATION.md': passVerification, '.artifacts/verify/title.png': 'fake verify png\n' }, tokens: token },
    ] };
  }
  return { stages: s };
}

export function gateCheck(runDir, stageId) {
  const gate = readJson(path.join(runDir, 'gates', `${stageId}.json`), null);
  return gate;
}
