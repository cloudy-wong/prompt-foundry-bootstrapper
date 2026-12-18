# 15 · 外部编排（ORCH 执行模式）

> Load when: 执行模式判为 `ORCH`，或任务规模/输入量可能撑爆上下文、存在多个可并行工作包、单会话串行执行会明显拖慢效率，或用户明确要求用多个会话/外部编排。子系统/主系统分会话（`MESH`）见 `modules/12-subsystems.md` 与 `mesh/PROTOCOL.md`，两者共用 `checks/orchestrate.py`。
> Reads: `BRIEF.md`、`STATE.md`、`orchestration/plan.json`（如有）、`templates/ORCH_PLAN.json`、`templates/SESSION.md`、`templates/SESSION_RESULT.json`、`checks/orchestrate.py --help`。
> Produces: `orchestration/plan.json`、`orchestration/sessions/<id>.md`、`orchestration/state.json`、`orchestration/results/<id>.json`、`orchestration/runs/<id>.json|jsonl`（auto 启动证据）、`orchestration/launch/<id>.md`、会话交接摘要与集成后的交付包。

## 为什么与什么时候用

ORCH 是**执行模式**，与路由 `LITE/BUILD/FOUNDRY/META` 正交：路由决定质量标准，执行模式决定由几个会话、怎样执行。默认 `SOLO`（当前会话完成）；ORCH 把工作拆成有界工作包，交给**新的顶层会话**执行，主会话只做编排、集成与验收。

**ORCH 与 MESH 的分工**：ORCH 面向一个任务的 ≥2 个 work 工作包 + 独立 verify（本文件）；MESH 面向“主系统 + 已登记子系统/模块/内容会话”的固定架构（12-subsystems，`orchestration/plan.json` 的 `mode=MESH`）。使用 MESH 时，子系统会话 `kind=subsystem` 必须引用 `system/registry.json` 的 `system`/`entry` 并登记 `skills`；主会话不内联子系统。两者都用 `init/next/record/sync/check`，不能同时混用两套计划；需要子系统参与的任务选 MESH，再在 MESH 计划里加会话。

触发（满足任一，且路由通常为 BUILD/FOUNDRY/META）：
- 输入、产物或日志预估接近上下文预算的 60% 以上，或需要通读大量互不依赖的材料；
- 有 ≥2 个可独立验收、可并行的工作包（如多份报告章节、多个模块、多个调研方向）；
- 单会话要串行执行多个长阶段/长命令，改用外部会话能明显缩短墙钟时间；
- 用户明确要求多会话、串联或并行执行。

不触发（避免为小事付编排成本）：
- LITE 或清晰的小型单文件任务；决策高度耦合、无法定义互不重叠的写范围；
- 当前 Harness 无法新开顶层会话且用户不接受手动新开会话（此时回落 SOLO，并在 `STATE.md` 记录原因，不用子代理假装外部编排）。

## 与子代理的区别（硬规则）

- 外部会话是**独立顶层会话**：不复用当前会话上下文、不计入当前会话上下文窗口，各自有任务书、预算、产物与结果记录。能用 Harness 的会话接口/CLI 启动时自动启动；否则生成启动语交用户新开顶层会话（手动模式）。手动模式无法强制计量，必须在 `EVAL.md` 写明。
- 子代理是**当前会话内**的分支，不满足“隔离上下文/独立记账”的目标。ORCH 下不得用会话内子代理或嵌套编排替代外部会话；worker 会话内也**不得再启动外部会话或嵌套子代理**，需要扩容时交回主控制器。
- 只有主会话可写 `STATE.json/STATE.md/BRIEF.md/EVAL.md/manifest.json` 与编排控制文件；worker 只写自己的写范围、结果 JSON，或经 `orchestrate.py record` 由主会话登记。

## 拓扑与拆分

- **serial（串联）**：后一会话依赖前一会话的输出（如调研 → 撰写 → 校验）。前一阶段结果落盘并通过门禁后，再启动下一会话；每段通过磁盘交接，不靠对话记忆。
- **parallel（并行）**：≥2 个 worker 之间无依赖，**写范围必须互不重叠**，可同时启动，完成后由主会话合并/集成。
- **hybrid（混合）**：既有并行分支，又有后续串联阶段（fan-out → fan-in）。
- 至少 2 个 `kind=work` 会话，并至少 1 个 `kind=verify` 会话；verify 依赖所有非 verify 会话，且写范围与非 verify 会话不重叠。需要合并时可由主会话集成，也可增加 `kind=integrate` 会话。
- 任意两个写范围重叠的会话必须有依赖路径（先完成者在前）；并行且写范围重叠的计划会被 `orchestrate.py check` 拒绝。
- 每个 worker 的预算与上下文边界写进任务书：只读其 `inputs` 列出的文件，只写其 `write_scope`；输出摘要写结果 JSON，大日志留在文件里给路径。

## 执行流程

1. **选择与初始化**：在 `modules/00-intent.md` 判定执行模式。选 ORCH 时运行 `python checks/foundry_run.py init --execution-mode ORCH --slug <slug> --route <ROUTE> --goal "..."`（已初始化则用 `foundry_run.py mode --slug <slug> --execution-mode ORCH --reason "..."`）。`STATE.md` 会记录执行模式；把触发理由写进 `BRIEF.md`。
2. **计划阶段**：写 `orchestration/plan.json`（按 `templates/ORCH_PLAN.json`：拓扑、理由、总预算、会话、依赖、输入/输出、写范围、验收、每会话预算）与每个会话的任务书 `orchestration/sessions/<id>.md`（按 `templates/SESSION.md` 填实，不得只有一句“去做 X”）。然后运行 `python checks/orchestrate.py init <run_dir>` 校验并生成 `orchestration/state.json`；`foundry_run.py gate` 再次校验计划。缺任务书、循环依赖、重叠写范围、无 verify 会话都会被拒绝。
3. **生产与交接**：`plan.json` 默认 `"launch": "auto"`。运行 `python checks/orchestrate.py run <run_dir>`：控制器用 `checks/dsh_session.py` 调用 `dsh --profile headless --json`（不传 `--session-id`）为每个 ready 会话新建顶层会话，按拓扑并行启动，校验 session id/顶层会话头、禁用嵌套 agent 工具并执行会话预算，再按 worker 结果自动 `record`。`run` 会写完 `orchestration/runs/<id>.json|jsonl` 并最终调用 `check --complete`。需要手动新开会话时，必须先把 `launch` 显式设为 `manual`，再用 `next` 生成启动语并 `record --launch-evidence`（如手工会话提供了证据）；manual 只能报 `manual-unverified`。worker 把真实命令/退出码、输出路径、问题与下一步写进结果 JSON；主会话只读结果摘要与必要片段，不把全部原始产出读入上下文。
4. **集成**：按依赖完成所有工作会话后，由主会话或 integrate 会话合并最终交付文件（只合并已验收的产物），并更新 `BRIEF.md`/`EVAL.md` 的证据记录。合并后重新运行受影响的确定性检查，不信任 worker 自报。
5. **验证**：启动 verify 外部会话（全新上下文、只读最终交付、独立重跑检查），按 `templates/SESSION_RESULT.json` 记录发现。运行 `python checks/orchestrate.py check <run_dir> --complete`，要求所有会话 `done`、结果与输出存在且校验记录为 0、verify 会话完成；auto 模式还会重新验证每个 done 会话的启动证据（顶层 session 头、无嵌套 agent、预算）；随后执行 `foundry_run.py gate` 进入 package/verify。`run_checks.py` 在 `manifest.execution_mode="ORCH"` 时会自动检查完整编排。

动态增加会话：把新会话追加到 `plan.json`、写成任务书、运行 `python checks/orchestrate.py sync <run_dir>`，再 `next`；不允许删除已完成会话。`orchestrate.py registry` 校验 `system/registry.json` 与技能；`orchestrate.py scaffold` 把会话网格复制给另一个产物系统。
6. **修补与停机**：失败会释放对应会话的重试（`next` 再次给出，每次是**新顶层会话**）；超过每会话 `max_attempts` 标记 `blocked`。达到总预算/会话上限或关键材料缺失时停机，写清已完成/失败/阻塞会话、未验证项与下一步；不通过删改验收项让检查通过。
7. **打包**：交付包 `manifest.json` 写 `"execution_mode": "ORCH"` 与 `"orchestration": "orchestration/plan.json"`，文件清单包含 plan、会话任务书、结果、`orchestration/runs/` 启动证据与集成产物；`EVAL.md` 记录每个会话的 id/类型/串并联关系、启动方式（DSH auto 或 manual 未验证）、真实 session id、实际检查命令与退出码、token/工具计量；manual 必须写明未计量。`STATE.md` 由 `foundry_run.py` 维护；不要手改覆盖。

## 目录与字段

```text
foundry-run/<slug>/
  orchestration/
    plan.json                 # 静态计划（会话、依赖、写范围、预算、拓扑）
    state.json                # orchestrate.py 维护的状态与尝试次数
    sessions/<id>.md          # 自包含任务书（目标/输入/输出/验收/写范围/预算/上下文/停机）
    results/<id>.json         # 每会话结果（status/summary/outputs/checks/issues）
    launch/<id>.md            # next 生成的启动语（自动或手动启动用）
```

`plan.json` 必填：`schema=1`、`mode="ORCH"`、`topology`（serial/parallel/hybrid）、`reason`、`budget.max_sessions`、`sessions[]`；每个会话含 `id`、`kind`（work/integrate/verify）、`title`、`depends_on`、`brief`、`inputs`、`outputs`、`write_scope`、`acceptance`、`budget`（`max_attempts/max_tokens/max_tool_calls/max_seconds`）。路径均在运行目录内、禁止越界；worker 写范围不得包含 `BRIEF.md`、`EVAL.md`、`manifest.json`、`STATE.*` 或 `orchestration/` 控制文件。

## 防错清单

- 不是把所有文件塞进一个会话后“假装并行”；每个会话只拿自己的任务书与输入。
- 不让并行会话写同一文件或同一目录；有依赖就串行，别用最后覆盖来补救。
- 不省略 verify 会话，不让作者会话给自己签字；verify 用新上下文并重跑检查。
- 不用会话内子代理替代外部会话，也不让 worker 继续开外部会话（层级与预算失控）。
- 不把手动模式的未计量写成 0 token 或“已通过预算守卫”；记录限制。
- 不把编排计划/状态写成文档摆设：必须以 `orchestrate.py` 校验、以真实会话结果和 gate 退出码为证据。
- `orchestrate.py run` 以 `checks/dsh_session.py` 新建 DSH 顶层会话并留下可复验证据：真实 session id、持久化会话头 `delegationDepth=0`（非子代理）、无嵌套 agent 工具/DSH 会话命令与预算；`check --complete` 重新验证这些证据。它仍不证明模型语义质量或结果内容真实（由独立验证/任务检查承担）。`launch=manual` 没有这些证据，必须标 `manual-unverified`；不要把结构校验当作隔离证明。
