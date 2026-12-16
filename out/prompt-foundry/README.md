# Prompt Foundry

一个自包含、渐进式加载的提示词生产系统：用户给一句话（模糊、清晰或复杂描述），它按路由加载需要的模块，产出经过验证的真实交付物，而不只是一段建议。

## 这是运行机制，不是文档模板

把本目录当作文档组织参考、只仿写一层 `AGENTS.md`/`INDEX.md`/`modules/`，或只交目录说明，都不是使用它。每次请求都会启动一次运行：非 LITE 任务先由 `checks/foundry_run.py` 建立 `STATE.json`/`STATE.md`，再按阶段加载、真实产出，并用 gate 推进；阶段推进和个人自述都不算数。提示词系统（META）的交付也必须是带实际运行证据的可运行机制，不能只有一组文档结构。

## 一句话启动

把工作目录设为**本目录**，给 Harness 发一句话需求即可。例如：

> 把 `inputs/sales.csv` 做成 Q3 复盘，交付 `report.md` 和 3 张图，数字必须能复算。

Harness 会先读 `AGENTS.md` 与 `INDEX.md`；`BUILD/FOUNDRY/META` 还会运行 `python checks/foundry_run.py init ...` 建立程序化状态，再按触发加载阶段模块、交付类型 playbook 与脚本。不需要你手工挑文件或先回答一堆问题。

## 它怎么工作

- **薄入口**：`AGENTS.md` 只写身份、启动方式、硬边界与完成条件。
- **按需加载**：`INDEX.md` 给出路由（LITE / BUILD / FOUNDRY / META）与每个模块、playbook 的触发条件。
- **执行模式**：路由之外可选 `SOLO`（默认，当前会话）或 `ORCH`（外部多会话）。任务规模过大、上下文将满或可并行提速时，ORCH 用新的顶层会话串联/并行执行，计划、任务书、结果与独立验证由 `checks/orchestrate.py` 管理；不是把工作塞回当前会话或用子代理冒充外部会话。
- **契约与验收先行**：文件类任务先写 `foundry-run/<slug>/BRIEF.md` 与验收测试 T1…，再产出。
- **候选与独立验证**：复杂任务保留多条真实不同的候选，按验收项/Pareto 择优，再由独立视角证伪。
- **局部修补与停机**：失败转成短反馈，一次改一处、重跑受影响检查，最多 3 轮；无改善就诚实停机。
- **程序化状态机**：`checks/foundry_run.py` 管理 `intent → contract → plan → produce → verify → package → done` 的阶段、候选与 gate 记录；只有 gate 退出 0 才推进。
- **确定性交给脚本，gate 实际执行**：结构检查用 `checks/run_checks.py`；`verify`/`package` 的 gate 会以 `--run-task-checks` 实际执行 `manifest.json` 中的 `task_checks`，并把命令与退出码写入 `STATE.json` 和 `runtime.log.jsonl`；模型不代替脚本结果。
- **文件即状态**：`foundry-run/<slug>/STATE.json` 与 `STATE.md` 由控制器生成，可断点续跑；非 LITE 交付包缺它不算完成。

## 目录

```text
AGENTS.md          入口（常驻）
INDEX.md           按需加载地图（常驻）
README.md          本文件
CASES.md           模糊/清晰/对抗等行为用例
manifest.json      文件清单与检查命令
LICENSE            MIT 许可证
modules/           9 个阶段模块（含 15-orchestrate.md 外部编排）
playbooks/         document / code / analysis / prompt-system 四类交付
references/        22 篇论文的方法卡与“不照搬”边界
templates/         BRIEF.md、EVAL.md 运行时模板；ORCH_PLAN.json、SESSION.md、SESSION_RESULT.json 编排模板
checks/            foundry_run.py 运行控制器、orchestrate.py 外部编排控制器、run_checks.py 结构检查器
```

## 运行控制器

`BUILD/FOUNDRY/META` 使用 `checks/foundry_run.py`；`LITE` 是直接回答路由，可在回答中保留轻量记录。

```bash
python checks/foundry_run.py init --slug <slug> --route BUILD --goal "<一句话目标>"
python checks/foundry_run.py status --slug <slug>
python checks/foundry_run.py candidate --slug <slug> --text "<候选>"
python checks/foundry_run.py gate --slug <slug>
python checks/foundry_run.py verify --slug <slug>
```

- `init` 建立 `foundry-run/<slug>/STATE.json` 与 `STATE.md`；`plan` 阶段至少记录 2 条不同候选。
- `gate` 校验当前阶段，通过才推进；`verify`/`package` 的 gate 会实际运行任务检查，失败不推进。
- `verify` 是给外部编排器或 CI 的不写状态最终复核：要求 `stage=done`、`status=done`，重新执行结构与任务检查；它会实际执行声明的任务检查，只对可信包使用，不适合先在未知包上执行。
- `stop --slug <slug> --reason "<原因>"` 标记未完成的运行，不把它伪装成完成。
- `selftest` 在临时工作区运行负例与变异测试（阶段顺序、缺失产物、任务检查失败、文档冒充脚本、篡改后降级、外部复核等）。
- `STATE.json` 的 `route`/`execution_mode` 会与 `runtime.log.jsonl` 的 init/mode 记录交叉校验；外部编排器或 CI 可把外部保存的期望值通过 `--expect-route`/`--expect-mode` 传入 `gate`/`verify`，作为工作区之外的信任锚。

## 外部编排模式（ORCH）

ORCH 与路由正交。只有当任务规模/输入量会撑满上下文、存在多个可独立验收的工作包，或单会话串行会明显拖慢时才使用；LITE 和小任务保持 SOLO。

```bash
# 1) 选择 ORCH 启动运行（也可在运行中用 mode 命令切换）
python checks/foundry_run.py init --slug <slug> --route BUILD --goal "<一句话目标>" \
  --execution-mode ORCH --execution-reason "40 份访谈稿约 30 万字，8 个区域报告可并行"

# 2) 写 BRIEF.md、orchestration/plan.json 与会话任务书后初始化编排状态
python checks/orchestrate.py init foundry-run/<slug>

# 3) 取 ready 会话与启动语（写到 orchestration/launch/<id>.md）
python checks/orchestrate.py next foundry-run/<slug>

# 4) 每个会话结束后登记（失败用 failed/blocked；重试会生成新会话）
python checks/orchestrate.py record foundry-run/<slug> \
  --session w1 --status done --result orchestration/results/w1.json

# 5) 全部完成后的独立复核
python checks/orchestrate.py check foundry-run/<slug> --complete
```

要点：

- 计划在 `orchestration/plan.json`（拓扑、依赖、写范围、预算、每会话 `max_attempts`），会话任务书在 `orchestration/sessions/<id>.md`（目标/输入/输出/验收/写范围/预算/上下文/停机），结果在 `orchestration/results/<id>.json`。
- 支持 `serial`（依赖串联）、`parallel`（无依赖且写范围互斥，可同时启动）、`hybrid`；计划必须至少 2 个 `kind=work` 会话与 1 个依赖全部工作会话的独立 `verify` 会话。并行写范围重叠、循环依赖、缺 verify 会话、未完成会话都会被 `orchestrate.py check` / `run_checks.py` 拒绝。
- 启动方式：若 Harness 有新建顶层会话的接口/CLI，按 `next` 输出的 ready 集合自动启动；否则把 `launch/<id>.md` 的启动语交用户在新顶层会话执行（手动模式）。无论哪种，都不要在会话内用子代理代替外部会话；worker 内不再嵌套编排。
- 交付包 `manifest.json` 写 `"execution_mode": "ORCH"` 与 `"orchestration": "orchestration/plan.json"`；`run_checks.py` 会调用 `orchestrate.py check --complete` 复验编排完整性并检查 `STATE.md` 记录执行模式。
- 手动模式无法强制统计 token/工具/时长，必须在 `EVAL.md` 标明“未计量”；自动模式把实际用量/预算结果如实写入。

边界：`orchestrate.py` 校验的是计划、任务书、结果结构与完成条件，不能证明每次会话确实由 Harness 新建为顶层会话、没有嵌套子代理或结果未被伪造；这些需要外部编排器日志、CI 或人工复核。

## 验证结果

一个交付包默认在 `foundry-run/<slug>/`，包含 `BRIEF.md`、成品、`manifest.json`、`EVAL.md`。检查方式：

依赖：Python 3.8+，检查脚本只用标准库，无需安装第三方包。

```bash
python checks/foundry_run.py --help
python checks/foundry_run.py selftest
python checks/orchestrate.py --help
python checks/orchestrate.py selftest
python checks/run_checks.py --help
python checks/run_checks.py foundry-run/<slug>
python checks/foundry_run.py verify --slug <slug>
```

`--help` 打印用法并以 0 退出；`selftest` 验证控制器与检查器的负例/变异行为；检查全部通过以 0 退出，失败以非 0 退出并打印失败项。结构检查之外，任务专属测试/复算在 `EVAL.md` 中记录实际命令与退出码，并由 gate 实际执行。

文件类交付包必须声明 `"route"`（LITE/BUILD/FOUNDRY/META），缺失会被检查器拒绝；非 LITE 还必须包含写明“目标/当前阶段/下一步”（或等价英文标签）的 `STATE.md`，并声明至少一条 `"task_checks"`：每项含 `name`、`command`，可选 `script`（脚本必须存在且非空）与 `evidence`（默认等于 command，必须出现在 `EVAL.md`）；META 交付至少一条 `task_checks` 必须带存在且非空的**可运行代码** `script`（如 `.py`/`.sh`/`.mjs`，不接受 `.md`/`.txt` 等文档），证明交付的是可运行机制而不是文档结构。`run_checks.py` 默认只验证声明、脚本存在与 EVAL 记录，**不执行**这些命令；控制器 gate 会实际执行并把真实退出码写入状态与日志，避免把“声明过”当成“运行过”。若交付包可信且希望单独执行全部登记检查，可显式加参数：

```bash
python checks/run_checks.py foundry-run/<slug> --run-task-checks
```

它会在交付目录执行 `task_checks` 中的命令（默认每条超时 300 秒，可用 `--task-timeout` 调整），非 0 退出则检查失败；结果写入输出的 `task_check_results`。不要对不可信交付包使用该参数。

若 `manifest.execution_mode` 为 `ORCH`，检查器还要求 `orchestration/plan.json`、完整会话结果与验证会话，且 `run_checks.py` 会以 `--complete` 调用 `orchestrate.py`；缺这些或并行写范围冲突都会失败。

若交付包由控制器创建（存在 `STATE.json`），它的 `route` 与 `execution_mode` 必须与 `manifest.json` 一致，不能把非 LITE 交付改标成 LITE 或把 ORCH 降级成 SOLO 来通过检查。ORCH 在 produce/verify/package 阶段必须通过 `orchestrate.py check --complete`。

占位检查约定：忽略围栏代码块与行内代码；明显的说明句（如“例如：TODO 是占位标记”）不判为占位；提到占位词时建议用反引号或放进 `templates/`。`{{...}}` 在 `templates/` 与 `*.template*` 文件中视为合法模板语法。

## 可选：Agent Skills 适配

若目标 Harness 支持 Agent Skills 开放标准，可加一个极薄的 `SKILL.md`，只写 frontmatter 并指向 `INDEX.md`；它不是必需文件，也不替代 `AGENTS.md`，不要把模块正文复制进去。

## 边界

- 不进行外部发布、删除/覆盖重要文件、花费、获取凭据、修改核心规则或使用敏感隐私数据，除非得到明确确认。
- 没有工具/网络时不假装搜索或测试；未核验内容会标“未验证”。
- 不训练模型权重；论文中的潜状态、权重训练与几何计算只作为流程设计的启发，不当作纯文本能力。
- 提示词系统的交付同样遵循渐进式模块化，禁止用一条完整提示词替代系统。

## 许可证

本目录以 MIT 许可证发布；见本目录 [`LICENSE`](./LICENSE)。单独复制或分发本目录时，请保留该文件。
