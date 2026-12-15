# Prompt Foundry

一个自包含、渐进式加载的提示词生产系统：用户给一句话（模糊、清晰或复杂描述），它按路由加载需要的模块，产出经过验证的真实交付物，而不只是一段建议。

## 一句话启动

把工作目录设为**本目录**，给 Harness 发一句话需求即可。例如：

> 把 `inputs/sales.csv` 做成 Q3 复盘，交付 `report.md` 和 3 张图，数字必须能复算。

Harness 会先读 `AGENTS.md` 与 `INDEX.md`，再按触发加载阶段模块、交付类型 playbook 与脚本；不需要你手工挑文件或先回答一堆问题。

## 它怎么工作

- **薄入口**：`AGENTS.md` 只写身份、启动方式、硬边界与完成条件。
- **按需加载**：`INDEX.md` 给出路由（LITE / BUILD / FOUNDRY / META）与每个模块、playbook 的触发条件。
- **契约与验收先行**：文件类任务先写 `foundry-run/<slug>/BRIEF.md` 与验收测试 T1…，再产出。
- **候选与独立验证**：复杂任务保留多条真实不同的候选，按验收项/Pareto 择优，再由独立视角证伪。
- **局部修补与停机**：失败转成短反馈，一次改一处、重跑受影响检查，最多 3 轮；无改善就诚实停机。
- **确定性交给脚本**：结构检查用 `checks/run_checks.py`，任务专属检查另建脚本/测试并登记到交付包 `manifest.json` 的 `task_checks`；模型不代替脚本结果。
- **文件即状态**：进度、决策、失败与下一步写到 `foundry-run/<slug>/STATE.md`，可断点续跑。

## 目录

```text
AGENTS.md          入口（常驻）
INDEX.md           按需加载地图（常驻）
README.md          本文件
CASES.md           模糊/清晰/对抗等行为用例
manifest.json      文件清单与检查命令
LICENSE            MIT 许可证
modules/           8 个阶段模块
playbooks/         document / code / analysis / prompt-system 四类交付
references/        22 篇论文的方法卡与“不照搬”边界
templates/         BRIEF.md、EVAL.md 运行时模板
checks/            run_checks.py 结构检查器
```

## 验证结果

一个交付包默认在 `foundry-run/<slug>/`，包含 `BRIEF.md`、成品、`manifest.json`、`EVAL.md`。检查方式：

依赖：Python 3.8+，检查脚本只用标准库，无需安装第三方包。

```bash
python checks/run_checks.py --help
python checks/run_checks.py foundry-run/<slug>
```

`--help` 打印用法并以 0 退出；检查全部通过以 0 退出，失败以非 0 退出并打印失败项。结构检查之外，任务专属测试/复算在 `EVAL.md` 中记录实际命令与退出码。

文件类交付包必须声明 `"route"`（LITE/BUILD/FOUNDRY/META）；非 LITE 还必须声明至少一条 `"task_checks"`：每项含 `name`、`command`，可选 `script`（脚本必须存在且非空）与 `evidence`（默认等于 command，必须出现在 `EVAL.md`）。`run_checks.py` 默认只验证声明、脚本存在与 EVAL 记录，**不执行**这些命令；实际执行由 `modules/40-verify.md` 负责并把真实退出码记入 `EVAL.md`，避免检查器自动运行不可信输入里的命令。若交付包可信且希望一次跑完全部登记检查，可显式加参数：

```bash
python checks/run_checks.py foundry-run/<slug> --run-task-checks
```

它会在交付目录执行 `task_checks` 中的命令（默认每条超时 300 秒，可用 `--task-timeout` 调整），非 0 退出则检查失败；结果写入输出的 `task_check_results`。不要对不可信交付包使用该参数。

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
