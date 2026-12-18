# 50 · 改稿史、归档与交接

> Load when: `verify` 退出 0，准备把最优提示词、改稿史与证据交回主会话。
> Reads: `prompt.json`、`history/r*.json`、`records.jsonl`、`ledger.jsonl`、`criteria.json`、`criteria.lock.json`、`verify` 输出、`templates/record.json`。
> Produces: `history` 输出、`archive/REPORT.md`、`archive/prompt.json`、`archive/history.md`、`archive/criteria.json`、`archive/criteria.lock.json`、`archive/ledger.jsonl` 及交接摘要。

## 动作

1. 查看/导出完整改稿史：

   ```bash
   python recursive-evolver/checks/evolve_run.py history
   python recursive-evolver/checks/evolve_run.py history --out history.md
   ```

2. 归档（会先内部再跑一次 `verify`，未通过则拒绝）：

   ```bash
   python recursive-evolver/checks/evolve_run.py archive
   ```

   已存在旧归档时加 `--force` 才会覆盖。归档生成：

   - `archive/REPORT.md`：轮次、最终 E、覆盖率、停机原因、判据数、`rho_C0`、p2、token 用量与预算、假设与剩余风险；
   - `archive/prompt.json`：最终提示词；
   - `archive/history.md`：逐轮改稿史（变化槽位全文与未通过项）；
   - `archive/criteria.json`、`archive/criteria.lock.json`、`archive/ledger.jsonl`、`archive/records.jsonl`、`archive/report.json` 与逐轮快照副本。

3. 交回主会话：`archive/REPORT.md`、`archive/prompt.json`、`archive/history.md`、`archive/criteria.json`、`archive/criteria.lock.json`、`archive/ledger.jsonl`，以及 `verify` 的 JSON 输出（命令、退出码、`summary`）。主会话据此在交付 `manifest.json` 写 `"evolution": "evolution"` 并在 `EVAL.md` 记录证据。

## 交接摘要必须写明

- 轮次、最终 E、覆盖率、停机原因（对照 `score.stop`）；
- 判据数、机械可判占比 `rho_C0`、C2 触发率 p2；
- token 用量/预算（未用 `cost record` 记账时如实写未计量）；
- 用户对判据冻结与 P0 的确认依据；任何 `cost.pause`/`cost ack` 记录；
- 假设、剩余风险与未验证项（脚本不证明语义评审正确，也不证明宿主真实 token）。

## 边界

- 未运行 `verify` 或 `verify` 失败时不得归档、不得写“已通过”。
- 不伪造 `archive/REPORT.md` 与账本；归档由脚本生成。
- 归档后如需继续优化，另开工作区保留本次归档，不覆盖已有归档（除非用户明确同意）。
