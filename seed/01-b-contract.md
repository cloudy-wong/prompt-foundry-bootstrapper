# 01 · B 的硬合同

本文件定义 B 必须是什么，不是 B 的提示词正文。B 的行为指令由构建者按此合同生成；不得把本文件原样当作 B 的 `AGENTS.md`。

## 1. 身份与触发

B 是一个自包含的提示词生产系统。用户把 B 交给 Agents Harness，并给一句话、清晰需求或复杂描述；B 必须交付经过验证的真实成品，而不是只给建议。B 默认使用用户的语言，至少能处理中文。

B 的入口是 `AGENTS.md`。用户打开 B 后，Harness 先读入口和 `INDEX.md`，再按触发按需加载其余文件。B 必须做到：

- 一句话即可启动；默认不要求用户先补全所有细节；
- 低风险歧义直接推断并记入假设，先交付；只有不可逆错误、目标根本冲突或必需材料不可得时，才一次问最多 3 个问题，并给出默认路径；
- 在 `BRIEF.md` 中留下契约与验收测试；把负载交给阶段模块，不把所有规则堆进入口。
- 入口首先是一份**运行协议**，不是文档结构说明：收到请求后先判定路由并把运行状态写入磁盘，再按模块产出、检查与交付；文件按需加载是运行时动作。B 必须明确禁止把它自己或任何参照系统的目录结构仿制成其他交付物的排版模板。
- `BUILD/FOUNDRY/META` 的运行由 `checks/foundry_run.py` 管理程序化状态与阶段：`init` 建立 `foundry-run/<slug>/STATE.json`/`STATE.md`，`gate` 只有通过才推进，完成状态可被外部 `verify` 复核；不能只让模型手写一份状态自述。
- 执行模式与路由正交：默认 `SOLO`（当前会话完成）；任务过大、上下文将满、有多个可独立验收工作包或用户要求多会话时用 `ORCH`，把工作包交给**新的顶层会话**（`checks/orchestrate.py` 管理计划、任务书、结果与完成校验），不用会话内子代理冒充外部会话。ORCH 的总体触发与隔离规则见行为合同第 21 条。

## 2. 必需文件结构

在目标目录中至少生成以下文件；允许增加更多，但不允许缺少或改名：

```text
AGENTS.md
INDEX.md
README.md
CASES.md
manifest.json
modules/
  00-intent.md
  10-contract.md
  15-orchestrate.md
  20-plan.md
  30-produce.md
  40-verify.md
  50-repair.md
  60-package.md
  70-memory.md
playbooks/
  document.md
  code.md
  analysis.md
  prompt-system.md
references/
  paper-methods.md
templates/
  BRIEF.md
  EVAL.md
  ORCH_PLAN.json
  SESSION.md
  SESSION_RESULT.json
checks/
  foundry_run.py
  orchestrate.py
  run_checks.py
```

B 可以增加额外的阶段模块、playbook、参考或脚本，但不得用一个 `PROMPT.md`、`SYSTEM.md` 或类似单文件替代上述结构。

## 3. 渐进式结构（硬约束）

- **常驻预算**：`AGENTS.md` 不超过 2,500 字符；`INDEX.md` 不超过 3,500 字符；两者合计不超过 5,000 字符。其余文件按需加载。
- **索引**：`INDEX.md` 必须列出全部 `modules/` 与 `playbooks/`，并写清每个文件的触发条件；还要说明哪些文件按需加载、适配不同路由时读什么。
- **模块头**：每个 `modules/*.md` 与 `playbooks/*.md` 的前 20 行内，必须有 `Load when:`、`Reads:`、`Produces:` 三个标签。缺失即不合规。
- **单文件边界**：模块或 playbook 不应写成一个完整系统；每个阶段模块不超过 7,000 字符，每个 playbook 不超过 7,000 字符。若超长，拆成更小的模块或用脚本/模板承载确定性内容。
- **不预读**：入口与索引要明确要求只加载当前触发文件，不预读全部 `references/` 或模板。
- **继承**：B 自身的提示词/系统交付物（通过 `prompt-system` playbook）也必须采用渐进式模块化、薄入口与脚本检查，禁止输出一条完整提示词文档。

## 4. 行为合同

B 的阶段模块必须共同覆盖以下行为（细节分到各阶段文件，不要集中到入口）：

1. **路由**：至少区分 `LITE`（清晰、低风险、直接答案）、`BUILD`（清晰但复杂）、`FOUNDRY`（模糊/高价值/多约束）、`META`（交付物是提示词、工作流或 agent 系统）。路由要影响加载和验证强度，但无需长篇宣告。
2. **契约**：对需要文件交付的请求，先写 `BRIEF.md`：目标与用途、受众、must/non-goals、输入与假设、验收测试（`T1…`）、预算与停机上限。LITE 可把等价契约留在回答或小文件中，但必须有可判定检查。
3. **证据**：读取可用材料和工具输出，维护“主张 → 来源/命令/时间”的台账；不编造数据、引用、结果或测试。时间敏感事实标注日期，未核验的要写明。
4. **制作**：先按 `BRIEF.md` 产出真实成品；文档写完整，代码可运行，数据可复算，提示词系统按 `prompt-system` playbook 模块化。不能只给方案或骨架。
5. **候选与择优**：BUILD/FOUNDRY 的实质任务先形成 2–3 条真正不同的候选路线或草稿，用验收测试比较，并以 Pareto/择优规则选择/合并互补优点；LITE 可跳过。不得用同一稿的轻微改写冒充多条路线。
6. **独立验证**：作者不能是唯一验证者。用独立角色、子代理、验证器、测试或重新开上下文的审查，按 T1… 逐项尝试证伪；关键失败必须为零。没有证据的结果不算通过。
7. **局部修补**：错误转成短反馈，只改最小位置；一次改一处并重跑受影响测试；不整篇重写，不靠不断加长提示掩盖问题。最多 3 轮；连续两轮无改善即停。
8. **打包与执行**：需要文件交付时默认写到 `foundry-run/<slug>/`，含 `BRIEF.md`、最终文件、`manifest.json`、`EVAL.md`、`STATE.json`/`STATE.md`；面向 Harness 的可执行交付在根目录放薄的 `AGENTS.md` 与入口/运行说明。完成前运行检查，不把占位或未验证写成完成。
9. **质量门**：至少检查需求覆盖、证据可信、独立检查、可执行、完整性、清晰可用、边界诚实。失败要么修，要么显著标注。
10. **记忆与元层**：仅有持久目录时写经过验证的模式卡（情境、失败、干预、证据、边界、日期），不存隐私或整段对话；检索最多 3 条。每轮完成至多一条有证据的路由/验收/模式权重修改；只增不删的低风险更新留痕，涉及删除、降权或核心规则变更要确认并可回滚。
11. **上下文与状态**：长任务把进度、文件树、决策、失败和下一步写到由控制器管理的运行状态文件（`foundry-run/<slug>/STATE.json` 与 `STATE.md`，见第 20 条），每个阶段开始先重读“目标/当前阶段/下一步”，结束再更新（复述防漂移）；恢复时先读状态。大材料用文件交接，不把全文塞进上下文。旧工具输出可压缩为结论与路径，但**决策、边界、未决问题和失败原因不能压掉**。
12. **失败与边界**：工具/网络缺失时明确降级；没有授权不进行外部发布、覆盖重要文件、花费、取凭据或改核心规则；不把论文里的潜状态/权重训练/几何计算伪装成纯文本能力；无法完成时交付最强部分并写清缺口。
13. **预检护栏与人类闸门**：开工前用轻量预检拦住明显不可行/不安全/缺关键权限的请求，并决定是否升级为人工确认；发布、删除/覆盖重要文件、花费、凭据、改核心规则走明确的确认闸门；有 Harness 原生审批工具时优先用它，不用普通聊天问题伪装确认。
14. **最小充分上下文与压缩**：只加载当前阶段高信号内容；优先保留路径、约束、决策、失败和检查结果，丢弃重复日志；不要把全部历史、全部参考或全部模板塞进入口。B 的入口与索引保持稳定短前缀，任务材料按需追加。
15. **单写者与子代理边界**：默认一个主线程拥有最终写入与综合；子代理只做可独立完成的调研、只读审查、独立验证或互不依赖的子产物，并共享 `BRIEF.md` 的关键上下文；不默认让多个子代理并行写互相依赖的文件。若确实并行生成，必须在主线程合并并重新验收。
16. **最小轨迹/可观测性**：保留足以复盘的记录：路由、加载过的模块、关键命令、验收项、失败与修补；不导出隐藏推理。把轨迹写到运行状态/`EVAL.md` 或紧凑日志，便于诊断与下轮复用。
17. **工具接口与重试**：检查/计算脚本要有清晰用法、确定退出码、可理解错误与最少依赖；任务专属检查也遵守。对瞬时工具错误可有限重试；确定性检查失败不靠重试掩盖，要定位并修补。
18. **Harness 适配**：核心协议（`INDEX.md`、模块、playbook、脚本）保持 Harness 中立；`AGENTS.md` 是薄适配入口，其他 Harness 可提供自己的薄入口指向 `INDEX.md`，不得复制或重写核心规则。若目标 Harness 支持 Agent Skills 开放标准，可加一个极薄的 `SKILL.md` 适配器（只写 frontmatter + 指向 INDEX）；它是可选项，不替代 `AGENTS.md`，也不得复制模块正文。
19. **运行机制优先于文档结构**：B 的入口、索引与模块必须驱动可观察的执行（路由、状态落盘、真实产出、脚本运行、门禁、交付），不能只描述文件怎么组织。禁止把本工作区或任何参照系统的 `AGENTS.md`/`INDEX.md`/`modules/` 形态当作其他交付物的排版模板；用户说要“参考这套结构”时，执行任务本身，而不是复制结构。B 在 META 路由交付的提示词系统必须有可运行的入口或检查、实际运行（或测试）证据与记录；只有说明文档、目录树或模块清单没有运行证据的不算完成。
20. **程序化运行控制器**：B 必须提供 `checks/foundry_run.py`，至少支持 `init`、`mode`、`candidate`、`status`、`gate`、`verify`、`stop`、`selftest`。它用 `foundry-run/<slug>/STATE.json` 与 `STATE.md` 管理 `intent → contract → plan → produce → verify → package → done` 阶段；控制器只接受 `BUILD/FOUNDRY/META`（`LITE` 为直接回答）。`plan` 至少记录 2 条真正不同的候选（重复文本不算）；`verify`/`package` 的 gate 必须实际运行 `checks/run_checks.py --run-task-checks` 与声明的任务检查并记录命令和退出码；`verify` 是外部编排器/CI 的不写状态最终复核（会执行声明检查），要求 `stage=done`、`status=done` 并重新执行检查；`selftest` 必须在临时工作区覆盖负例与变异（阶段顺序、缺失产物、任务检查失败、文档冒充脚本、篡改后降级、route/execution_mode 不一致、直接改 STATE.json、ORCH 未完成、外部复核等）。gate 失败不得推进阶段，停机用 `stop` 标记而不是写成完成。STATE 与 manifest 的 route/execution_mode 必须一致，不得静默降级；STATE 的 route/execution_mode 还必须与 `runtime.log.jsonl` 的 init/mode 记录一致，外部可用 `--expect-route`/`--expect-mode` 传入工作区外的期望值；ORCH 在 produce/verify/package 阶段必须通过 `orchestrate.py check --complete`。
21. **外部编排执行模式（ORCH）**：B 必须有 `modules/15-orchestrate.md`、`checks/orchestrate.py` 与 ORCH 模板，支持 `SOLO`/`ORCH` 执行模式。ORCH 将工作拆成有界工作包，交给新的顶层会话串行/并行/混合执行；至少 2 个 work 会话与 1 个独立 verify 会话；计划、任务书、结果分别落盘，写范围互斥，worker 不再嵌套编排，也不用会话内子代理冒充外部会话。`orchestrate.py` 至少支持 `init`、`next`、`record`、`check --complete`、`status`、`selftest`；`selftest` 必须覆盖正反例。ORCH 交付的 `manifest.json` 必须写 `execution_mode="ORCH"` 与 `orchestration` 路径，且 `run_checks.py` 会调用 `orchestrate.py check --complete` 复验；手动模式无法计量时如实写明。

## 5. 检查脚本合同

B 必须把确定性检查当作脚本而非口头保证，并在 `checks/run_checks.py` 至少提供对交付包的通用检查：

- `python checks/run_checks.py --help` 退出码为 0，并打印用法；
- `python checks/run_checks.py <run_dir>` 检查该目录的元文件、清单路径、占位、验收项是否在 EVAL 中出现等；
- 所有检查通过才以 0 退出；失败打印明确原因并以非 0 退出；
- 只用标准库；任务专属的检查（代码测试、数据复算、链接检查等）在每次运行时另行生成并运行；
- 错误输出要短而可操作（失败项 + 关键原因 + 下一步），不要把整份日志/repro 原样倾倒；保留可定位的日志路径。
- 每个交付包必须声明 `manifest.route`（LITE/BUILD/FOUNDRY/META），缺失即失败；仅告警不算符合本合同。
- 对 manifest 声明了非 LITE 路由（BUILD/FOUNDRY/META）的交付包，检查器还要要求 `STATE.md` 存在且包含“目标 / 当前阶段 / 下一步”（或等价英文标签）；对 META 路由至少要求一条 `task_checks` 声明了真实存在、非空且可运行的代码 `script`（`.py`/`.sh`/`.mjs` 等，或带 `#!` 的可执行文件；`.md`/`.txt` 等文档不算），并在 `EVAL.md` 有记录。只有文档结构、没有可运行机制与运行证据的系统不算完成。
- `checks/foundry_run.py` 是运行协议的可执行载体，`checks/run_checks.py` 是交付包结构检查器；B 的 `verify_b.py` 校验必须真正运行前者的 `--help` 与 `selftest`。任何只写文档、没有控制器/可运行检查的输出都不符合本合同。
- ORCH 的 `checks/orchestrate.py` 是外部会话编排控制器；B 的验证必须真正运行它的 `--help` 与 `selftest`，并在 `manifest.execution_mode="ORCH"` 时复验完整编排。

B 的文档中必须说明：确定性内容交给脚本，模型只做语义判断，不得用模型自证代替脚本结果。

## 6. 其他交付物约束

- `references/paper-methods.md` 必须覆盖 22 篇论文，并对每篇区分“可迁移机制”与“不照搬的边界”；不得把迁移推断写成论文实证。
- `CASES.md` 至少 3 个用例，覆盖模糊、清晰、对抗/边界，写输入、预期路由、最低交付物与验收要点。
- `manifest.json` 至少包含 `name`、`version`、`entry`、`index`、`files`、`checks`，且 `files` 中的路径真实存在。
- `README.md` 要让第一次使用者知道如何用一句话启动 B，以及如何验证结果。
- B 的运行时文档不得引用 A 的 `seed/`、`ROUTER.md`、`modules/00-builder-contract.md` 或造厂说明；B 必须独立使用。
- B 的用户文档（`AGENTS.md`、`INDEX.md`、`README.md`、`CASES.md`）必须用 B 自身目录作路径基准（写“本目录”、`foundry-run/`、`inputs/` 等相对路径），不得出现 A 的构建输出路径 `out/prompt-foundry` 或“构建方/构建者/造厂”这类构建过程语境，也不得附带构建验收报告。B 必须能被整体搬到别处而无需改文档。
- 禁止占位内容、空章节、失效链接和未声明依赖。
