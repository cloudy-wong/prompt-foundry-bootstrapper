# 种子 · 技术与验收（游戏交付的判定标准）

> 阶段 00 将本文件升级为 `docs/ACCEPTANCE.md` 与 `docs/TECH_ARCHITECTURE.md`；验收 ID T1–T10 必须保留，可加严、不可删减。阶段 90 的最终验收按此判定，阶段 95 的交付说明必须逐项引用实际结果。

## A. 技术路线与产物

- **Web 技术栈**：npm + TypeScript + Vite；游戏世界用 Canvas 2D，HUD/面板用原生 DOM/CSS（也可局部用 Canvas，但不应引入需要服务端的框架）。运行时不发外部网络请求。
- **建议模块**：`src/data/`（类型与内容）、`src/sim/`（纯模拟）、`src/render/`（像素绘制）、`src/ui/`（界面）、`src/save/`（本地存档）、`src/main.ts`（装配）。规则必须能在浏览器外单测。
- **测试**：Vitest（或等效）单元、`npm run simulate` 自动通关、`npm run verify:content` 内容一致性、Playwright（或等效）`npm run e2e` 真实浏览器交互 + 截图。Playwright 可用系统 Chromium 或安装的浏览器；若使用 `playwright-core` 需写清查找方式。
- **桌面**：Electron（或等效）安全壳；输出 Windows x64 zip 与 Linux x64 tar.gz，构建脚本与验证脚本需可复跑。Vite `base` 与资源路径必须兼容 `file://`（桌面打包加载 `dist/index.html`）；Web 静态服务也应可用。
- **Android**：Capacitor（推荐）或等效 WebView 打包；离线内置 Web 资源；可安装 APK。debug 签名需在文档标注。需要 JDK/Android SDK/Gradle；环境缺条件时写 blocked 并说明，不得伪造。
- **环境基线**：Node ≥20、npm；Linux 打包环境应有 `zip`/`tar`/`unzip`；Android 需要 JDK 17/21 与 Android SDK（compileSdk 依 Capacitor/Gradle 版本）；可选 Xvfb 用于 Linux 桌面冒烟。构建依赖锁定到 package-lock。
- **产物命名（固定）**：
  - Web：`dist/index.html`，并复制到 `release/web/index.html`（含资源）。
  - Windows：`release/ShenzhenAI-1.0.0-win-x64.zip`（内含可执行 `.exe`）。
  - Linux：`release/ShenzhenAI-1.0.0-linux-x64.tar.gz`（内含可执行文件）。
  - Android：`release/ShenzhenAI-1.0.0-android.apk`。
  - 校验和：`release/SHA256SUMS.txt`（阶段 95 生成/核对）。
- **运行时离线**：无外链字体/图片/音频/CDN；全部资源随包提供。存档仅本地；无账号/服务端。
- **安全/隐私**：不收集个人数据；不执行未知外部脚本；桌面壳禁用 nodeIntegration、启用 contextIsolation；不把密钥/签名口令写进仓库。

## B. 游戏验收测试（T1–T10）

> 每项都必须可判定：命令退出码、实际运行证据、截图/日志/文件路径。阶段 00 在 `docs/ACCEPTANCE.md` 中给每项指定责任阶段与证据形式；阶段 90 最终逐项判定。

- **T1 工程可构建可测试、可进入游戏**：干净安装后在项目根 `npm test` 与 `npm run build` 退出码 0；`dist/index.html` 存在；浏览器加载首页无未捕获错误/关键资源 404，标题可见并能进入新游戏。证据：命令日志、构建产物、Playwright/e2e 加载记录。
- **T2 核心交互闭环可玩**：真实浏览器路径（不是绕过 UI 调函数）完成：新游戏 → 铺路/建造至少 1 栋建筑并看到资源与画面变化 → 推进到日终 → 查看结算或处理事件选择 → 至少解锁 1 项科技 → 存档/刷新/继续恢复关键状态。证据：e2e 测试（`npm run e2e` 退出码 0）与日志/截图。可加键盘与触屏两种输入路径验证。
- **T3 内容广度**：最低内容量：≥6 区县、17 类建筑（含道路与总部/城市大脑）、12 项科技（≥4 项前置）、≥12 个带选择事件、≥5 位 NPC（偏好礼物/好感/增益）、10 个主线任务、4 种天气、完整昼夜、休闲小游戏、城市等级 Lv0–4。`npm run verify:content` 退出码 0 并输出检查项；独立 QA 核对每项不是只有数据/UI 而不可玩。证据：内容矩阵、verify:content 日志、QA 报告。
- **T4 深度、平衡与可完成性**：`npm run simulate` 用真实规则与正常 API 的机器人从新游戏到“建成城市大脑”通关，天数 ≤40 个游戏日（阶段 00 可设更严格目标并记录），输出关键节点；单元测试覆盖资源/电力/算力/人才/幸福/科技/事件/NPC/任务/存档/边界/防软锁。独立 QA 验证：存在多种可行策略、前期 10 分钟有进展、没有无脑印钞或必败死局、通关后可继续。证据：simulate 日志、单测报告、QA 功能报告。
- **T5 美术与场景质量达到要求**：标题画面、等距城市白天/夜晚/雨或雾、17 类建筑可区分、区县风貌、NPC 头像、UI 风格统一且无明显错位/溢出；实际截图显示星露谷气质与深圳特色，不是几何占位。阶段 60b 独立视觉 QA 的截图与 PASS/FAIL 结论、阶段 90 独立复核、至少 3 张最终验收截图。证据：`.artifacts/qa-visual/`、`.artifacts/verify/` 截图与报告；重大视觉缺陷（Critical/High）为 0 才能 PASS。
- **T6 交互与可用性**：键鼠可完成全部核心路径；触屏可完成核心流程（移动/建造/推进/面板/存档）；1440×900、1280×800、390×844 竖屏、844×390 横屏无横向溢出且关键元素可操作；模态期间时间/输入不异常；帮助/设置/静音/返回标题/重开可用；错误/缺资源有清晰反馈；键盘焦点可见。证据：e2e、QA 视觉/交互报告、最终验收实测。
- **T7 音频与反馈**：有 Web Audio 背景音乐与关键音效且可静音/调音量；不阻塞加载、不依赖外网；关键动作有音画反馈；通关/升级/日终有明确庆祝或结算反馈。证据：实现与 QA 实测；不存在仅代码但无法触发的情况。
- **T8 存档与稳定性**：自动保存 + 手动保存/读取/继续；刷新或重开浏览器可恢复日期、资金、至少 1 栋建筑、科技、任务/NPC 等关键状态；损坏/缺档不崩溃；存档版本可控；连续游玩无明显内存/性能崩坏（60fps 目标，移动端可降级）。证据：单元测试、e2e、QA；无 Critical 存档缺陷。
- **T9 三端产物**：存在且有效：
  - `release/ShenzhenAI-1.0.0-win-x64.zip` 含 `.exe` 与资源、可解压；
  - `release/ShenzhenAI-1.0.0-linux-x64.tar.gz` 含可执行文件与资源；
  - `release/ShenzhenAI-1.0.0-android.apk` 含 AndroidManifest/Web 资源/dex，签名结构有效；
  - `release/web/index.html` 可从静态服务加载游戏；
  - `npm run verify:release` 退出码 0；`npm run build` 后 Web 不回归。证据：构建日志、归档清单/APK badging/签名校验、verify:release 输出；无法实机运行的项目（Windows 真机/Android 真机等）如实标注“未验证”，须在 Linux 可实跑的部分尽量实跑并记录。诚实标注本身是验收要求；伪造产物或冒充签名将判失败。
- **T10 交付文档与诚实性**：README（玩家/开发/操作/安装）、DELIVERY、CONTENT_MATRIX、QA 两份报告、QA_RESPONSE、PLATFORM_BUILD、VERIFICATION、SHA256SUMS 均存在且与实际一致；链接/路径有效；无未声明的占位、空章节、假测试；明确列出未验证项与限制；许可说明真实。`node <kit>/checks/verify-delivery.mjs` 与 `npm run verify:release` 通过；独立验收 `docs/VERIFICATION.md` 给出 PASS 且 `CRITICAL_BLOCKERS: 0` 方可进入交付。证据：文档、校验和、最终验收报告。

## C. 非功能与体验基线

- 性能：桌面 1280×800 下交互流畅（目标 60fps，允许低端降级但不得卡到无法操作）；首屏加载在本地资源下快速完成；移动端粒子/动画可降级。
- 可读性：中文界面无错字/乱码/截断；关键数字格式清晰（¥、人、PFLOPS 等统一）；文字对比度符合基本可读性。
- 依赖与许可：只使用许可允许的开源依赖；保留 LICENSE/第三方声明（至少列出依赖及许可证）；不引入未授权商业素材；所有美术/音频默认自制程序化。
- 单机：无登录、无服务器、无遥测、无外部请求；所有状态本地持久化。
- 可重复构建：`npm ci`（有 lockfile）后按文档能重建 Web 与三端产物；变更是真实的，不依赖作者机器上的隐藏状态（环境专属工具如 JDK/Android SDK 除外并在文档中列明）。

## D. 责任阶段与证据映射（供阶段 00 细化）

- 00 总纲/美术/技术/验收文档；10 工程与测试骨架（npm test/build）；20 模拟、内容目录、自动通关（test/simulate）；30 标题/城市渲染与截图（build、artifacts）；40 可玩 UI/音效/存档（test/build）；50 内容整合/verify:content/e2e（五脚本）；60a/60b 独立 QA 报告与证据；70 修复回归；80 三端产物与 verify:release；90 最终独立验收与 VERDICT；95 README/DELIVERY/SHA 与最终校验。

## E. 证据最低要求（防自欺）

- 所有“通过”必须对应实际命令与退出码、真实截图或可复查日志；未运行写“未验证”。
- 关键 T 项（T2、T4、T5、T9、T10）须由独立于实现者/作者的会话或 QA 复核；不能只由开发者自评。
- 不得为了通过验收而删除需求、降低测试断言或修改 `docs/ACCEPTANCE.md` 的判定标准；发现问题时修复产品或按流程返工。
- 最终截图必须来自最终构建/当前版本；若使用旧版截图或外部图，验收判失败。
