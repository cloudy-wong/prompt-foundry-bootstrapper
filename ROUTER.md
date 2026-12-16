# ROUTER · 按阶段加载

这是 A 的加载地图，不是知识库。**每次只读当前触发的一行或一小组文件**，读完把读过的路径写进 `work/LOAD_LOG.md`。不要为了“了解全貌”预读所有 seed、sources 或 checks。

## 1. 先确定阶段

| 阶段 / 触发 | 加载 | 产出与下一步 |
|---|---|---|
| 启动：刚进入 A，目标与边界未确认 | `modules/00-builder-contract.md`、`seed/00-nested-goal.md` | 写 `work/STATE.md`；确认 A→B 的交付与只写 `out/`、`work/` |
| 设计 B：准备生成 B 的目录与模块 | `modules/10-build-b.md`、`seed/01-b-contract.md`、`seed/02-architecture.md`；需要外部模式取舍时再读 `seed/06-external-patterns.md` | 写 `work/BLUEPRINT.md`；开始生成 `out/prompt-foundry/` |
| 写论文引用库：B 需要 `references/paper-methods.md` | `seed/03-paper-synthesis.md`；只有需要查看原始证据时，才按分类读 `seed/sources/` 中对应的一篇 | 写 B 的引用库；说明借用机制与不照搬的边界 |
| 生成检查与用例：B 需要校验、模板与测试 | `modules/20-verify-repair.md`、`seed/04-b-acceptance.md`、`seed/05-test-cases.md`、`templates/` | 生成 B 的脚本、模板、CASES 与 manifest |
| 验证：B 的文件已齐 | `modules/20-verify-repair.md`、`checks/verify_b.py` | 运行校验，记录 `work/verify.json` 与 `work/SMOKE.md` |
| 修补：校验未过或出现回归 | `modules/20-verify-repair.md`、`modules/40-recovery.md` | 只改最小位置；重跑受影响检查 |
| 交接：验证通过或已到停机条件 | `modules/30-handoff.md` | 给用户文件树、校验结果、B 的一行启动方式、剩余风险 |
| 中断、阻塞、上下文快满 | `modules/40-recovery.md` | 更新 `work/STATE.md`；保留可续跑的进度 |

## 2. 加载纪律

- `AGENTS.md` 与 `ROUTER.md` 是唯一常驻的入口信息；其他文件按触发加载。
- 一次只加载一个阶段的主模块和它明确需要的输入。只有当前阶段真的需要时，才打开 `seed/sources/`、`templates/`、`checks/`。
- 不要把所有内容复制进上下文；大材料用文件交接，只传当前需要的片段与路径。
- 遇到冲突时，优先级：`seed/01-b-contract.md` 的 B 合同与 `checks/verify_b.py` > 本路由 > 模块说明 > README/DESIGN。
- A 与 B 的相对路径均以各自入口文件所在目录为基准；不要把工作区路径写成绝对路径，也不要把 B 的文档写成依赖 A 构建路径的形式。
- 所有确定性判定交给 `checks/` 中的脚本；模型负责语义判断，不代替脚本。没有运行过的校验不能写成通过。
- 每个阶段结束都更新 `work/STATE.md`：已完成、已加载文件、决策、失败、下一步。这样中断后可以从状态恢复。
- 这些文件是运行时要执行的程序，不是文档组织参考：每一步要真的执行并落盘，不能只复述规则。禁止把 A 的 `AGENTS.md`/`ROUTER.md`/`seed/`/`modules/` 目录结构仿制成其他交付物的文档模板；只有 B 的 META 交付物本身是提示词系统时才生成模块化工作区，而且必须带可运行入口/检查与实际运行证据。
- 新用户要求若只是补充说明，先记录到 `work/STATE.md` 和 `work/BLUEPRINT.md`；只有改变目标或交付路径才停下询问。

## 3. 最小启动路径

1. 读本文件。
2. 读 `modules/00-builder-contract.md`，建立 `work/` 的初始状态。
3. 写 B 的蓝图：读 `modules/10-build-b.md`、`seed/01-b-contract.md`、`seed/02-architecture.md`。
4. 按“构建 B → 生成引用与检查 → 运行校验 → 修补 → 交接”的顺序推进；每个阶段只加载一次当前行所需文件。

**完成 B 后，最终输出必须让用户知道：B 在 `out/prompt-foundry/`，且用一句话如何启动它。**
