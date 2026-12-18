# 12 · 子系统分会话与技能

> Load when: 本次运行需要已登记的子系统（项目开发类请求的 RW、提示词演化优化的 Recursive Evolver）、要把长任务按模块/内容拆成多个会话、要新增子系统或技能，或执行模式选 `MESH` 时。
> Reads: `system/registry.json`、`mesh/PROTOCOL.md`、`skills/session-mesh/SKILL.md`、`modules/05-requirements-workshop.md`（RW 触发时）、`modules/16-evolution.md`（演化优化触发时）、`modules/15-orchestrate.md`（需要 ORCH 时）。
> Produces: MESH 的 `orchestration/plan.json`、会话任务书/结果/状态；子系统交接产物；必要的 registry/skill 更新；`BRIEF.md` 中的子系统会话记录。

## 硬规则

- **主系统与每个子系统使用不同的顶层会话**。主会话（当前会话）只做路由、契约、计划、集成与验收；子系统在自己的新顶层会话里读自己的入口并执行。
- **不用内联执行代替子系统会话**。触发子系统（项目开发类请求必须走 RW）时，执行模式选 `MESH`；主会话不加载 RW 的阶段模块、不替 RW 跑 `rw_run.py`/`rw_confirm.py`，只读它交回的文件。没有新建顶层会话的能力时，生成启动语交用户在新顶层会话执行（手动模式，如实记录未计量）；不得用会话内子代理或主会话内联冒充。
- **主会话只读交接产物**。按 `system/registry.json` 的 `handoff_in`/`handoff_out` 取文件；读 `requirements-pack.json`、`RW_REPORT.md`、确认记录与 `rw_confirm.py check` 结果，不读 RW 全部阶段模块。
- **会话按子系统、模块、内容或阶段组织**。一个会话一个可判定目标；同子系统跨阶段、多模块或内容分片时增加会话，并在计划里写清依赖与互不重叠的写范围。
- **可以增加会话，不可以删改历史**。把新会话追加到 `plan.json`，写任务书后运行 `python checks/orchestrate.py sync <run_dir>`；不删除已完成会话、不改写已有结果。
- **固定部分变成技能**。稳定流程/查表/命令清单提取到 `skills/<id>/SKILL.md`（frontmatter 含 `name`、`description`），登记到 `system/registry.json` 的 `skills`，任务书“技能”一节只写路径；技能要薄，确定性判断仍交给脚本。不要复制技能正文到任务书或入口。
- **禁止嵌套**。每个会话是新顶层会话；会话内不得启动外部会话或子代理。需要扩容时在结果 `issues` 里写原因，由主会话 `sync` 加会话。
- **优先让 DSH 自己新建顶层会话**。`plan.json` 默认 `"launch": "auto"`；运行 `python checks/orchestrate.py run <run_dir>` 会通过 `checks/dsh_session.py` 调用 `dsh --profile headless --json`（不传 `--session-id`）启动就绪会话，记录真实 `sessionId`、token/工具计数与持久化会话头（`delegationDepth=0`、无子代理来源）证据。`next`+用户手动新开会话是显式降级，必须在计划写 `"launch": "manual"`，检查只报 `manual-unverified`，不能声称已验证。
- **上下文纪律**。上下文接近预算上限、已经压缩过一次、或一个会话要串行多个长阶段时，拆成新会话，不反复压缩；大日志留文件给路径。

## 流程

1. 在 `foundry_run init` 时选 `--execution-mode MESH`（已建运行可用 `foundry_run mode --execution-mode MESH --reason "..."`）。路由仍按 `INDEX.md` 判定。
2. 读 `system/registry.json`，确认要用的子系统与技能。正式运行前 `python checks/orchestrate.py registry` 退出 0。
3. 写 `foundry-run/<slug>/orchestration/plan.json`（按 `templates/SESSION_PLAN.json`：`mode=MESH`、`main`、`reason`、`sessions`）与每份任务书（按 `templates/SESSION.md`，子系统会话含 `system`、`entry`、`skills`、`path_base`）。子系统输出在系统根下的（如 RW 的 `requirements-workshop/output/rw-<slug>/`）用 `"path_base": "root"`，输入/输出/写范围都按系统根写。
4. `python checks/orchestrate.py init <run_dir>` 校验计划与任务书；然后运行 `python checks/orchestrate.py run <run_dir>`（auto，推荐，DSH 新顶层会话）或 `next`（manual，显式降级）。auto 模式会并行启动就绪会话，按结果调用 `record` 并写入 `orchestration/runs/<id>.json`（证据）与 `.jsonl`（原始流）。DSH CLI/凭据不可用时先运行 `python checks/dsh_session.py doctor` 诊断；不要假称 auto。RW 会话须交回 `requirements-pack.json`、`RW_REPORT.md`、阶段确认记录与最终 `CONFIRMATION.json`，并在结果 `checks` 记录实际运行的 `rw_confirm.py check` 与 `rw_run.py verify` 退出码。worker 自动启动时工作区 AGENTS 指令被覆盖层关闭，任务书是唯一权威；不得在 worker 内再启动 DSH 会话或子代理（覆盖层也禁用嵌套 agent 工具）。
5. 主会话把子系统交接摘要并入 `BRIEF.md`（RW 门禁、产物路径、确认状态），再按 `modules/20-plan.md` 起后续生产会话或在本会话继续集成。读子系统产物时只读交接文件与必要片段。
6. 交付前 `python checks/orchestrate.py check <run_dir> --complete` 退出 0（auto 会重新验证每个 done 会话的 launch evidence：session id、`delegationDepth=0`、无子代理工具/嵌套会话、预算）；`manifest.json` 写 `"execution_mode": "MESH"` 与 `"orchestration": "orchestration/plan.json"`，`EVAL.md` 记录每个会话的 id/kind/依赖、启动方式（DSH auto/手动未验证）、session id、检查命令与退出码。`checks/run_checks.py` 与 `foundry_run.py` 会复验；控制器校验会话来源与工具调用，但仍不验证语义质量，独立验证仍需做。

## RW 子系统（项目开发类请求）

- 触发后先保存原始请求到 `foundry-run/<slug>/requirements/request.md`（输入副本），再建立 RW 子系统会话（`kind=subsystem`、`system=requirements-workshop`、`entry=requirements-workshop/AGENTS.md`）。任务书要求该会话按 `requirements-workshop/AGENTS.md` 与 `INDEX.md` 自行完成预检/审计/确认/gate/verify；主会话只读其 `handoff_out`。
- 子系统会话输出位置保持 `requirements-workshop/output/rw-<slug>/`（`path_base=root`），不写到 `foundry-run/<slug>/requirements/` 作为输出。
- 主会话在 `BRIEF.md` 记录 `RW 门禁：PASS|SKIPPED`、产物路径与 `CONFIRMATION.json` 的用户确认状态；未取得有效确认（`rw_confirm.py check` 非 0 或 pack 缺失）不得进入后续生产。详细门禁口径见 `modules/05-requirements-workshop.md`；该模块只用于主会话核对交接，不要求在 main 会话执行 RW 阶段步骤。
- 用户要求修改或需求变化后，旧确认失效；按 RW 子系统会话重新确认，主会话不代签。

## Recursive Evolver 子系统（提示词演化优化）

- 触发：用户要用 RMP-RE/判据驱动方式优化提示词或工作流，且交付物可按 `output-spec.json` 机械检查；见 `modules/16-evolution.md`。
- 会话：`kind=subsystem`、`system=recursive-evolver`、`entry=recursive-evolver/AGENTS.md`，`path_base=run`，写范围 `evolution/`（工作区 `foundry-run/<slug>/evolution/`），技能引用 `skills/recursive-evolution/SKILL.md`。
- 交接：子系统自己完成契约/判据冻结、P0 确认、迭代、`verify` 与归档；主会话只读 `evolution/archive/REPORT.md`、`prompt.json`、`history.md` 与 `verify` 结果，不加载其阶段模块、不代签判据/P0 确认。
- 主系统在 `manifest.json` 写 `"evolution": "evolution"`，`checks/run_checks.py` 会调用子系统 `verify` 复验；未通过不得把演化结果当最终交付。

## 产出检查

- 使用了子系统但执行模式不是 MESH、或 plan 中没有对应 `kind=subsystem` 会话 → 未完成；主会话不得自己执行子系统步骤。
- 每个会话都有任务书、结果、实际存在的输出与非 0 之前的检查记录；并发写范围不重叠。
- 固定流程复用 ≥2 次却仍复制在任务书/入口里 → 提取为技能并登记。
- 交付包有 `execution_mode: MESH`、`orchestration` 路径与完整 `orchestration/`；`orchestrate.py check --complete` 通过。
