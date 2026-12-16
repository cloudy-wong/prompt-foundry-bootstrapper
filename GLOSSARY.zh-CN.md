# 术语表

[English](./GLOSSARY.md) · **简体中文**

本表解释仓库文档、生成的 B（Prompt Foundry）以及随附 DSH 示例中反复出现的概念。标有「示例」的术语只属于 [`out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/) 这个交付物，不是 A 或 B 的通用合同。规则细节以对应文档与 [LIMITS.zh-CN.md](./LIMITS.zh-CN.md) 为准。

## 层与角色

- **Harness** — 能读写文件、执行命令并维持模型会话的执行环境。当前实现使用 DSH；A 与 B 本身不绑定具体 Harness，随附示例则面向 DSH。
- **A（本仓库）** — Prompt Foundry Bootstrapper，一个薄入口、渐进式加载的构建工作区。运行一次会生成 B。
- **B（Prompt Foundry）** — A 生成的可复用提示词生产系统，位于 `out/prompt-foundry/`。给它一个请求，它产出真实交付物。
- **C** — B 为某个请求产出的具体交付物，位于 `out/prompt-foundry/foundry-run/<slug>/`，包含契约、成品、清单与验证证据。
- **交付物B（示例中的叫法）** — 随附示例自己的文档把它称为“交付物B”，因为它是那次任务的交付物；按本仓库 A → B → C 的命名，它是一个 C 交付物，不是通用意义上的 Prompt Foundry B。

## 加载、路由与上下文

- **渐进式按需加载（progressive disclosure）** — 常驻入口保持小，只加载当前阶段触发的模块、playbook、参考与模板；不让上下文被无关内容占满。
- **薄入口** — `AGENTS.md` 或 B 的 `INDEX.md` 这类入口只写身份、边界、路由与完成条件，不把所有流程塞进一条提示词。
- **路由（router）** — 根据当前阶段与任务特征决定读取哪些文件的显式地图，例如 `ROUTER.md` 与 B 的 `INDEX.md`。
- **模块与触发条件** — 一段可按需加载的流程说明；文件头部的 `Load when` 等条件规定何时读取它。
- **LITE / BUILD / FOUNDRY / META** — B 的四条路由：直接回答；有验收的常规交付；候选、独立验证与多约束的复杂任务；构建提示词系统本身。
- **Playbook** — 按交付类型划分的指南：document、code、analysis、prompt-system。
- **单写者（single writer）** — 默认由一个主线程负责最终写入、综合与验收；子代理只做可独立完成的调研、只读审查或独立验证。
- **子代理（subagent）** — 在 Harness 会话树中被委派执行任务的代理。B 限制其写权限与数量；示例编排器则禁止会话内子代理，改用独立顶层会话，见下文。
- **SOLO / ORCH** — 与路由正交的执行模式。SOLO 是默认的当前会话运行；ORCH 使用新的顶层会话、显式计划/任务书/结果、互不重叠的写范围与独立 verify 会话。会话内子代理不能替代 ORCH 会话。
- **预检（preflight）** — 开始任务前的快速检查：目标是否清楚、边界是否确认、工具是否可用、有没有不可逆动作。
- **人类确认闸门（human checkpoint）** — 遇到外部发布、删除或覆盖重要文件、花费、凭据或核心规则修改时，暂停并取得明确确认。
- **上下文压缩与最小轨迹** — 保留目标、决策、边界、失败和下一步的简短记录，避免重放全部历史；只在关键时刻留下可检查的记录，不堆叠无界日志。

## 契约、验证与交付

- **`foundry-run/<slug>/`** — B 为一次请求创建的运行目录，默认包含 `BRIEF.md`、成品、`manifest.json`、`EVAL.md`、控制器维护的 `STATE.json`/`STATE.md` 与 `runtime.log.jsonl`；ORCH 运行另含 `orchestration/` 计划、任务书、结果与启动语。
- **`BRIEF.md`** — 任务契约：目标、假设、约束、非目标与验收测试。
- **T-id（验收项）** — 契约中以 `T1`、`T2`… 编号的可判定验收项；检查器会核对它们是否出现在 `EVAL.md` 中。
- **`EVAL.md`** — 验证记录：每条验收项对应的证据，以及实际执行过的命令和退出码。
- **`manifest.json`** — 交付包的机器可读声明，记录路由、文件与 `task_checks`。（仓库根目录还有一个 A 自身的 `manifest.json`，那是造厂套件的清单，不是交付包清单。）
- **`task_checks`** — 交付包声明的任务专属检查，每项含 `name`、`command`，可选 `script` 与 `evidence`；非 LITE 文件类交付至少有一条，META 交付至少有一条带存在、非空的可运行代码 `script`（不能是 `.md`/`.txt` 文档）。B 的 `run_checks.py` 要求声明 route，默认只校验声明与记录，不执行不可信命令；真实执行与退出码由验证流程写入 `EVAL.md`。
- **`STATE.md`** — 文件形式的状态记录：当前阶段、决策、失败与下一步，用于断点续跑。
- **运行控制器（`checks/foundry_run.py`）** — 非 LITE 运行的可执行状态机：`init`、`candidate`、`status`、`gate`、`verify`、`stop`、`selftest`。它维护 `STATE.json`/`STATE.md`；只有 `gate` 通过才推进阶段，verify/package 的 gate 会实际执行声明的任务检查。
- **阶段 gate** — 控制器执行的逐阶段校验。失败会记录错误且不推进；通过 verify/package 的 gate 有真实任务检查执行作为依据，而不是模型自述。
- **外部 `verify`** — 给编排器或 CI 的不写状态最终复核（会实际执行声明的任务检查，只对可信包使用）。它要求 `stage=done`/`status=done`，并重新执行结构与任务检查，而不是相信 `EVAL.md`。
- **`checks/orchestrate.py`** — ORCH 控制器：校验计划/会话任务书，给出 ready 会话与启动语，登记结果，并用 `check --complete` 校验完成状态。
- **确定性检查（deterministic checks）** — 由脚本判定的结构、文件、清单、占位、T-id 覆盖、链接与可复算项；脚本退出码是硬边界。
- **独立验证（independent verification）** — 由作者以外的新上下文、独立角色、子代理或外部测试尝试证伪，逐项对照验收项；作者自评不算独立验证。
- **经校验（verified）** — 在本仓库，指声明的确定性检查与任务检查确实运行并留下证据，不代表内容在语义上必然正确；详见 [LIMITS.zh-CN.md](./LIMITS.zh-CN.md)。
- **候选（candidate）** — 在关键选择上真正不同的方案或草稿，不是同一稿的措辞改写；复杂任务保留 2–3 条。
- **Pareto 择优** — 先按硬约束淘汰，再按验收项比较候选，保留在多个维度上各有优势、互不支配的取舍，必要时合并互补项，而不是只按一个总分或简单投票。
- **局部修补（bounded repair）** — 把失败转成短反馈，一次只改最小位置，重跑受影响检查，最多 3 轮。
- **停机条件** — 达到预算、轮次、无改善或负收益等预设条件时停止，交付既有最强部分并写明缺口。
- **未验证** — 没有实际运行命令、工具或检索结果的结论；不得写成“已通过”，应明确标为假设或待验证。

## 示例编排器的术语

以下术语属于 [`shenzhen-ai-orchestrator`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/README.md)，即随附的 DSH 编排示例。

- **DSH** — DeepSeek Harness；示例目标 Harness。自动模式通过其 headless CLI 启动会话并读取事件流。
- **顶层会话（top-level session）** — 为某个阶段或修复重新启动的独立会话，不继承上一阶段对话；阶段之间只通过磁盘上的 handoff 与报告交接。多智能体由多个独立顶层会话实现，而不是同一会话里的子代理。
- **会话内子代理 / workflow** — 在同一个顶层会话中派生的代理或子流程。它们通常会消耗父会话账本之外的其他会话资源，因此示例在自动模式中一律禁止并实时拦截。
- **Headless** — 不进入交互界面的 DSH 运行方式：通过 CLI 启动，输出 NDJSON 事件流，供自动模式计量与守卫生效。
- **手动模式（manual mode）** — 编排器只生成任务书与启动语，由人新建顶层会话执行，再回到 `gate` 校验；只看得到门禁结果，看不到实时事件流，无法强制 token/工具/子代理限制。
- **自动模式（automatic mode）** — 编排器自己启动 headless 顶层会话、读取事件流、执行守卫、独立重跑阶段门，并在失败时开启有界修复会话；会消耗真实模型用量。
- **成本守卫（cost guard）** — 自动模式下的会话事件级限制机制：累计 token 用量、工具调用次数、墙钟时长，拦截被禁止的会话内子代理/workflow，并用全局会话数与 token 上限阻止继续启动；超限会终止会话并标为 blocked，不自动重试。它是事件级守卫，不是进程隔离，也防不住拥有 shell 与凭据的 worker 绕过编排器；provider 不报告 usage 时 token 计数不准确，手动模式下不生效。详见示例的 `docs/COST_CONTROL.md`。
- **预算（budget）** — 成本守卫执行的具体数值：每次尝试的 token、工具调用与时长上限，以及每次运行的全局会话数与 token 上限，来自示例的 `config/orchestrator.config.json` 与 `orchestration/stages.json`。
- **阶段门（stage gate）** — 每个阶段结束后的独立校验：编排器按配置检查交付文件、写范围快照、验收标准与门禁命令；通过才能进入下一阶段，失败会触发修复或 blocked。
- **修复会话（repair session）** — 阶段门失败后新开的顶层会话，只带压缩过的失败摘要与任务卡；默认最多 2 次（共 3 次尝试）。
- **返工循环** — 最终独立验收失败时触发的一轮 `70 → 80 → 90` 返工；默认只有一轮，耗尽即 blocked。
- **Blocked / unblock** — blocked 表示该阶段或会话因失败、超限或超时而停止自动推进；排查环境或任务合同后，用 `unblock` 清除阻断再重试，而不是盲目提高限额。
- **写范围与快照门禁** — 每个阶段声明允许改动的路径；门禁通过前后文件快照检查越权写入。它能发现越界，但不是实时防篡改。
- **并行组（parallel group）** — 可被 `--jobs N` 同时调度的阶段分组；只有同一组且写范围互不相交的阶段会并行，默认串行。
- **阶段 DAG** — 阶段与依赖关系的有向无环图，定义执行顺序、并行组、门禁与预算；配置在示例的 `orchestration/stages.json`。
- **Provider 预设** — 选择自动模式使用哪家模型服务与凭据的配置层，例如 `opencode-go` 预设会复用 DSH 已保存的凭据而不把密钥写进配置。
- **NDJSON 事件流** — headless DSH 逐步输出的 JSON 行；成本守卫与 token 统计读取的就是这些事件。
