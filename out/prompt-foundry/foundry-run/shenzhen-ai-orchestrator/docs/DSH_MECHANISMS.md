# DSH 机制与事实依据

> 核验日期：2026-12-15。运行版本：`@deepseek-ai/dsh@0.2.3-alpha.4`（`cordis_inspect` Runtime.getVersion 与 `dsh/package.json`）。
> 本文件只写查证到的接口事实；未验证的内容单独列出。“本环境”指本次交付所在的 DSH Desktop profile（`DSH_PROFILE=desktop`，安装目录位于 `.../resources/app.asar`）。

## 1. 新顶层会话的核心机制：headless CLI

来源：安装包 `node_modules/@deepseek-ai/dsh/README.zh.md`、`node_modules/@deepseek-ai/dsh-headless/README.zh.md`、`dsh-headless/src/json-stream.ts`；本机实测 `--profile headless --help`。

- 启动器用法：`dsh --profile headless [options] [task...]`。
- 一次调用 = 一个**新的持久化会话**，完成单个任务、打印最终答案并退出；不打开端口、不留后台进程。不传 `--session-id` 时使用新的 `session-<uuid>`。
- 相关选项（实测 help）：
  - `--json`：stdout 输出按行 JSON 事件流（NDJSON），stderr 只留 `dsh:` 诊断。
  - `--session-id <id>`：沿用已持久化会话；未知 id 报错。**交付物B 从不传它**，确保阶段/修复都是新会话。
  - `--permission-mode <preset>`：选择权限预设（B 默认 `workspace-write`）。
  - `--approval-policy <ask|never>`：B 自动模式使用 `never`，不向用户请求在线审批。
  - `--add-dir <path>`：workspace-write 下额外授权目录（B 可通过 config 的 `dsh.addDirs` 传入）。
  - `-`：从 stdin 读取完整任务文本（B 把构建好的完整任务书从 stdin 送入，避免命令行长度与转义问题）。
- 退出码：任务完成正常退出为 0；中止/出错为 1。按文档与源码，正常完成判定必须同时满足：**exit code 0、收到 `final` 事件、`final.reason.kind === "completed"`**。B 的 `runHeadlessSession` 正按此判定。
- 本机未设置 `DEEPSEEK_API_KEY`；headless profile 已存在（`~/.dsh/profiles/headless`）。headless 默认**不读取 GUI 保存的凭据**，只使用启动环境、workdir `.env`、`$DSH_HOME/.env` 等。B 的 worker cwd 是 `<run>/workspace`（或 init 指定的外部工作区），所以凭据文件应放在 `<run>/workspace/.env` 或 `$DSH_HOME/.env`，**不是** `<run>/.env`；`doctor --run <run>` 会按运行的真实工作区检查。默认路径没有模型凭据，因此 B 的编排自测全部使用假 DSH 运行器；完整游戏生产尚未执行。 
- **OpenCode Go 复用（DSH Desktop 已配置的 provider）**：本机 `DSH_PROFILE=desktop`，Desktop profile 配置 `agent-default-model` 为 `opencode-go / deepseek-v4.1-flash`，凭据存于 `$DSH_HOME/.credentials.yaml` 的 `refs.OPENCODE_GO_API_KEY`。headless profile 默认把 `credentials` 插件设为 disabled、模型为 `deepseek-official`，因此不能直接用这份凭据。B 的 `--provider opencode-go` 把 `config/providers/opencode-go.headless.patch.yml` 通过 `--patch` 传给 headless：重新启用 credentials、设置同款 provider/model，并令 `apiKeyEnv: OPENCODE_GO_API_KEY`；`doctor --run` 则只检查该引用是否存在（读键名，不读/不打印值）。本机已用 `dsh --profile headless --patch ... --json ...` 实测一次短提示，收到 `final.reason.kind = "completed"`，**未提供 DEEPSEEK_API_KEY**；详见 `EVAL.md` 的增量验证节。
- 本机调用 CLI 的方法（旧版本或安装布局可能不同）：
  ```sh
  ELECTRON_RUN_AS_NODE=1 "$DSH_NODE_EXECUTABLE" \
    "$DSH_INSTALL_DIR/node_modules/@deepseek-ai/dsh/lib/bin.js" --profile headless --help
  ```
  `orchestrator.mjs doctor` 在未找到 `dsh`/`DSH_CLI` 时会以上述环境变量回退。实测 `headless --help` 退出码 0。
- 不使用 `--session-id`：阶段间上下文隔离，修复也启动新会话；需要多轮修订时由全新的修复会话读取上轮报告与门禁失败摘要，而不是复用同一段对话。这就是“绝不把所有工作放在一个会话”的硬实现。

## 2. NDJSON 事件与本工具的守卫

来源：`dsh-headless/src/json-stream.ts` 中 `projectJsonRun` 的事件构造；B 的 `lib/dsh.mjs` 消费同一形态。

| 事件 | 关键字段 | B 的用途 |
|---|---|---|
| `session` | `sessionId`, `cwd` | 记录本阶段的新会话 id，用于证明每次都是新顶层会话 |
| `status` (phase=`turn_start`/`step_start`/`step_end`) | `turn`, `step`, 可选 `usage`（`assistant/message` 的用量汇总） | 在 `step_end` 累计 token；缺失 usage 的步骤计入 unknown |
| `tool_call` | `tool`, `input` | 统计工具调用数；监控 subagent/subagent_fork 与 workflow/ralph/connector_subagent |
| `tool_result` | `status`, `result`, 可选 `error` | 仅作为日志；不据此信任结果 |
| `text` / `thinking` | `text` | 写入会话日志；不参与门禁判断 |
| `final` | `sessionId`, `reason`, `text` | 完成判定与摘要；final 不做长度限制，其它事件有 8/32KiB 上限 |

- token 统计仅在 provider 给出 usage 时准确；未报 usage 的步骤 B 不会猜数，而是在状态里记 `unknownUsageSteps`。**成本守卫在 provider 不报告 usage 时不再准确**——仍有时长/工具调用/子代理硬限制。这一点在 `docs/COST_CONTROL.md` 和 EVAL 中作为限制写明。
- 守卫命中即 `SIGTERM`（再 `SIGKILL`）终止会话。终止发生在 `tool_call`/`step_end` 事件被读取时；这不保证已经发出的子代理/工作流在终止前完全没有启动过（子代理本身也是成本），所以直接把这类调用禁止。
- 始终禁止的工具名：`subagent`、`subagent_fork`、`workflow`、`ralph`、`connector_subagent`。没有放开参数或配置开关——嵌套子代理/工作流的 token 与工具调用不进入父会话的事件流，无法让父会话的 token/tool 上限成为真实硬限制；多智能体通过独立顶层会话实现（并行 QA、修复/返工等），各自计入预算。
- 守卫是**会话工具事件级**，不是进程级隔离：拥有 bash 与 DSH 环境/凭据的 worker 理论上可以自行另起 `dsh --profile headless` 进程，绕过会话计数。B 面向可信用户与配合执行的模型，不宣称能防恶意 worker；需要强隔离时请用 OS/容器或受限权限。

### 2.1 沙箱与 worker 的可写范围（重要实现依据）

来源：安装包 `dsh-fs-sandbox/README.zh.md`、`dsh-sandbox-local/README.zh.md`，以及 `dsh-base/cordis.patch.yml`（headless 继承 base，含 `tool-fs`、`fs-sandbox`、`bash-sandbox`、`sandbox-policy`）。

- `workspace-write` 下，文件写入/编辑/补丁与 shell 子进程都被限制在**会话工作区**、显式额外可写根和平台临时区域内。因此“报告/handoff 写在运行目录、而 worker 的 cwd 是 `<run>/workspace`”在真实沙箱中可能被拒绝。
- B 的解决：worker 的报告与 handoff 写在工作区内 `<workspace>/.orchestrator/reports|handoffs`；编排器读取后复制到 `<run>/reports|handoffs` 归档（`.orchestrator/`、`.cache/` 已加入写范围快照忽略列表）。这样 Linux/macOS/Windows 的 workspace-write 下都能完成交接，且不依赖 `--add-dir`（Windows ACL 后端不支持额外根）。
- 依赖安装/下载缓存可能写宿主 home；B 自动模式会向 headless 进程注入落到 `<workspace>/.cache/` 的缓存环境变量（npm、XDG、Gradle、Electron、Playwright；已有同名环境变量优先，`config.workerEnv` 可覆盖）。手动模式无法注入，worker 需自行把缓存放工作区或由用户调整权限。
- 沙箱只限制写入，不改读取；所以下一阶段仍能读取运行目录里的 QA 报告。
- 这不代表 B 能绕过 DSH 权限系统：它通过把输出放进可写范围来配合沙箱，而不是请求扩大权限。若用户显式把某阶段 `permissionMode` 改为 `danger-full-access`，那是用户的决定（扩大访问面）。

## 3. 为什么不用其他“新会话/多代理”接口

- **同会话子代理**（`subagent`/`subagent_fork`）：上下文在同棵树内累积，子代理数量没有运行时硬上限；对长流程容易产生成本爆炸。B 默认关闭，只在显式允许时用于极小只读任务。
- **workflow**：单次调用可 fan-out 大量子代理，与“限制单会话子代理数量/成本”的目标冲突；B 的守卫禁用。
- **`session_send_message`**（Web profile 的 session-control 工具）：从文档看需要 Web profile + 启用禁用项，只能向 Session 控制器可解析的普通 Session 发消息（不等待回复），且 Desktop 组合不提供该工具；它也不负责启动新会话。B 不依赖它。
- **DSH 定时任务（schedule）**：可以按时间新建 session，但需要由用户在 DSH 中显式授权创建，且是时间驱动，不是阶段依赖驱动的 DAG；不适合这里“按门禁结果推进/修复”的编排。B 未使用或修改任何定时任务。
- **GUI 自动点击**：不支持/不可移植，B 不做。

## 4. 技能发现与安装

来源：`node_modules/@deepseek-ai/dsh-skill-filesystem/README.zh.md`、`dsh-tool-skill/README.zh.md`。

- 本地 skill 可发现位置：`<projectRoot>/.dsh/skills/<name>/SKILL.md`、`<projectRoot>/.agents/skills/...`、`$DSH_HOME/skills/<name>/SKILL.md`（以及自定义根）；不支持递归发现嵌套的 `SKILL.md`。
- `SKILL.md` 需要 YAML frontmatter，必填 `name` 与 `description`，目录只先加载摘要，模型调用 `skill` 时才加载正文，正文中列出的引用资源按需读取。这正是交付物B 的渐进加载入口。
- `orchestrator.mjs install-skill --scope project|user` 只是复制本套件至上述目录；不改 profile、不安装插件，需要时加 `--force` 覆盖。自测会把 SKILL 安装到临时项目并验证 frontmatter 与 CLI 可执行（见 EVAL）。

## 5. 本机实测记录（只读探测）

- `node orchestrator.mjs doctor`（未改任何 profile）在本机：
  - Node 26.15.0 ✓；DSH CLI 来源 `desktop-env`，headless `--help` exit 0 ✓；npm/git/java/adb ✓。
  - 默认凭据引用 `DEEPSEEK_API_KEY` 未找到；默认路径需要配置凭据或改用手动模式。
- 使用 Desktop 已配置的 OpenCode Go：`init --provider opencode-go` 后 `doctor --run` 检查到 DSH 凭据存储中的 `OPENCODE_GO_API_KEY`，`autoReady=true`；用该运行配置执行一次 headless 短提示，无需 `DEEPSEEK_API_KEY` 即完成（见第 1 节）。
- 详见 `EVAL.md` 的命令与输出摘录。

## 6. 未验证 / 已知不确定

- 默认 headless/DeepSeek 路径未执行真实模型会话（无 `DEEPSEEK_API_KEY`）。OpenCode Go 预设做过一次单短提示的真实 headless 冒烟；完整阶段生产、模型输出质量和真实游戏运行均未验证。假 DSH 运行器只验证编排协议、事件处理与门禁逻辑。
- 未在真实 DSH `workspace-write` 沙箱里实测 worker 写 `<workspace>/.orchestrator/` 与 `.cache/`；该设计依据 `dsh-fs-sandbox`/`dsh-sandbox-local` 文档与 workspace 可写范围推断，已用假运行器验证路径协议。若未来 DSH 版本改变可写根规则，需要复测。
- 未在 Windows 上实际运行 B 或 DSH CLI；路径/引号/`.cmd` 兼容性按 Node 通用方式编写，真实 Windows 用户可能需设置 `DSH_CLI` 或 `dsh.command` 为正确入口。
- DSH 版本或用户自定义 profile 可能改变事件字段、工具名、headless 参数；升级后请运行 `doctor` 与自测，必要时更新 `lib/dsh.mjs`。
- 权限模式名称/语义取决于 profile 配置；B 默认传 `workspace-write`，如用户的 profile 不支持该预设会启动失败并记录为 blocked，需要用户配置。
- provider 未报告 usage 时 token 上限无法准确执行；见第 2 节。
- 阶段任务的真实可完成性依赖后续会话、网络、JDK/Android SDK、Chromium 等环境；B 不能保证在任一环境都自动跑通游戏生产，只能保证流程、门禁与阻断。

## 7. 主要来源路径（本机安装包内）

- `.../app.asar/node_modules/@deepseek-ai/dsh/README.zh.md`、`docs/user/session-control.zh.md`
- `.../node_modules/@deepseek-ai/dsh-headless/README.zh.md`、`src/json-stream.ts`
- `.../node_modules/@deepseek-ai/dsh-skill-filesystem/README.zh.md`、`dsh-tool-skill/README.zh.md`
- 运行时版本来自 `cordis_inspect` Host Runtime.getVersion，以及 `dsh/package.json`。
