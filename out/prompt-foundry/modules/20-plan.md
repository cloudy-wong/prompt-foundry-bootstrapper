# 20 · 计划、候选与证据计划

> Load when: BUILD/FOUNDRY/META 在契约后进入实质生产前；需要选择材料、路线或候选时。
> Reads: `BRIEF.md`、路由与执行模式（`modules/00-intent.md`）、匹配的 `playbooks/<type>.md`；ORCH 时加读 `modules/15-orchestrate.md`，MESH 时加读 `modules/12-subsystems.md` 与 `mesh/PROTOCOL.md`；`references/paper-methods.md` 仅在需要方法取舍时读相关条目。
> Produces: 最小拓扑与加载清单、2–3 条候选路线/草稿（BUILD 至少 1 主候选 + 1 可比较替代；用控制器的 `candidate` 命令记录）、证据计划、单写者分工；ORCH/MESH 时另有 `orchestration/plan.json`、会话任务书与 `orchestrate.py init`；plan gate 通过。

## 计划最小化

先选能交付的最小拓扑：直接回答 > 有界流水线 > 独立子任务并行。不要为简单任务启用无界多代理。列出要加载/生成的文件与顺序；不预读无关 playbook、参考或模板。候选与产出以可运行机制和验收证据为中心，不要用更漂亮的文档结构冒充进展。

ORCH 时按 `modules/15-orchestrate.md` 把工作拆成 `work` 会话，确定 `serial`（依赖串联）、`parallel`（无依赖、写范围互斥）或 `hybrid`，再设至少一个依赖全部工作会话的独立 `verify` 会话。计划含每会话输入/输出、写范围、验收、预算与 max_attempts，用 `orchestrate.py init` 校验；plan gate 会复验。主会话仍是集成者，worker 不再嵌套编排。

MESH 时按 `modules/12-subsystems.md` 把主系统与已登记子系统/模块/内容会话分开：`kind=subsystem` 会话必须匹配 `system/registry.json`（`system`/`entry`），固定流程写成 `skills/` 并登记；每会话输入/输出、写范围、验收、预算、上下文与停机齐全，用 `orchestrate.py init` 校验；后续新增会话追加计划并 `sync`。主会话不内联子系统，子系统的阶段细节只由子系统会话加载。

ORCH/MESH 计划还要写 `"launch": "auto"`（默认；由 `orchestrate.py run` 通过 DSH 新建顶层会话）或 `"launch": "manual"`（显式降级，必须写明未验证/未计量）。auto 模式要求 DSH CLI 可用；先在计划阶段用 `python checks/dsh_session.py doctor` 诊断，别把缺失凭据/CLI 的情况伪装成 auto。

## 候选（必须真正不同）

- FOUNDRY：生成 2–3 条不同的论点/结构/算法/受众策略候选；BUILD：至少 1 条主候选 + 1 条可比较替代；META 按 BUILD/FOUNDRY 的预算处理候选；LITE 可跳过。
- 候选必须在关键选择上不同；同一稿的措辞改写不算候选。可从记忆或 playbook 借用模式作为候选框架，但注明来源。
- 先按硬约束淘汰，再按验收测试比较；保留 Pareto 上不可比的优点，必要时合并互补项而不是简单投票。择优理由写进 `EVAL.md`（或交付说明），不手改由控制器生成的 `STATE.md`。
- 候选必须用 `python checks/foundry_run.py candidate --slug <slug> --text "<候选>"` 记录至少 2 条；然后运行 `python checks/foundry_run.py gate --slug <slug>`。plan gate 通过后才进入 produce。

## 证据计划

列出每项关键主张需要什么证据（输入文件、命令、复算、外部来源、明确假设），哪些无法核验要降级为假设或待验证。用“主张 → 来源/命令/时间”的台账格式。所有非 LITE 文件类交付还要规划至少一条可运行的任务专属检查（代码/数据用测试或复算，文档可用链接/格式/内容检查），并在交付包 `manifest.json` 的 `task_checks` 登记；证据不足不得用推理或想象填充事实。

## 单写者与子代理边界

- 默认主线程单写者，拥有最终写入、综合与验收。
- 子代理只做可独立完成的调研、只读审查、独立验证或互不依赖的子产物；必须共享 `BRIEF.md` 的关键上下文与路径约定。
- 不让多个子代理并行写互相依赖的文件；若确需并行生成，主线程合并后重新跑验收与检查。
- 合并前由主线程核对；作者不能是唯一验证者，独立子代理可以承担验证，但最终综合与验收由主线程负责。
- ORCH 下由外部顶层会话按任务书执行；每个会话只写自己的写范围，并行会话写范围不相交；不要用会话内子代理冒充外部会话，也不让 worker 继续嵌套编排。
- MESH 下主系统与每个子系统/模块/内容会话是不同顶层会话；子系统会话不再嵌套，扩容由主会话 `sync` 加会话；同一稳定流程被多个会话复用时提取为技能而不是复制。

## 工具与重试

任务脚本先定接口：`--help`、明确输入输出、确定退出码、最少依赖、短错误。瞬时工具错误可有限重试（默认 ≤2 次并记录原因）；确定性检查失败不靠重试掩盖，交 `modules/50-repair.md`。
