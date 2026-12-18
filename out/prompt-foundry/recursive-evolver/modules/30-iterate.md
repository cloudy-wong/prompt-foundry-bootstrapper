# 30 · 逐轮迭代（记录 → 评分 → 单槽位补丁）

> Load when: P0 已确认（无 `p0.pending`），进入评审、评分与局部修改循环。
> Reads: `prompt.json`、`schema.json`、`criteria.json`、`invariants.json`、`config.json`、`cost-limits.json`、当前 `records.jsonl`/`ledger.jsonl` 摘要。
> Produces: 每轮 `records.jsonl` 记录、`ledger.jsonl` 的 `record`/`score`/`apply` 事件、`history/rNNN.json`、更新后的 `prompt.json`、`index.json`、`cost.json`。

## 每轮顺序

1. **写本轮评审**：对本轮提示词按冻结判据做 C2/C3 语义评审，逐条写记录：

   ```bash
   python recursive-evolver/checks/evolve_run.py record --json '{"round":1,"cid":"c1","level":"C2","slot":"Task","verdict":"pass","msg":"..."}'
   ```

   `cid` 必须是冻结判据 id；`verdict` 为 `pass/ok/true/1` 或 `fail/reject/false/0`；`level` 为 `C2` 或 `C3`；`slot` 给出该判据支撑的槽位（也可在 `criteria.json` 的 `support` 数组里声明多个）。坏 JSON 行、未知 cid、越界轮次会被拒绝。
2. **聚合 E 与停机**：

   ```bash
   python recursive-evolver/checks/evolve_run.py score --write
   ```

   输出包含 `E`、`coverage`、`delta`、`improved`、`carried`、`missing`、`stop`。某判据的支撑槽位内容哈希未变时沿用旧评审（`carried`）；`coverage` 低于 `min_coverage` 时退出码 1 且不写账。`stop` 给出 `no_improvement`/`max_rounds`/`no_change`/`budget_exhausted`/`cost_pause` 之一或多个。
3. **未停机才改稿**：一次只改一个已声明槽位：

   ```bash
   python recursive-evolver/checks/evolve_run.py apply --slot Task --file new_task.json
   ```

   写盘前自动过 C0/C1、不变式回归（`REGRESS`）与候选成本守卫；拒绝时不写任何状态。成功后落新快照、更新 `prompt.json` 与 `index.json`、追加 `apply` 账本事件（前后哈希）。
4. **复核本轮**：

   ```bash
   python recursive-evolver/checks/evolve_run.py check
   python recursive-evolver/checks/evolve_run.py diff
   python recursive-evolver/checks/evolve_run.py cost check
   ```

   `diff` 给出 `changed`/`affected`/`payload_ratio`，用于下一轮只评审受影响槽位；`cost check` 落 `cost.json`，超限落 `cost.pause` 并退出 1（`apply` 遇到它会退出 4）。

## 成本暂停

看到 `cost.pause` 或退出码 4：停手，把 `reasons` 与 `surge`（字符数、涨幅、载荷比）告知用户，问是否继续；用户明确确认后运行

```bash
python recursive-evolver/checks/evolve_run.py cost ack --evidence "<用户确认继续的依据>"
```

`ack` 只放行当前轮（`acked_round` 等于当前轮），下一轮会重新评估。需要精确计量时由宿主运行 `cost record --input N --output N ...` 把真实用量写入账本；不伪造 token。

## 边界

- 不直接编辑 `prompt.json`、`history/r*.json`、`criteria.json`、`criteria.lock.json`、`ledger.jsonl`、`records.jsonl`、`cost.json`；状态只经脚本写入。
- 不整篇重写；一次只能一个槽位。改槽位表/不变式/阈值属于冻结文件变更，需要开新工作区。
- 未改善时不要为了“继续跑”而继续 `apply`；按 `stop` 停机并进入 `modules/40-verify.md`。
