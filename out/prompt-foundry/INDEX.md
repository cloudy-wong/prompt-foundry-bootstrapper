# INDEX · 按需加载地图

常驻只有 `AGENTS.md` 与本文件；只加载当前触发的文件，不预读全部。

## 路由

| 路由 | 触发 | 最少加载 |
|---|---|---|
| `LITE` | 清晰、低风险、直接答案 | 00 → 30；按需 10/40/60 |
| `BUILD` | 清晰但复杂、要真实文件成品 | 00 → 10 → 20 → 30 → 40 → 60；失败才 50 |
| `FOUNDRY` | 模糊、高价值、多约束、多交付 | BUILD + 2–3 条候选 + 强化独立验证 |
| `META` | 交付物是提示词、工作流、agent 系统 | BUILD/FOUNDRY + `playbooks/prompt-system.md` |

LITE 变复杂即升级。执行模式与路由正交：`SOLO` 默认；`ORCH` 按 15-orchestrate 用新顶层会话拆工作包；`MESH` 按 12-subsystems 与 `mesh/PROTOCOL.md` 让主系统、子系统与模块/内容会话各用新顶层会话，固定流程用 `skills/`，计划/任务书/结果由 `checks/orchestrate.py` 管理。主会话不内联子系统，不用会话内子代理。入口清单：`system/registry.json`。

## 阶段模块

| 文件 | 何时加载 |
|---|---|
| `modules/00-intent.md` | 每次请求/续跑：路由、模式、slug、预检 |
| `modules/10-contract.md` | 文件交付、多步、验收、不可逆动作 |
| `modules/12-subsystems.md` | 子系统分会话、按模块/内容拆分、加子系统/技能、MESH |
| `modules/15-orchestrate.md` | ORCH 拆包与多会话编排 |
| `modules/16-evolution.md` | 提示词/系统按交付物判据做递归演化优化（RMP-RE） |
| `modules/20-plan.md` | 契约后计划、候选、证据、写者分工 |
| `modules/30-produce.md` | 产出成品与证据台账 |
| `modules/40-verify.md` | 检查、独立验证、G1–G7、`EVAL.md` |
| `modules/50-repair.md` | 失败项局部修补（≤3 轮） |
| `modules/60-package.md` | 交付包、manifest、交付说明 |
| `modules/70-memory.md` | 工作区根存在 `memory/` 时记忆 |

## 交付类型 playbook

| 文件 | 何时加载 |
|---|---|
| `playbooks/document.md` | 报告、方案、邮件、提案 |
| `playbooks/code.md` | 脚本、程序、工具、配置 |
| `playbooks/analysis.md` | 复盘、计算、图表、调研 |
| `playbooks/prompt-system.md` | 提示词/工作流/agent 系统；会话网格继承与证据 |

## 按需资源

| 文件 | 何时 |
|---|---|
| `system/registry.json` | MESH 主系统/子系统/技能清单 |
| `mesh/PROTOCOL.md` | 会话网格协议与产物继承 |
| `skills/session-mesh/SKILL.md`、`skills/recursive-evolution/SKILL.md` | 固定流程技能 |
| `checks/foundry_run.py` / `orchestrate.py` / `run_checks.py` | 非 LITE 状态机与 gate；ORCH/MESH 编排；交付前结构/会话/演化检查 |
| `recursive-evolver/` | 递归演化子系统（入口/模块/模板/`checks/evolve_run.py`） |
| `references/paper-methods.md` | 方法选择与“不照搬”边界 |
| `templates/BRIEF.md`、`EVAL.md` | 契约/验收 |
| `templates/SESSION_PLAN.json`、`SESSION.md`、`SESSION_RESULT.json`、`SYSTEM_REGISTRY.json`、`SKILL.md` 等 | 会话/技能模板 |
| `CASES.md`、`README.md` | 预期行为/启动/验证 |

## 加载与状态

- 只加载最少文件；子系统会话读自己的入口，主会话不读其阶段模块。
- 非 LITE 先 `init`，按阶段 `gate` 推进；只有 gate 退出 0 或 `orchestrate.py check --complete` 通过才继续；`verify` 在会话外复核。不手写 `STATE.json`。
- 模块按 `Produces` 落盘；本目录不是其他任务的排版模板。
- 大输入用路径与片段，固定流程用技能；接近上下文上限就拆新会话。
- 确定性检查交给脚本；模型只做语义判断。
- 交付包在 `foundry-run/<slug>/`；ORCH/MESH 另含 `orchestration/`。

<!-- RW-PF-HOOK:BEGIN -->
## RW 子系统
项目开发类请求先建立独立 RW 子系统会话（`modules/05-requirements-workshop.md`、`modules/12-subsystems.md`）；主会话只读 `requirements-workshop/output/rw-<slug>/` 的交接与确认，不内联、不代签。
<!-- RW-PF-HOOK:END -->
