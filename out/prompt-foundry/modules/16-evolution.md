# 16 · 判据驱动的递归演化（RMP-RE）

> Load when: 交付物是提示词/工作流/agent 系统，且适合用“交付物判据 + 多轮单槽位修改”优化（例如用户要求用 RMP-RE 思想优化提示词、已有可判定验收例、需要完整改稿史与成本记录）；普通一次性提示词写作不需要。
> Reads: `system/registry.json`、`modules/12-subsystems.md`、`skills/recursive-evolution/SKILL.md`、`recursive-evolver/AGENTS.md`、`recursive-evolver/INDEX.md`、`recursive-evolver/README.md`、本次 `BRIEF.md` 与用户输入。
> Produces: `foundry-run/<slug>/evolution/` 演化工作区（由子系统维护）；`orchestration/plan.json` 中的 `recursive-evolver` 子系统会话与结果；`manifest.json` 的 `"evolution": "evolution"` 声明；交付说明中的 `verify` 结果与归档路径。

## 何时使用

- 有明确的交付物契约（载体、章节、必含/禁含、量纲）；没有就先把契约补出来，不能拿“更有说服力”当判据。
- 允许逐轮局部修改提示词，且需要可复核的评分、停机理由、完整改稿史与成本记录。
- 只是短提示词的一次性优化：主系统按 BUILD 直接交付即可，不强制引入多会话或演化工作区。

## 执行方式（MESH 子系统）

主系统与 Recursive Evolver 是两个顶层会话；本模块只描述主会话的触发与交接，不内联其阶段模块：

1. 在 `foundry_run init` 时用 `--execution-mode MESH`（或在 contract/plan 阶段用 `mode` 切换并写理由）。主系统保存用户目标与待优化文件/输入副本（例如 `foundry-run/<slug>/inputs/`）。
2. 在 `orchestration/plan.json` 增加 `kind=subsystem` 会话：
   - `system: "recursive-evolver"`、`entry: "recursive-evolver/AGENTS.md"`；
   - `path_base: "run"`（默认；工作区在 `foundry-run/<slug>/evolution/`）；
   - `write_scope: ["evolution/"]`，`outputs` 至少声明 `evolution/archive/REPORT.md`、`evolution/archive/prompt.json`、`evolution/archive/history.md`、`evolution/criteria.json`；
   - `skills: ["skills/recursive-evolution/SKILL.md"]`；任务书写清目标、输入、验收（`evolution` 的 `verify` 退出 0）、预算与 P0/判据确认来自用户。
3. 运行 `python checks/orchestrate.py init <run_dir>`，再由 `run`（auto）或用 `next`（manual，如实记录未验证）启动子系统会话。-worker 只读任务书与列出的输入，不加载主系统阶段模块。
4. 判据冻结（`spec freeze`）与 P0 确认（`p0-ack`）必须由子系统会话取得用户明确确认后执行，主会话不代签、不把未确认的 P0 当基线。
5. 子系统交回归档与 `verify` 证据后，主会话只读 `evolution/archive/REPORT.md`、`prompt.json`、`history.md` 与 `verify` 输出，写进 `EVAL.md`；`manifest.json` 增加 `"evolution": "evolution"`，`run_checks.py` 会调用子系统 `verify` 复验。

## 硬规则

- 整篇重写只允许发生在 P0；迭代中每次只改一个已声明槽位，必须经 `apply`，不能绕过脚本手改 `prompt.json`/快照/账本。
- 判据、契约、槽位表、不变式、配置与成本阈值在冻结后锁定；不要在 run 内改动它们，否则 `verify` 会失败。
- 机械判定（C0/C1、不变式、哈希链、成本暂停、评分聚合）交给 `recursive-evolver/checks/evolve_run.py`；模型只做提案与 C2/C3 语义评审，并如实写 `record`。
- 成本暂停（`cost.pause`）或 `cost ack` 只是一次性、按轮次的放行；不能把它当静默豁免。轮数上限（默认 30）与无改善停机必须遵守。
- 子系统的判据/P0/成本确认与 `verify` 结果要写进主系统的 `EVAL.md`；没运行过的检查不得写成通过。

## 输出检查

- 存在 `sys=recursive-evolver` 的子系统会话记录与结果；主系统未加载/执行其阶段模块；
- 归档含 `prompt.json`、`history.md`、`REPORT.md`、`criteria.json`、`criteria.lock.json`、`ledger.jsonl`；
- `python recursive-evolver/checks/evolve_run.py verify --workspace foundry-run/<slug>/evolution` 退出 0；
- `manifest.json` 声明 `"evolution": "evolution"`，且 `run_checks.py <run_dir>` 通过；
- 交付说明写明轮次、E、覆盖率、停机原因、成本、假设与剩余风险。
