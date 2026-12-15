# BRIEF · 交付物B（深圳AI之都编排系统）

- 版本：v2（2026-12-15；说明：用户将交付目标从“直接制作游戏”改为“交付物B：DSH 执行它即可生产游戏”。旧版 v1 游戏制作契约已作废，见 STATE.md。）
- 交付物代号：B / `shenzhen-ai-orchestrator`
- 路由：FOUNDRY

## 目标与用途

用户要一个**渐进式按需加载的“交付物B”**：把 B 交给 DSH，DSH 按 B 的编排逐步生产出单机像素风游戏《模拟城市：深圳AI之都》（Windows / Android / Linux）。B 负责流程与规划，必须按需新开顶层会话、按需使用多智能体、按需并行或串行，绝不允许把全部工作塞进一个会话，并对上下文、子代理数量与 token 成本设置硬约束。

B 不直接携带游戏成品；它的产物是一个可执行的编排包：DSH 技能入口、确定性编排器、阶段任务书、种子需求、检查器、自测与文档。用户可用 `node orchestrator.mjs run --run <目录>` 自动驱动，或在没有 headless 凭据时按 `next` 产物手动开新顶层会话。

## 受众 / 场景 / 语言 / 交付位置

- 受众：要在 DSH 中启动并监督复杂游戏项目的用户；以及执行 B 的 DSH 智能体。
- 使用场景：本地单机离线开发与打包；DSH Desktop 或带 headless profile 的 CLI；可降级为手动新会话。
- 语言：简体中文（代码标识与协议字段英文）。
- 交付位置：`foundry-run/shenzhen-ai-orchestrator/`。

## 硬要求

- M1 **渐进按需加载**：`SKILL.md` → `INDEX.md` → 单个阶段任务书 → 按需读取的种子/参考。任何入口文件都不得要求预读全部阶段或全部种子文件；目录级 skill 摘要只加载描述，正文加载 `SKILL.md`。
- M2 **顶层会话隔离**：每个阶段/每次修复默认由编排器用 headless CLI 启动**新的顶层会话**（不传 `--session-id`）；阶段间只通过磁盘交接文件传递上下文。提供手动模式，生成可直接粘贴到新顶层会话的提示与启动语。
- M3 **可编排的串/并联**：阶段 DAG 带依赖、并行组与工作区写范围；默认串行，`--jobs N` 可按需并行独立阶段；只有同一并行组且写范围不相交的阶段才可同时启动。并行与写范围必须可测。
- M4 **成本守卫**：自动模式解析 headless 的 NDJSON 事件，跟踪 token、工具调用、子代理数量与时长；达到上限即终止并阻断推进。**会话内子代理与 `workflow`/`ralph`/`connector_subagent` 一律禁止（没有放开开关）**——嵌套子代理消耗不进父会话事件流，无法严格记账；多智能体通过编排器另开的独立顶层会话（如 QA 双阶段并行）实现，各自计入预算。每次尝试的 prompt 有字符上限。
- M5 **阶段门与有界修复**：每阶段要求机器可读 handoff、固定章节报告、文件/内容/命令门；门由编排器独立复跑，不只信 worker 自报。失败后用**全新会话**修复，最多 2 次；仍失败则 blocked 并保留证据。最终验证失败时会进入有界的返工循环。
- M6 **编码用户原始游戏需求**：种子与阶段任务书必须要求星露谷气质的精美像素美术、等距/俯视可探索深圳场景、足够广度与深度的模拟经营玩法、完整可交互与长时间游玩意趣，以及 Windows / Android / Linux 明确交付物；不得只产出骨架或设计稿。
- M7 **可验证**：编排器、检查器、安装脚本仅用 Node 标准库；用假 DSH 运行器覆盖新会话、门、重试、并行、守卫、写范围与验收流程；实际 `--help` 与已安装 DSH CLI 探测结果记录在 EVAL。
- M8 **安全与诚实**：自动会话以 `--approval-policy never` 非交互执行，默认 `workspace-write`；权限提升需用户显式配置。`init` 默认不覆盖已有运行；日志不回显密钥；手动模式无法强制拦截子代理与 token，文档必须写明。不得修改 DSH profile 或安装插件（除非用户另行要求）。
- M9 **交付物完整**：包含 BRIEF/EVAL/STATE/manifest、README/START-HERE、SKILL、INDEX、阶段任务书、种子需求、编排器、测试、DSH 机制事实与限制说明；自测与结构检查通过并留下真实退出码。

## 非目标

- 本交付物不包含已完成的游戏源码、APK 或桌面安装包；那些是后续运行 B 的产物。
- 不声称能在无 headless 凭据时自动跑通模型会话；该情形走手动模式或必须先配置凭据。
- 不通过 GUI 自动点击来创建顶层会话，不依赖未安装的 DSH 插件或私有接口。
- 不保证后续模型会话一次通过所有游戏验收；B 保证流程、隔离、预算、门与证据链。
- 不自动修复 B 自身修改 DSH profile、下载大模型或改变用户 DSH 配置。

## 输入、假设与未知

- 输入：用户原话两段（游戏需求、交付物B需求）。既有游戏设想作为种子素材，不是最终实现。
- 已查事实（2026-12-15，安装运行 `@deepseek-ai/dsh@0.2.3-alpha.4`）：
  - headless 用法：`dsh --profile headless [--json] [--permission-mode <preset>] [--approval-policy <ask|never>] [--session-id <id>] -`；省略 session-id 时每次使用新的 `session-<uuid>`；`--json` 输出 NDJSON，`session` 事件给出 sessionId，`tool_call` 事件给出工具名，`step_end` 状态带 usage，`final` 事件带结果与 reason。证据：安装包 `dsh-headless/README.zh.md`、`src/json-stream.ts`、本环境 headless `--help`。
  - 本环境可通过 `ELECTRON_RUN_AS_NODE=1 $DSH_NODE_EXECUTABLE $DSH_INSTALL_DIR/node_modules/@deepseek-ai/dsh/lib/bin.js --profile headless --help` 调用 CLI；无 `dsh` 全局命令。
  - 本环境 headless profile 存在，但 `DEEPSEEK_API_KEY` 未设置；headless 默认不读取 GUI 保存凭据。因此无法在本环境验证真实模型调用。
  - 本地 skill 发现路径：项目根 `.dsh/skills/<name>/SKILL.md` 或 `$DSH_HOME/skills/<name>/SKILL.md`；frontmatter 必填 `name`、`description`。（证据：`dsh-skill-filesystem/README.zh.md`）
- 假设：执行环境有 Node ≥20、npm；游戏生产阶段有浏览器自动化能力，打包阶段可准备 JDK/Android SDK 或标记未验证。
- 未知/待确认：用户在真实 Windows 与 Android 实机上的运行结果、headless 具体模型与凭据配置、游戏包体积目标。均在文档中列为未验证/可配置。

## 验收测试

- T1 **渐进加载与技能格式**：`SKILL.md` 有合法 frontmatter（name=shenzhen-ai-orchestrator、description 非空）；`INDEX.md` 提供按需路由；存在将 B 安装到临时项目 `.dsh/skills/` 的脚本且产出的 SKILL 可被解析。证据：`node --test tests/orchestrator.test.mjs` 中技能/加载测试通过；测试日志路径。
- T2 **CLI 可用**：`node orchestrator.mjs --help` 与关键子命令帮助正常；`doctor` 能解析本机 DSH CLI 并实际执行 headless `--help`，报告凭据告警但不泄露密钥值。证据：命令输出与退出码。
- T3 **全流程仿真**：用假 DSH 运行器从 init 跑到 95-delivery 全部通过；每个阶段产生新的 sessionId；门（npm test/simulate/build/verify:content/e2e/release 与 kit verify-delivery）实际执行并通过；release 产物与报告存在。证据：测试与示例运行 state.json/日志。
- T4 **硬守卫**：超过 token 上限、调用 `subagent`/`subagent_fork`（始终禁止，无放开参数，遗留 `--allow-subagents` 无效）、调用 `workflow`/`ralph`、超过工具调用数与超时均会终止会话并将阶段置为 blocked/失败；不会自动重试消耗预算。证据：专项测试。
- T5 **修复与预算**：首轮门失败后自动以新会话修复成功（attempts=2）；连续失败达上限后 blocked；修复会话数不超过配置；记录每次尝试 token/用量。证据：专项测试。
- T6 **并行与写范围**：`--jobs 2` 时 QA 两阶段真实并发且各自写范围外无改动；默认串行；越权写入被门拦截；越界修改会触发修复提示。证据：并发时间戳日志与 scope 门测试。
- T7 **手动模式**：`next` 生成带绝对路径的提示与粘贴用启动语、记录快照；模拟外部会话完成并运行 `gate` 后状态推进；失败后下一次 `next` 生成修复提示。证据：手动模式测试。
- T8 **游戏需求覆盖**：种子与阶段卡覆盖星露谷气质像素美术、等距可探索深圳、经营深度与广度、Windows/Android/Linux、完整测试/自动通关/截图验收；B 中没有游戏代码成品这一事实在文档中明确。证据：覆盖检查测试 + 人工核对。
- T9 **安全与诚实边界**：`init` 不覆盖已有运行；默认权限 `workspace-write` 与 `approval-policy never`；文档说明无 headless 凭据、手动模式无法硬拦截、Windows 实机/Android 真机可能未验证；日志不输出 API key。证据：测试与文档节。
- T10 **独立验证与结构检查**：独立子代理审查无关键缺陷；`python3 <foundry>/checks/run_checks.py <run_dir>` 退出码 0；manifest.task_checks 均可执行且 EVAL 记录实际命令与退出码。证据：EVAL。

## 任务专属检查计划

- `node --test tests/orchestrator.test.mjs`：编排器单元/集成/守卫/手动/并行/技能安装测试（用假 DSH，不调用真实模型）。
- `node checks/check-kit.mjs`：交付物完整性、技能 frontmatter、种子/阶段覆盖、阶段门脚本引用、无 game 源码冒充成品等结构检查。
- `node orchestrator.mjs --help` 与 `node orchestrator.mjs doctor`（真实 CLI 探测，不发起模型调用）。
- 结果登记到 manifest.task_checks 与 EVAL。

## 路由与加载

- 路由：FOUNDRY（模糊、高价值、多约束、多交付）。
- 已加载/将加载文件：`AGENTS.md`、`INDEX.md`、`modules/00/10/20/30/40/60`、`playbooks/code.md`、`templates/BRIEF.md`、`templates/EVAL.md`、`checks/run_checks.py`（按需）；DSH 运行时 skill `dsh-doc` 与其 `locate-docs.md`；安装包内 `dsh`、`dsh-headless`、`dsh-skill-filesystem`、`dsh-tool-skill` 的 README/源码（只读）。
- 确认闸门结论：交付 B 时未执行真实付费模型调用。后续（2026-12-15）用户要求接入其 OpenCode Go 凭据后，做了一次单短提示真实 headless 冒烟以验证凭据复用；未启动完整生产。若后续要自动跑全流程，需要用户确认开始（并会产生模型用量）。

## 预算与停机

- 候选数：主候选“确定性编排器 + 新顶层 headless 会话” + 备选“纯手动会话清单”（作为降级模式保留）；另比较“单会话多子代理”与“DSH 定时任务新建会话”（不采用，理由写入设计记录）。
- 修补上限：3 轮；连续两轮无改善即停。
- 验证方式：Node 自测 + 假 DSH 全流程仿真 + 真实 CLI 探测/帮助检查 + 独立子代理审查 + Foundry 结构检查。
- 工具/时间预算：本轮内完成；不用真实模型执行游戏生产。
- 失败后的降级方式：交付最强可用部分（编排器、任务书、种子、测试），在 EVAL 中明确未验证项；不把未运行项写成通过。
