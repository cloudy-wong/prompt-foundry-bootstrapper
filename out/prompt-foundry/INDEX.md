# INDEX · 按需加载地图

常驻上下文只有 `AGENTS.md` 与本文件。按“当前阶段 × 交付类型”只加载需要的文件，不要预读全部；每个模块/playbook 前 20 行的 `Load when:` 是加载触发条件。

## 路由

| 路由 | 触发 | 最少加载 |
|---|---|---|
| `LITE` | 清晰、低风险、直接答案 | 00-intent → 30-produce；按需加 10-contract（契约/可判定验收/不可逆动作）、40-verify（轻量核验）、60-package（文件交付）；纯回答不加载 playbook |
| `BUILD` | 清晰但复杂、要真实文件成品 | 00 → 10 → 20 → 30 → 40 → 60；失败才 50 |
| `FOUNDRY` | 模糊、高价值、多约束、多交付 | BUILD 路径 + 20 的 2–3 条候选 + 40 的强化独立验证 |
| `META` | 交付物是提示词、工作流、agent 系统 | BUILD/FOUNDRY + `playbooks/prompt-system.md` |

LITE 途中发现任务复杂，改走 BUILD/FOUNDRY，不省步骤。

## 阶段模块

| 文件 | 何时加载 | 产出 |
|---|---|---|
| `modules/00-intent.md` | 每次接到请求；或断点续跑 | 路由、slug、`STATE.md` 初稿、预检结论 |
| `modules/10-contract.md` | 需要文件交付、多步任务、可判定验收，或出现需人工确认的不可逆动作 | `BRIEF.md`、验收测试 T1…、预算/停机、确认闸门结论 |
| `modules/20-plan.md` | BUILD/FOUNDRY/META 在契约后进入生产前 | 最小拓扑、2–3 条候选、证据计划、单写者分工 |
| `modules/30-produce.md` | 契约/计划就绪，产出真实成品时 | 成品文件、证据台账、状态更新 |
| `modules/40-verify.md` | 有成品待检查；BUILD/FOUNDRY 必经；LITE 做轻量核验时加载 | 脚本结果、独立验证、G1–G7、`EVAL.md` |
| `modules/50-repair.md` | 有失败项或回归；最多 3 轮 | 局部修改、重跑结果、停机缺口 |
| `modules/60-package.md` | 验证通过或已停机，准备交付 | `foundry-run/<slug>/` 交付包、manifest、交付说明 |
| `modules/70-memory.md` | 运行结束且工作区根存在 `memory/` 持久目录 | 至多 1 条模式卡、可选元层提案 |

## 交付类型 playbook（只加载匹配的一个，必要时两个）

| 文件 | 何时加载 |
|---|---|
| `playbooks/document.md` | 报告、方案、邮件、提案、说明等文本成品 |
| `playbooks/code.md` | 脚本、程序、工具、可运行配置 |
| `playbooks/analysis.md` | 数据复盘、计算、图表、调研分析 |
| `playbooks/prompt-system.md` | 提示词/工作流/agent 系统；禁止单条完整提示词 |

LITE 纯回答不加载 playbook；需要文件或系统交付时再加载匹配的一个。

## 按需资源

| 文件 | 何时加载 |
|---|---|
| `references/paper-methods.md` | 需要选择方法、解释设计或核对“不照搬”边界时，只读相关条目 |
| `templates/BRIEF.md`、`templates/EVAL.md` | 写契约/验收时；模板是骨架，需要填实 |
| `checks/run_checks.py` | 交付前或校验时：`python checks/run_checks.py <run_dir>`；`--help` 看用法 |
| `CASES.md` | 需要参考模糊/清晰/对抗输入的预期行为时 |
| `README.md` | 人类使用者启动或验证系统时 |

## 加载与状态规则

- 先判定路由，只加载该路由的最少文件；触发条件不成立就不读。
- 文件交接：大输入与长日志用路径和片段传递，不整段塞进上下文。
- 每个阶段开始重读 `STATE.md` 的“目标 / 当前阶段 / 下一步”，结束再更新；上下文压缩保留决策、边界、失败与未决问题。
- 所有确定性检查交给脚本；模型只做语义判断，不代替脚本结果，也不预读全部参考或模板。
- 交付包默认写到 `foundry-run/<slug>/`：`BRIEF.md`、成品、`manifest.json`、`EVAL.md`，必要时 `STATE.md`。
