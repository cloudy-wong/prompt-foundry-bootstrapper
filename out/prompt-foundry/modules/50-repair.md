# 50 · 局部修补与停机

> Load when: 验证或检查有失败项，或发现回归；最多 3 轮，连续两轮无实质改善即停。
> Reads: `STATE.json`/`STATE.md` 的 gate 失败项、`EVAL.md` 的失败项、`BRIEF.md` 的 T1…、相关产物与检查脚本、ORCH 时 `orchestration/state.json` 与失败会话结果。
> Produces: 局部修改、重跑 gate 后的检查结果、更新后的 `EVAL.md` 与控制器状态；停机时写清缺口。

## 失败转短反馈

每个失败写成一行：`T编号/检查项 | 证据 | 原因 | 最小修改 | 预期影响`。gate 的失败项来自 `STATE.json` 的 `last_gate.errors` 与 `runtime.log.jsonl`；错误用短摘要，不倾倒整份日志或复现；日志写文件留路径。只把反馈给失败的那个段落、函数或组件。

## 一次改一处

- 只改最小位置，不整篇重写；不靠不断加长提示或增加规则掩盖问题。
- 改完立即重跑受影响的 T、检查与 `python checks/foundry_run.py gate --slug <slug>`；不相关项不重跑，避免掩盖回归。
- 候选选择或验收标准本身有误时，回到 `modules/20-plan.md` 或 `modules/10-contract.md` 讨论，不私自放宽 T。
- 确定性检查失败必须定位并修改产物/脚本；只有瞬时工具错误才允许有限重试，重试不能替代修补。
- 同一修改只引入一处，改后检查通过再进入下一处；相邻问题可合并为一个最小改动。

## ORCH 修补

- 失败会话用 `python checks/orchestrate.py record <run_dir> --session <id> --status failed --result <结果文件>` 登记；`next` 会再次给出该会话。每次重试是**新的顶层会话**并带失败摘要，不复用失败会话上下文；达到 `max_attempts` 会被标记 `blocked`。
- 在集成阶段发现的问题：只重开覆盖该问题写范围的新会话（可新增/更新计划中的修会话并保持写范围互斥），或由主会话做最小集成修补并重新运行受影响检查；不把整份产物读入主上下文重写。
- 被 blocked 的会话/预算耗尽即触发停机条件；按 `modules/60-package.md` 交付最强部分并说明，不删改验收项或手改 `orchestration/state.json` 让检查通过。

## 停机条件（任一触发即停）

全部验收与质量门通过；连续两轮修补无实质改善；达到 3 轮修补上限；预算/上下文到限；缺少关键权限或外部材料。停机时交付当前最强版本，并把控制器的运行标记为停机：`python checks/foundry_run.py stop --slug <slug> --reason "<原因>"`（LITE 记录在回答中）；在 `EVAL.md` 与最终回答写明失败项、缺口与下一步，不把未完成说成完成。失败是边界信息，不需要隐藏。
