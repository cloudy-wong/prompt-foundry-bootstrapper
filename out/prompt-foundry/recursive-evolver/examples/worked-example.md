# 走查：一次受约束的迭代

> 以下命令都在 Prompt Foundry 根目录执行。输出数值用于说明字段与顺序，实际值以命令输出为准。
> 模板文件位于 `recursive-evolver/templates/`。

## 0. 初始化

```bash
python recursive-evolver/checks/evolve_run.py init --slug demo --max-rounds 4
```

工作区为 `foundry-run/demo/evolution/`，脚本写出 `schema.json`、`invariants.json`、`config.json`、`cost-limits.json`、`session.json`、空的 `records.jsonl`/`ledger.jsonl`，并记录最近工作区指针（之后命令可省略 `--workspace`）。

## 1. 契约 → 判据

```bash
cp recursive-evolver/templates/output-spec.json foundry-run/demo/evolution/output-spec.json
python recursive-evolver/checks/evolve_run.py spec import --file foundry-run/demo/evolution/output-spec.json
python recursive-evolver/checks/evolve_run.py spec audit
python recursive-evolver/checks/evolve_run.py spec derive
```

`spec audit` 先给出 `DERIVED`（只有契约）；`spec derive` 从章节/必含/禁含/量纲机械派生判据（本例 10 条），输出 `rho_C0` 与 `provisional: true`。把 `criteria.json` 全文展示给用户，确认后：

```bash
python recursive-evolver/checks/evolve_run.py spec freeze --confirm --evidence "用户确认判据与交付物契约"
```

`criteria.lock.json` 现在锁住六个文件；之后再改其中任一文件都会让后续命令以退出码 3 拒绝。

## 2. P0 与确认

```bash
python recursive-evolver/checks/evolve_run.py baseline --file recursive-evolver/templates/prompt.json
# 停下：把 prompt.json（P0）全文展示给用户
python recursive-evolver/checks/evolve_run.py p0-ack --evidence "用户确认 P0 全文"
```

`baseline` 校验槽位表、C0/C1 与不变式，写 `prompt.json`、`history/r000.json`、`index.json` 和 `p0.pending`。`p0.pending` 未删除前 `apply` 与 `score --write` 返回 3。

## 3. 第 0 轮：评审 P0 → 评分 → 单槽位补丁

```bash
# 对本轮提示词逐条写 C2/C3 评审（cid 取冻结判据 id；省略 round 时默认当前轮 0）
python recursive-evolver/checks/evolve_run.py record --json '{"cid":"c1","level":"C2","slot":"Task","verdict":"pass","msg":"章节覆盖约定了"}'
# ... 对其余冻结判据各写一条记录 ...
python recursive-evolver/checks/evolve_run.py score --write
```

`score --write` 输出 `E`、`coverage`、`delta`、`improved`、`carried`、`missing`、`stop`。第 0 轮没有上一版可比，`delta/improved` 为 `null`；若覆盖率低于 `min_coverage` 退出 1 且不写账。

未停机且需要改稿时，**一次只改一个已声明槽位**：

```bash
cat > /tmp/new_task.json <<'EOF'
{"text": "按输入生成 Checklist，并逐项给出证据。"}
EOF
python recursive-evolver/checks/evolve_run.py apply --slot Task --file /tmp/new_task.json
python recursive-evolver/checks/evolve_run.py check
python recursive-evolver/checks/evolve_run.py diff
python recursive-evolver/checks/evolve_run.py cost check
```

`apply` 会先过 C0/C1、不变式回归与候选成本守卫；被拒绝时不写盘。`diff` 给出 `changed`/`affected`/`payload_ratio`。`cost check` 可能落 `cost.pause` 并退出 1；此时 `apply` 退出 4，必须先向用户报告，用户确认后 `cost ack --evidence "..."` 才放行当前轮。

## 4. 第 1 轮：停机的形成

`apply` 成功后当前轮次变为 1。对新一轮提示词写评审（pass/fail 都要如实记录，`round` 可省略，默认当前轮）：

```bash
python recursive-evolver/checks/evolve_run.py record --json '{"round":1,"cid":"c1","level":"C2","slot":"Task","verdict":"fail","msg":"..."}'
# ... 对其余冻结判据各写一条记录 ...
python recursive-evolver/checks/evolve_run.py score --write
```

当 ΔE 未严格超过 `tie_epsilon` 时 `stop` 含 `no_improvement`；达到 `max_rounds` 时含 `max_rounds`；槽位内容与上一版相同含 `no_change`；预算耗尽含 `budget_exhausted`；`cost.pause` 存在含 `cost_pause`。没有停机原因时 `verify` 会拒绝。

## 5. 复核与归档

```bash
python recursive-evolver/checks/evolve_run.py verify
python recursive-evolver/checks/evolve_run.py history --out /tmp/demo-history.md
python recursive-evolver/checks/evolve_run.py archive
```

`verify` 输出 `{ok, summary, errors, warnings}`，退出 0 才可继续。`archive` 再跑一次 verify，然后写 `archive/REPORT.md`、`archive/prompt.json`、`archive/history.md`、`archive/criteria.json`、`archive/criteria.lock.json`、`archive/ledger.jsonl` 等。

把归档文件与 `verify` 输出交回主会话；主会话在交付 `manifest.json` 写 `"evolution": "evolution"`，并在 `EVAL.md` 记录轮次、E、覆盖率、停机原因、成本、rho_C0 与剩余风险。

## 常见拒绝与处理

| 现象 | 原因 | 处理 |
|---|---|---|
| 退出码 3，提示 P0 尚未确认 | `p0.pending` 仍存在 | 展示 P0 全文，用户确认后 `p0-ack --evidence` |
| 退出码 3，提示冻结锁校验失败 | 冻结后改了六个文件之一 | 不手改锁；停下说明并开新工作区 |
| 退出码 4，`cost.pause` 出现 | 字符数/涨幅/载荷比/p2/连续无改善/预算超限 | 停手报告 `reasons`/`surge`；用户确认后 `cost ack --evidence` 并重试当前轮 |
| `level: REGRESS` | 本轮破坏既有不变式 | 改回或换不破坏不变式的补丁；不在 run 内改 `invariants.json` |
| `verify` 报 `records 第 n 行 cid 不是冻结判据 id` | 评审记录引用了未知/临时判据 | 删改坏记录（修复后重跑），评审必须引用冻结判据 |
| `verify` 报 `最后一轮 score 没有停机原因` | 尚未停机就调用 verify | 继续合法迭代直到 `score.stop` 非空，或调整 `--max-rounds` 重新开始 |
