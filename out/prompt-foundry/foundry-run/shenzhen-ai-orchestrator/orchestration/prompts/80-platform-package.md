# 阶段 80 · Windows、Linux、Android 打包与产物校验

## 本阶段使命

把已验证的网页游戏打成用户可以真正拿到的三个平台可运行产物，并用自动化校验证明包结构与 Web 资源正确。**三端都必须有真实产物**：Linux 可执行文件包、Windows .exe 包、Android APK；不能只给说明或脚本。

## 必读输入

- `docs/ACCEPTANCE.md`、`docs/TECH_ARCHITECTURE.md`、`{seed}/TECH_AND_ACCEPTANCE.md`
- 阶段 70 的 handoff、`docs/QA_RESPONSE.md`、当前 package.json/构建配置。

## 强制产物（路径与命名固定）

- `dist/index.html` 为 Web 构建；另复制到 `release/web/`（含全部静态资源）。
- `release/ShenzhenAI-1.0.0-win-x64.zip`：Windows x64 可运行包（Electron 打包后 zip），内含 `ShenzhenAI.exe` 及其资源；解压后可直接运行。
- `release/ShenzhenAI-1.0.0-linux-x64.tar.gz`：Linux x64 可运行包，内含名为 `ShenzhenAI` 的可执行文件及其资源；在 Linux 上启动后加载同一游戏。
- `release/ShenzhenAI-1.0.0-android.apk`：可安装的 Android APK（debug 签名可接受但必须在文档标注；如能配 release keystore 更好，但不能伪造签名），WebView 中可离线加载游戏；使用 Capacitor 等默认布局时，APK 内必须能在归档中看到 `assets/public/index.html`（或 `assets/public/.../index.html`）。
- `release/SHA256SUMS.txt` 可在本阶段或阶段 95 生成；至少确保阶段 95 能计算。

## 做什么

0. **打包卫生（先做）**：`.orchestrator/`、`.cache/`、`.env`、日志与测试产物绝不能被塞进 Web 静态目录、Electron `app.asar`、Android `assets/public` 或三端发布包。更新 `.gitignore` 与打包配置/脚本（例如 electron-builder `files` 白名单、Electron 打包只带 `dist/` 与必要资源、Capacitor 只同步构建产物）明确排除这些路径；`.cache/` 里可能有 Playwright 浏览器/npm 缓存，体积很大且可能含敏感内容。打包后可用 `unzip -l`/`tar -tzf` 检查 `.cache/`、`.orchestrator/`、`.env` 没有进入归档，并在 `docs/PLATFORM_BUILD.md` 记录。
1. **Electron 桌面壳**
   - 新建 `electron/main.*`，使用安全的 BrowserWindow 设置（contextIsolation、nodeIntegration 关闭、合理窗口尺寸/最小尺寸、离线 loadFile 指向构建产物、相对 base 兼容 `file://`；如 `vite base` 需要改成 `./`，现在调整并在各模式验证）。支持 Windows/Linux 基本菜单/全屏/退出与全屏时禁止误触。检查生产包内没有 dev server 依赖。
   - 用 `@electron/packager`、`electron-builder` 或等效工具在 Linux 主机生成：
     - linux-x64 可执行目录并打成 tar.gz；
     - win32-x64 可执行目录并打成 zip（可跨平台用 electron-packager 下载 win32 运行时；若下载/打包工具因网络不可用，明确 blocked 并给出已尝试命令与缺失条件，不能伪造 exe）。
   - 生产依赖与 electron 版本进 package.json/lock；不要把 node_modules 源目录整个塞进 release 之外的杂物。
   - 如果 Linux 环境有 xvfb 或可用的无头显示，启动 Linux 打包后的应用做冒烟（加载页面、无崩溃）并记录；若无法运行 GUI，至少验证可执行位、Electron 资源与 `asar` 可读，并在文档标明“未在真实桌面启动验证”。
2. **Android（Capacitor 或等效 WebView 打包）**
   - 准备 Android 工程：Capacitor（推荐，若网络允许）或手写最小 Android 工程；将 `dist/` 作为离线资源放入。应用名“深圳AI之都”、包名（如 `com.shenzhen.aicapital`）、横竖屏策略合理（支持横屏与竖屏或按 GDD 设计），WebView 设置允许本地存储、禁用明文外网请求/不需要网络权限（若可行）。
   - 使用本机 JDK/Android SDK/Gradle 构建 debug APK；如环境缺 JDK/SDK/网络，先诊断并尝试用可用组件（检查 `java`、`javac`、`$ANDROID_HOME`、`sdkmanager`、Gradle wrapper）。仍不可用则 blocked 并记录确切缺失；**不得**把空文件改名为 .apk 或复制无关 APK 冒充。 
   - APK 产出后校验：`unzip -l` 能列出 `AndroidManifest.xml`、`assets/public/index.html`（或等效 Web 资源）、`classes.dex`；有 `aapt`/`apksigner` 时验证 badging 与签名；没有也无所谓但记录。
   - 尽量做模拟器安装/启动验证（若有 AVD 与 KVM/足够资源）；若没有或太慢，注明“未在 Android 真机/模拟器运行验证”，这是允许的限制但要诚实。
3. **npm 脚本与自动校验**
   - 新增（或完善）`package.json` 脚本：`package:web`、`package:win`、`package:linux`、`package:android`、`verify:release`。确保这些脚本在本机可重复执行。
   - `npm run verify:release`（`scripts/verify-release.*`）是门禁命令：校验 release 文件存在且非空、zip/tar.gz 归档完整且包含可执行/资源、APK 含 AndroidManifest 与 Web 资源、Web 入口存在、应用名/版本标记正确；失败给出具体路径并退出非零。不能仅检查文件存在就通过。
   - 确保最终校验环境有 `zip`、`unzip`、`tar`（项目文档与 `PLATFORM_BUILD.md` 写明）。`checks/verify-delivery.mjs` 对缺失的 `unzip`/`tar` 采取 fail-closed，部分校验会在 90/95 失败。保留打包后归档中**不含** `.cache/`、`.orchestrator/`、`.env` 的证据（如 `unzip -l`/`tar -tzf` 摘要）。
   - `npm test`、`npm run build`、`npm run verify:content` 必须继续通过；若打包修改了运行路径/资源路径，跑 `npm run e2e` 确认网页版未回归（e2e 可能不在本阶段门禁命令里，但请真实运行并记录）。
4. **文档与证据**
   - `docs/PLATFORM_BUILD.md`：三端构建命令、前置条件（Node、Electron 打包工具、JDK/Android SDK/Gradle 版本）、产物路径/大小/SHA256、校验命令与实际输出、已验证与未验证项（Windows 实机、Linux 桌面运行、Android 真机/模拟器分别写清）、如何安装运行。
   - 生成/保留 `release/` 产物，记录它们确实由当前代码打出的证据（日志/命令/哈希）。
   - 报告与 handoff 写清所有实际运行命令与退出码；`known_issues` 诚实列出环境无法验证的项。

## 边界

- 不修改游戏玩法与美术质量目标；若为了打包不得不改运行路径/打包配置，跑完整回归，并在 handoff 写明。
- 不伪造平台产物、不把 HTML 改名成 exe/apk、不跳过 `verify:release`。不修改种子/QA 报告/验收标准。
- 构建缓存可以写在工作区约定目录或用户缓存；不要把密钥、签名口令提交到仓库或打印到日志。若需要签名口令而环境没有，使用 debug 签名并说明。
