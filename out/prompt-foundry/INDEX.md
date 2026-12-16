# INDEX · 按需加载地图

常驻只有 `AGENTS.md` 与本文件。按“阶段 × 交付类型”只加载所需文件，不预读全部；模块前 20 行的 `Load when:` 是触发条件。

## 路由

| 路由 | 触发 | 最少加载 |
|---|---|---|
| `LITE` | 清晰、低风险、直接答案 | 00-intent → 30-produce；按需 10-contract、40-verify、60-package；纯回答不加载 playbook |
| `BUILD` | 清晰但复杂、要真实文件成品 | 00 → 10 → 20 → 30 → 40 → 60；失败才 50 |
| `FOUNDRY` | 模糊、高价值、多约束、多交付 | BUILD + 20 的 2–3 条候选 + 40 的强化独立验证 |
| `META` | 交付物是提示词、工作流、agent 系统 | BUILD/FOUNDRY + `playbooks/prompt-system.md` |

LITE 发现复杂即升级 BUILD/FOUNDRY。

## 执行模式（与路由正交）

`SOLO` 默认；任务过大、上下文将满、≥2 个独立工作包或串行拖慢时用 `ORCH`：`init` 加 `--execution-mode ORCH`（或 `mode`），读 `modules/15-orchestrate.md`，由 `checks/orchestrate.py` 管理外部顶层会话（串联/并行，不用子代理冒充）。`manifest.execution_mode="ORCH"` 由 `run_checks.py` 复验。

## 阶段模块

| 文件 | 何时加载 | 产出 |
|---|---|---|
| `modules/00-intent.md` | 每次接到请求；或断点续跑 | 路由/执行模式、slug、状态、预检结论 |
| `modules/10-contract.md` | 需要文件交付、多步任务、可判定验收、不可逆动作 | `BRIEF.md`、T1…、预算/停机、确认闸门 |
| `modules/15-orchestrate.md` | ORCH：拆分与多会话编排 | 计划、任务书、结果、集成 |
| `modules/20-plan.md` | BUILD/FOUNDRY/META 契约后的计划 | 最小拓扑、候选、证据计划、单写者分工 |
| `modules/30-produce.md` | 契约/计划就绪，产出真实成品时 | 成品、证据台账、状态更新 |
| `modules/40-verify.md` | 有成品待检查；BUILD/FOUNDRY 必经 | 脚本结果、独立验证、G1–G7、`EVAL.md` |
| `modules/50-repair.md` | 有失败项或回归；最多 3 轮 | 局部修改、重跑结果、停机缺口 |
| `modules/60-package.md` | 验证通过或已停机，准备交付 | 交付包、manifest、交付说明 |
| `modules/70-memory.md` | 运行结束且工作区根存在 `memory/` | 模式卡、可选元层提案 |

## 交付类型 playbook（只加载匹配的一个，必要时两个）

| 文件 | 何时加载 |
|---|---|
| `playbooks/document.md` | 报告、方案、邮件、提案等文本成品 |
| `playbooks/code.md` | 脚本、程序、工具、可运行配置 |
| `playbooks/analysis.md` | 数据复盘、计算、图表、调研分析 |
| `playbooks/prompt-system.md` | 提示词/工作流/agent 系统；禁止单条完整提示词 |

LITE 纯回答不加载 playbook；需要文件或系统交付时再加载匹配的一个。

## 按需资源

| 文件 | 何时 |
|---|---|
| `checks/foundry_run.py` | BUILD/FOUNDRY/META 开始与阶段边界；`init`/`gate`/`verify`/`selftest` |
| `checks/orchestrate.py` | ORCH：`init/next/record/check` 与 ORCH 模板 |
| `checks/run_checks.py` | 交付前结构/ORCH 检查；`--help` |
| `references/paper-methods.md` | 需要选择方法或核对“不照搬”边界时，只读相关条目 |
| `templates/BRIEF.md`、`templates/EVAL.md` | 写契约/验收时 |
| `CASES.md`、`README.md` | 预期行为 / 启动与验证 |

## 加载与状态规则

- 先判路由与模式，只加载最少文件。
- 非 LITE 状态由 `checks/foundry_run.py` 管理：先 `init`，按阶段执行并用 `gate` 推进；不手写 `STATE.json`。
- 阶段推进以 `gate` 退出码为准，不以“文档写完”或模型自述为准；`verify` 在会话外复核完成的运行。
- 读到的模块是运行步骤：按 `Produces` 落盘；本目录结构不是其他任务的排版模板。
- 文件交接：大输入与长日志用路径/片段，不整段塞进上下文。
- 每阶段重读 `STATE.md` 的目标/当前阶段/下一步，结束更新；压缩保留决策、边界、失败与未决问题。
- 所有确定性检查交给脚本；模型只做语义判断，不代替脚本结果。
- 交付包默认在 `foundry-run/<slug>/`：`BRIEF.md`、成品、`manifest.json`、`EVAL.md`、`STATE.md`；ORCH 另含 `orchestration/` 计划、任务书与结果。

## `foundry-run/` 组织规则

- `foundry-run/` 是本地运行产物区，内容不随版本库同步（仓库只保留目录占位 `.gitkeep`）；不要把运行产物写到其他源码目录。
- 一次运行独占一个 `foundry-run/<slug>/` 子目录；`<slug>` 只用小写字母、数字和连字符，能概括任务，不复用或覆盖其他运行的目录。
- 运行目录顶层只放入口与核心交付文件（`BRIEF.md`、`EVAL.md`、`manifest.json`、`STATE.json`、`STATE.md`、`runtime.log.jsonl` 等）和按用途命名的子目录（如 `checks/`、`evidence/`、`orchestration/`、`templates/`、`seed/`）；脚本、测试、证据、素材、草稿分别归入对应子目录，不用 `new/`、`temp/`、`final2/` 这类含义不明的名称。
- 除占位文件 `.gitkeep` 外，`foundry-run/` 顶层只允许子目录，不直接散落文件；完成前清理临时文件与缓存，不把大体积中间产物留在交付目录。
