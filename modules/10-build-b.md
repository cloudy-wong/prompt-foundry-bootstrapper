# 10 · 构建 B

> Load when: 已确认嵌套目标，准备在 `out/prompt-foundry/` 生成 B。
> Reads: `seed/01-b-contract.md`、`seed/02-architecture.md`；需要时再读 `seed/03-paper-synthesis.md`、`seed/06-external-patterns.md` 与对应模板。
> Produces: `work/BLUEPRINT.md` 与 B 的初稿文件

## 1. 先写蓝图

读合同和架构，不得跳过设计直接堆文件。把以下内容写到 `work/BLUEPRINT.md`：

- B 如何做到“一句话入口 → 优质交付物”；
- B 的薄入口、索引、阶段模块、playbook、引用、模板、检查脚本如何分工；
- 每个 B 文件对应合同中的哪一条；
- 风险与最可能的失败点；
- 验证计划与停机上限。

蓝图要短而可执行，不复制 seed 全文。蓝图完成后更新 `work/STATE.md`。

## 2. 按依赖顺序生成 B

B 是一个渐进式工作区，不是一条完整提示词。至少生成以下路径；内容以 seed 合同为准：

1. `AGENTS.md`：薄入口。说明 B 的身份、用户如何用一句话启动、**运行协议（收到请求先判定路由并写状态，再按需加载与执行）**、为何先读 `INDEX.md`、硬边界与完成条件。不要把全部阶段规则放进这里。
2. `INDEX.md`：B 的按需加载地图。列出每个阶段模块与交付类型 playbook 的触发条件，并告诉 Harness 只加载当前需要的文件。
3. `modules/`：按阶段拆分的操作模块。每个文件必须有 `Load when:`、`Reads:`、`Produces:` 头；至少包含意图/路由、契约、计划与候选、生产、验证、修补、打包、记忆元层，以及 ORCH 外部编排模块（`15-orchestrate.md`）；模块只写本阶段的事，不要互相复制全文。
4. `playbooks/`：至少覆盖文档、代码、分析/数据、提示词/系统四类交付；每个 playbook 写本类型的结构、证据、检查与常见失败。`prompt-system` playbook 必须要求渐进式模块化，禁止一条完整提示词。
5. `references/paper-methods.md`：覆盖 seed 中 22 篇论文，分开写“可迁移机制”与“不照搬的边界”；不要伪造原文结论。
6. `templates/`：至少包含 `BRIEF.md`、`EVAL.md`、`ORCH_PLAN.json`、`SESSION.md`、`SESSION_RESULT.json`；模板用于 B 运行时写契约、验收与外部会话计划/交接，不要变成空泛清单。
7. `checks/`：至少一个可运行的 `run_checks.py`，用于检查 B 生成的交付包（文件清单、占位、验收项等）并返回退出码；还必须生成 `foundry_run.py` 运行控制器（以 `templates/B_FOUNDRY_RUN.py` 为基线）：`init/candidate/status/gate/verify/stop/selftest`，管理程序化状态与阶段，gate 实际执行检查，自测覆盖负例与变异；以及 `orchestrate.py`（以 `templates/B_ORCHESTRATE.py` 为基线）：`init/next/record/check/status/selftest` 管理 ORCH 外部会话。任务专属的确定性检查在每次运行时另建脚本/测试，不靠模型口头保证。
8. `CASES.md`：覆盖模糊、清晰、对抗/边界三类输入，写输入、预期路由、最低交付物和验收要点。
9. `manifest.json`：列出真实文件、入口、索引、检查与版本；`README.md`：给使用者看的快速开始。

## 3. 具体的加载与继承要求

- B 的常驻入口只应是 `AGENTS.md` + `INDEX.md`；其余文件按触发加载。入口/索引要短到能常驻上下文。
- B 的每个阶段模块与 playbook 都必须有加载条件头；没有触发时不要读 `references/` 或模板。
- B 的阶段模块要体现：一句话入口、零提问默认、最多 3 个问题阈值、LITE/BUILD/FOUNDRY/META 路由、契约与验收测试、证据台账、候选与 Pareto 择优、独立验证、局部修补、预算/停机、人类确认闸门、断点续跑、失败边界和记忆/元层更新。细节按 seed/02 分配到各模块，不要堆到一个文件。
- 把外部核实后的增量也落进 B：默认单写者/共享 BRIEF、上下文压缩与阶段开始时复述、输入预检护栏、错误压缩、有限重试、最小轨迹、显式控制流和 Harness 适配。不要只在 README 里宣称；它们应出现在对应的阶段模块中。
- B 的确定性检查放在脚本：链接、清单、占位、验收项复算、代码测试等能用程序判定的内容，不留给模型“看看是否合理”。
- B 的入口必须声明并驱动**运行机制而非文档模板**：第一步是可观察的运行动作（路由与状态落盘），不是整理文档；明确禁止把本工作区的目录结构仿制成其他交付物的排版模板；META 交付的提示词系统必须有可运行入口/检查与真实运行证据。
- B 的入口、INDEX 与阶段模块必须接入 `checks/foundry_run.py`：BUILD/FOUNDRY/META 用 `init` 建立状态，`gate` 推进阶段，`plan` 记录候选，`verify/package` 的 gate 实际运行任务检查；完成条件是 `stage=done`、`status=done`，并可由外部 `verify --slug` 复核。LITE 直接回答，不强制控制器。
- B 还必须接入 `SOLO/ORCH` 执行模式：入口/INDEX/阶段模块说明何时用 ORCH、如何使用 `checks/orchestrate.py`、如何用独立 verify 会话与 `check --complete`；`run_checks.py` 在 `manifest.execution_mode="ORCH"` 时复验完整编排。不要把 ORCH 写成只有文档没有脚本的设计。
- B 必须自包含；运行时文档不得引用 A 的 `seed/`、本模块或 `AGENTS.md` 的造厂身份。B 的用户文档用 B 自身目录作路径基准（“本目录”、`foundry-run/`、`inputs/` 等），不得出现 `out/prompt-foundry` 这类构建输出路径、构建方/构建者/造厂语境或构建验收报告；B 要能整体搬迁而不改文档。
- 不要生成名为 `PROMPT.md`、`SYSTEM.md` 或类似单一主提示词的替代物；如果必须有一个总览，只做索引/路由，不做完整提示词正文。

## 4. 交接前

把生成的 B 文件清单与未解决风险写进 `work/STATE.md`。如果某一部分尚不完整，先记录并继续可做的部分；不要在上下文里堆着未落盘的草稿。下一阶段加载 `modules/20-verify-repair.md`。
