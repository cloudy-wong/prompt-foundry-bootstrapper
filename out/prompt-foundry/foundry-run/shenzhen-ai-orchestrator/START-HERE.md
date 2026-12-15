# START-HERE · 交付物B 使用指南

**交付物B是什么？** 一个“编排系统”，不是游戏成品。把 B 交给 DSH，它会按 12 个阶段**按需启动新的顶层会话**生产《模拟城市：深圳AI之都》；若没有自动条件，会生成任务书让你在新顶层会话中执行。游戏源码与 Windows/Linux/Android 包是后续运行 B 的产物，不在本目录里。

为何这样设计、相比“一个会话 + 一堆子代理”的好处：见 `docs/DESIGN_DECISIONS.md`；成本守卫细节见 `docs/COST_CONTROL.md`。

## 1. 你需要准备什么

- **运行编排器**：Node.js ≥ 20（本机测试版本 26.15.0），npm。B 本身零 npm 依赖。
- **自动模式**（推荐但有前提）：
  - DSH CLI 可被解析：`dsh` 在 PATH、设置 `DSH_CLI`，或运行于 DSH Desktop 环境中（B 会用 `DSH_NODE_EXECUTABLE` + `DSH_INSTALL_DIR` 回退）。
  - headless 可用的模型凭据。随附 headless profile **默认不读取 GUI 保存的密钥**；请设置 `DEEPSEEK_API_KEY`（或你所用 provider 的凭据）到进程环境、`$DSH_HOME/.env`，或 worker 工作区的 `.env`（默认 `<run>/workspace/.env`；headless 的 cwd 是工作区，**不会**读取 `<run>/.env`）。更推荐进程环境或 `$DSH_HOME/.env`，避免把密钥文件放进可能被发布的工作区。`doctor` 只检查是否存在，不会读取/打印值；已有运行用 `doctor --run <run>` 核对实际检查的工作区。
  - **如果 DSH Desktop 已经在用 OpenCode Go**：不需要额外提供 `DEEPSEEK_API_KEY`。用下面的 `init --provider opencode-go` 创建运行；它会通过一个 `--patch` 覆盖层让 headless 复用 DSH 凭据存储（`$DSH_HOME/.credentials.yaml`）中的 `OPENCODE_GO_API_KEY`，并把模型设成与 Desktop 相同的 `opencode-go / deepseek-v4.1-flash`。这不会修改 DSH profile，也不读取/打印密钥值。
  - 如果这些条件不满足：不会有任何模型被调用，使用下面的**手动模式**。
- **手动模式**：只需 DSH Desktop 或 Web（你自己能新开顶层会话），不需要 headless 凭据。
- **游戏生产阶段额外需要**（由后续 worker 会话检查/安装）：npm 网络或缓存、用于截图/E2E 的 Chromium/Playwright、用于桌面打包的 Electron 工具、用于 Android 的 JDK 与 Android SDK/Gradle。
- 最终校验（阶段 90 的 `verify-delivery --phase core` 与阶段 95 的完整校验）需要 `zip`、`unzip`、`tar`；这些工具缺失时校验是 **fail-closed**（不会把“未检查”当作通过）。自测同样使用这些工具生成/检查模拟归档。

先跑（若已有运行，可加 `--run <dir>` 让凭据检查对准它的真实工作区）：

```bash
cd <交付物B目录>
node orchestrator.mjs doctor
```

`doctor` 只探测 CLI 的 `--help`，不会发起模型请求。输出会分别告诉你“CLI 是否找到”“headless 凭据提示是否存在”“自动模式是否就绪”以及 Java/adb 等打包工具情况。`autoReady` 同时要求 CLI 可用与检测到凭据提示；如果你用自定义 provider 而未使用 `DEEPSEEK_API_KEY`，它可能显示未就绪，以实际 headless 能否启动为准。

## 2. 安装为 DSH 技能（可选但推荐）

```bash
# 安装到当前项目的 .dsh/skills/（DSH 自动发现，不需要改 profile）
node orchestrator.mjs install-skill --scope project --project-root <你的项目根>

# 或安装到 $DSH_HOME/skills/（用户级）
node orchestrator.mjs install-skill --scope user
```

之后新开一个 DSH 会话，说“用交付物B开始生产《模拟城市：深圳AI之都》”或直接 `/shenzhen-ai-orchestrator`。DSH 只会先加载 SKILL 摘要，需要时再读正文与索引——不会一上来吃掉全部阶段任务书。

> 安装只是复制本套件；不会改 DSH profile、不会安装插件、不会启动模型。重复安装需 `--force`。

## 3. 一次完整生产（自动模式）

```bash
node orchestrator.mjs init --run runs/shenzhen-ai-capital
node orchestrator.mjs run  --run runs/shenzhen-ai-capital
```

如果要用 DSH 已保存的 OpenCode Go 凭据，把第一行改成：

```bash
node orchestrator.mjs init --run runs/shenzhen-ai-capital --provider opencode-go
node orchestrator.mjs doctor --run runs/shenzhen-ai-capital   # autoReady=true 后再启动
```

- 默认串行：每阶段用 `dsh --profile headless --json --permission-mode workspace-write --approval-policy never -` 启动**全新顶层会话**（不带 `--session-id`）。
- 阶段之间通过 `<run>/handoffs/<stage>.json` 与 `<run>/reports/<stage>.md` 交接，编排器**独立重跑**门禁命令。
- `run` 默认串行；`--jobs 2` 仅会让同一并行组的独立阶段同时跑。当前默认可并行组只有 `60a-functional-qa` 与 `60b-visual-ux-qa`（都只读，写各自证据目录）。
- 会话内子代理与 `workflow/ralph/connector_subagent` **一律禁止、没有放开参数**（嵌套子代理消耗不会被父会话守卫完整计量）；多智能体由并行/串行的独立顶层会话实现（如 60a/60b QA 双阶段），各自计入预算。阶段有 token/工具调用/时长上限，自动模式实时读取 NDJSON 事件并终止超限会话。全局默认上限 24 个顶层会话、3,500,000 token（都在 `config/orchestrator.config.json` 可调）。
- 门禁失败会**新开**修复会话（最多 2 次）；最终独立验收失败会触发一轮返工（重置 70/80/90），耗尽即 blocked。
- 为兼容 DSH 的 workspace-write 沙箱，worker 把报告与 handoff 写在工作区 `.orchestrator/` 下，编排器校验时把它们归档到 `<run>/reports/` 与 `<run>/handoffs/`；自动模式还会把 npm/Gradle/Electron/Playwright 缓存默认重定向到 `<workspace>/.cache/`（可用 `workerEnv` 覆盖）。手动模式不能注入这些环境变量，必要时请在任务会话里把缓存放工作区。

期间可另开终端查看：

```bash
node orchestrator.mjs status --run runs/shenzhen-ai-capital
```

`run` 的进度与每次尝试的 session id/token/工具数/子代理数在 stderr；完整证据在 `<run>/state.json`、`<run>/gates/`、`<run>/logs/`。

## 4. 手动模式（没有 headless 凭据，或想亲自控制每个新会话）

```bash
node orchestrator.mjs init --run runs/shenzhen-ai-capital
node orchestrator.mjs next --run runs/shenzhen-ai-capital
```

`next` 会：
- 把下一个阶段的完整任务书写到 `<run>/prompts/<stage>.a1.md`；
- 打印一段**可复制的启动语**。在 DSH 中**新建一个顶层会话**（工作目录 = 输出的工作区路径），粘贴启动语即可；
- 完成后运行：
  ```bash
  node orchestrator.mjs gate --run runs/shenzhen-ai-capital --stage <阶段 id>
  ```
- `gate` 通过后继续 `next`；失败时再次 `next` 会生成新的**修复任务书**。

**重要限制**：手动模式下编排器不接管模型会话，因此没有 NDJSON 事件流，无法实时统计 token、工具调用或强制拦截子代理。所有“预算/子代理”约束此时依靠任务书与你的执行环境；`state.json` 中手动尝试的 token 会显示 0（未测量），不要把 0 当作“没花钱”。需要强制成本守卫时请配好自动模式。

## 5. 理解产物是什么、不是什么

- **是**：可执行的 B；12 阶段任务书；需求种子；门禁；假 DSH 自测；最终交付校验脚本；设计/机制/成本/运行文档。
- **不是**：已完成的游戏、游戏源码、APK/EXE、完整生产记录。编排逻辑与门禁的自测使用**假 DSH 运行器**；此外对真实 DSH CLI `--help` 做过探测，并在 OpenCode Go 预设下用你的 DSH 凭据存储做过一次最小 headless 冒烟（单个短提示，不是完整阶段/游戏）。完整游戏生产尚未启动；默认 headless/DeepSeek 路径仍未验证。
- 获取完整游戏需要你（或后续会话）运行 B。B 不会自动消耗付费模型；`run` 是否启动真实会话取决于你是否执行它。

## 6. 自测与交付校验

```bash
# 交付物B 自测：假 DSH 覆盖全流程/并行/修复/守卫/最终返工/手动模式
node --test --test-concurrency=1 tests/*.test.mjs

# 交付物B 结构/需求覆盖/无伪装产物检查
node checks/check-kit.mjs

# 真实 CLI 探测（不调用模型）
node orchestrator.mjs doctor
```

自测不依赖模型、不需要网络；但全流程测试需要系统有 `zip`、`unzip`、`tar`（用于生成并校验模拟的三端归档）。详细验收记录见 `EVAL.md`。

## 7. 游戏阶段的文档入口（供后续 worker 会话）

- 需求种子：`seed/PRODUCT_BRIEF.md`、`seed/GAMEPLAY_SPEC.md`、`seed/ART_DIRECTION.md`、`seed/TECH_AND_ACCEPTANCE.md`
- 阶段产物规范：任务书在 `orchestration/prompts/`，由编排器在运行时填入写范围、预算与交接摘要
- 最终交付校验：`checks/verify-delivery.mjs`（90/95 阶段门禁使用）

## 8. 改配置与常见问题

- 改阶段/写范围/任务书：`orchestration/stages.json` 与 `orchestration/prompts/*.md`。改完跑自测。
- 换模型 provider：`init --provider <name>`；当前套件提供 `opencode-go`，预设位于 `config/providers/`（覆盖层 + 配置）。不带该参数时使用 headless + `DEEPSEEK_API_KEY`。
- 改预算/权限/并行：
  - 在 `<run>/config.json`（一次运行生效）或套件 `config/orchestrator.config.json`。
  - `limits.budgetOverrides` 可按阶段覆盖 `maxTokens/maxToolCalls/maxSeconds`（自动与门禁都会用）。
  - `permissionMode` 默认 `workspace-write`；打包阶段若因沙箱无法访问 SDK/缓存，可对该阶段配 `permissionOverrides`，但这会扩大写权限，需你确认后再改。
  - `jobs` 默认 1；`--jobs 2` 仅对同一 `parallelGroup` 且写范围不相交的阶段生效。
- blocked 了：看 `status` 与 `<run>/gates/<stage>.json`，修复环境或调整任务书后 `unblock --stage <id>`，再 `run --stage <id>`；若是成本守卫，先确认是否值得提高限额，不要盲目重试。
- 没有 headless 凭据：全部改用 `next`/`gate` 手动模式，或配置凭据后 `run`。
- DSH 找不到：`doctor` 会显示查找来源；设置 `DSH_CLI` 或在 `<run>/config.json` 设置 `dsh.command`（数组如 `["node","/path/to/dsh/lib/bin.js"]`）。本机探测结果见 `EVAL.md`。
- 需要更细的故障处理：`docs/RUNBOOK.md`。
