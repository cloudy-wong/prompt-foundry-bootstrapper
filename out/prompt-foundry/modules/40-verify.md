# 40 · 验证

> Load when: 有成品待检查，或阶段性检查失败；BUILD/FOUNDRY 必经；LITE 做一次轻量核验。
> Reads: `BRIEF.md`（如有）、`EVAL.md`（按 `templates/EVAL.md`，如适用）、`STATE.json`/`STATE.md`（如有）、`checks/foundry_run.py`、`checks/run_checks.py`、ORCH/MESH 时 `checks/orchestrate.py` 与 `orchestration/`、`playbooks/<type>.md` 的检查节（如有）。
> Produces: 阶段 gate 的实际执行结果、机械检查结果、独立验证记录（BUILD/FOUNDRY/META；LITE 仅轻量核验）、ORCH 的验证会话结果与完成校验、质量门 G1–G7 结论、`EVAL.md`（如适用/需要时）、硬/软失败与未验证清单（LITE 可在回答中记录）。

## 先跑阶段 gate（脚本优先）

- 在 verify 阶段运行 `python checks/foundry_run.py gate --slug <slug>`。gate 会**实际调用** `python checks/run_checks.py <run_dir> --run-task-checks`，执行 `manifest.json` 声明的任务检查；退出 0 才进入 package。gate 的命令、任务检查退出码与结果写入 `STATE.json` 和 `runtime.log.jsonl`；模型自述或 `EVAL.md` 的文字不能替代 gate。调试时可单独运行 `run_checks.py`（其默认只校验声明与记录，不执行命令）；`--help` 看用法。
- `run_checks.py` 要求 manifest 声明 `route`（缺失即失败）；它检查元文件、manifest 路径、占位、T 项是否出现在 EVAL 等结构项；非 LITE 路由必须有含“目标 / 当前阶段 / 下一步”（或等价英文标签）的 `STATE.md`，META 还必须有一条声明了存在且非空的**可运行代码** `script`（`.py`/`.sh`/`.mjs` 等，不接受 `.md`/`.txt` 文档）的 `task_checks`。
- 验收编号按 `T1`、`T2`… 原样匹配（区分大小写与补零，`T01`≠`T1`）；BRIEF 与 EVAL 使用同一写法。
- 任务专属检查另建脚本/测试并实际运行：代码测试、数据复算、链接检查、图表与数字一致性、格式校验。确定性内容交给脚本，模型只做语义判断；不得用“我觉得合理”或模型自证代替脚本结果。
- 把任务专属检查登记到交付包 `manifest.json` 的 `task_checks`（字段：`name`、`command`，可选 `script`、`evidence`；非 LITE 交付至少一条，META 还须至少一条可运行代码 `script`）。`gate` 会以 `--run-task-checks` 实际执行全部登记命令（`--task-timeout` 默认 300 秒/条，非 0 退出即失败）；把命令、真实退出码与证据写进 `EVAL.md`（`evidence` 默认等于 `command`，必须出现在 EVAL），且以 gate 的结果为准。
- 脚本要有清晰用法、确定退出码、可理解错误、最少依赖。没运行的检查写“未验证”，不写“通过”。
- 运行控制器的 `--help` 必须可用，`python checks/foundry_run.py selftest` 必须通过并覆盖负例/变异（阶段顺序、缺失产物、任务检查失败、文档冒充 script、篡改后降级、外部 verify）；这是 B 工具链自测，不是任务专属检查。

## ORCH 验证

- 所有工作会话 done 后，先由主会话/集成会话合并最终文件，再启动计划中的 `verify` 外部会话（新的顶层会话、全新上下文，只读最终交付），按 T1… 独立复验并写结果；不把 worker 的自述当验证。
- 运行 `python checks/orchestrate.py check <run_dir> --complete`：要求 plan 合法、所有会话 done、结果与输出存在、检查退出码为 0、verify 会话完成。`manifest.json` 写 `"execution_mode": "ORCH"` 与 `"orchestration": "orchestration/plan.json"`；`run_checks.py` 会自动复验完整编排，并检查 `STATE.md` 记录执行模式。
- 手动模式无法强制计量 token/工具调用/时长：在 `EVAL.md` 如实写明“未计量”，不要写成 0 或“预算守卫已通过”；自动模式记录实际用量/预算结果（若有）。
- auto 模式（`launch=auto`）由 `checks/orchestrate.py run` 留下 `orchestration/runs/<id>.json|jsonl` 证据；`check --complete` 会重新验证 session id、持久化会话头的 `delegationDepth=0`（非子代理）、无嵌套 agent 工具/DSH 会话命令与预算。不能用假证据或未验证的 manual 记录冒充 auto。

## MESH 验证

- 确认 `system/registry.json` 有效（`python checks/orchestrate.py registry` 退出 0），每个子系统/模块/内容会话使用独立顶层会话、任务书与结果；`orchestrate.py check <run_dir> --complete` 退出 0；`manifest.json` 写 `execution_mode=MESH` 与 `orchestration`，`EVAL.md` 记录各会话 id/kind/依赖/启动方式与检查退出码。
- 主会话不内联执行子系统：核对 RW 等子系统的交接文件与 `rw_confirm.py check` / `rw_run.py verify` 结果，而不是在主会话重跑其阶段；未确认、未验证或 pack 缺失不得通过。
- 对 META 产物：按 `playbooks/prompt-system.md` 验证继承的 `mesh/PROTOCOL.md`、`checks/orchestrate.py`、`system/registry.json`、`skills/session-mesh/SKILL.md` 与入口标记；在产物根运行 `registry`、`selftest` 与会话负例，缺注册表/技能/verify 依赖必须失败。
- 继承的会话网格还要包含 `checks/dsh_session.py` 与 `config/dsh/` 覆盖层；在产物根运行 `python checks/dsh_session.py doctor`、`dsh_session.py selftest`，并检查其 auto 模式真的生成顶层会话证据（没有 DSH 环境时只能标 manual-unverified）。
- 继承验证要实际运行并记录（命令、退出码、正反夹具）；只写“已继承”不算通过。

## 检查器负例/变异自测

交付前可运行 `python checks/foundry_run.py selftest`、`python checks/orchestrate.py selftest`（以及 `checks/run_checks.py` 的有效/无效夹具），用负例与变异用例确认控制器、结构检查和编排检查会拒绝缺产物、缺 STATE、伪造 script、重叠写范围、缺 verify 会话等无效输入。自测只证明检查器有效，不替代本次任务的验收证据；输出与退出码记入 `EVAL.md`。

## 运行机制核验（不能只交文档）

- 交付物必须真的存在并可运行/可检查：代码实际运行，数据实际复算，系统类交付实际运行其入口或检查。只有 AGENTS/INDEX/modules 等目录结构、README 或说明文档，没有可运行机制与运行证据 → gate 或独立验证判为硬失败，交 `modules/50-repair.md`。
- META 交付至少有一条可运行的检查或入口，登记在 `manifest.json` 的 `task_checks` 中（含存在且非空的代码 `script`，如 `.py`/`.sh`/`.mjs`），实际运行后把命令与真实退出码写入 `EVAL.md`；不能只交目录结构与模块清单。
- 不要因为“用户说参考某个系统的结构”就把结构仿制当成交付；按 `BRIEF.md` 的验收项验证任务本身的结果。

## 独立验证（不能只有作者自评）

用独立角色、子代理、独立验证器、重新开上下文或外部测试，按 T1… 逐项尝试证伪。没有子代理条件时，至少新开验证视角：只读契约与产物、重新计算或检索关键证据、写出反例与风险。作者自评不算独立验证。关键失败必须为零，或按 `modules/50-repair.md` 修复后复验。

LITE 只做轻量核验（事实边界、可直接使用性），不强制完整 `EVAL` 矩阵或独立验证；若 LITE 发现任务复杂，先升级路由。

## 质量门

- G1 需求覆盖：每条 M 都有产物与证据；
- G2 证据可信：事实、数字、引用可回溯；假设与事实分开；
- G3 独立检查：关键缺陷为零，问题有处置；
- G4 可执行：要求运行/打开/可用的产物已实际检查；
- G5 完整：无占位、空章节、悬空链接、未声明依赖；
- G6 清晰可用：用户能快速找到结果与下一步；
- G7 边界诚实：限制、残余风险、未验证项写清。

## 记录

按 `templates/EVAL.md` 写验收矩阵（T 项 → 产物/位置 → 证据 → 通过/失败/未验证）、独立验证方式与发现、实际命令与退出码、剩余风险。记录 gate 的阶段与退出码；gate 是结构与运行门，不证明语义正确，独立验证仍需完成。失败项交 `modules/50-repair.md`，不悄悄放宽验收标准。验证无收益或负收益时停止堆叠，不把验证次数当质量。
