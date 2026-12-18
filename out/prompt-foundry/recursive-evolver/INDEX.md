# INDEX · 按需加载地图

常驻只有 `AGENTS.md` 与本文件。按当前阶段只加载对应模块；确定性判定交给 `checks/evolve_run.py`。

## 启动与命令

```text
python recursive-evolver/checks/evolve_run.py init --slug <slug>
python recursive-evolver/checks/evolve_run.py spec import --file spec.json
python recursive-evolver/checks/evolve_run.py spec audit
python recursive-evolver/checks/evolve_run.py spec derive
python recursive-evolver/checks/evolve_run.py spec freeze --confirm --evidence "<依据>"
python recursive-evolver/checks/evolve_run.py baseline --file p0.json
python recursive-evolver/checks/evolve_run.py p0-ack --evidence "<依据>"
python recursive-evolver/checks/evolve_run.py record --json '<record>'
python recursive-evolver/checks/evolve_run.py score --write
python recursive-evolver/checks/evolve_run.py apply --slot NAME --file slot.json
python recursive-evolver/checks/evolve_run.py check
python recursive-evolver/checks/evolve_run.py diff
python recursive-evolver/checks/evolve_run.py cost check | ack --evidence "<依据>"
python recursive-evolver/checks/evolve_run.py verify
python recursive-evolver/checks/evolve_run.py history
python recursive-evolver/checks/evolve_run.py archive
```

`--workspace DIR` 可放在任意命令前/后指定工作区；`--slug SLUG` 选中 `foundry-run/<slug>/evolution/`。两者都不给时使用最近一次 `init` 激活的工作区。`--help` 打印全部命令与退出码。

## 阶段模块

| 阶段 / 模块 | 何时加载 | 写入（工作区内） |
|---|---|---|
| `modules/00-intent.md` | 收到优化请求、尚未建立工作区 | `session.json`、`schema.json`、`invariants.json`、`config.json`、`cost-limits.json`、`output-spec.json` |
| `modules/10-spec.md` | `spec audit` / `derive` / `freeze` 时 | `criteria.json`、`criteria.lock.json`、`spec_freeze` 账本事件 |
| `modules/20-baseline.md` | 判据冻结后、需要建立 P0 时 | `prompt.json`、`history/r000.json`、`index.json`、`p0.pending` |
| `modules/30-iterate.md` | P0 确认后、每轮迭代 | `records.jsonl`、`ledger.jsonl`、`history/rNNN.json`、`prompt.json`、`index.json`、`cost.json` |
| `modules/40-verify.md` | 停机后、交接前 | 只读复核；失败按 `errors` 最小修补并重跑 |
| `modules/50-deliver.md` | `verify` 通过后 | `archive/` 归档与交接物 |

## 状态与模板

| 文件 | 用途 |
|---|---|
| `templates/output-spec.json` | 交付物契约示例（合法输入） |
| `templates/schema.json` | 默认五槽位表（角色受限，名字自由） |
| `templates/invariants.json` | 默认不变式集 |
| `templates/prompt.json` | 合法 P0 示例（可直接 `baseline --file` 试跑） |
| `templates/record.json` | C2/C3 评审记录示例 |
| `templates/cost-limits.json` | 默认成本阈值 |
| `examples/worked-example.md` | 一次完整受约束迭代的命令走查 |

## 机械检查

`checks/evolve_run.py` 是唯一权威实现：C0/C1、不变式回归、判据锁、内容哈希评分、成本守卫、哈希链账本、verify 与 archive 都由它执行；`--help` 与 `selftest` 可独立运行。退出码：0 成功/通过；1 被机械门或校验拒绝；2 用法/输入错误；3 判据/P0 未确认或锁漂移；4 成本守卫暂停。
