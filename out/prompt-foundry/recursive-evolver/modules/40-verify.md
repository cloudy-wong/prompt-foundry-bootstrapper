# 40 · 复核与最小修补

> Load when: `score` 已给出停机原因，准备交接或归档，或怀疑状态被改动/不一致。
> Reads: 工作区全部文件（只读）、`checks/evolve_run.py verify` 输出、冻结锁、账本与记录。
> Produces: `verify` 的 JSON 证据（`ok=true`、`summary.round`、`summary.E`、`summary.stop`）；失败时按 `errors` 做最小修补并重跑。

## 动作

1. 运行：

   ```bash
   python recursive-evolver/checks/evolve_run.py verify
   ```

   它从工作区读取并校验：

   - 必需文件齐全；`criteria.lock.json` 的六个哈希与磁盘一致；`criteria.frozen=true`；契约与判据的 `spec_hash` 一致；
   - 槽位表合法；不变式定义合法且当前提示词全部满足；当前提示词通过 C0/C1；
   - `p0.pending` 不存在且账本存在 `p0_ack`；账本存在 `baseline`；
   - `history/r000.json … rNNN.json` 连续；`prompt.json` 与最新快照一致；每轮 `apply` 事件的 `before_hash`/`after_hash`/槽位与快照一致；没有超轮次快照；
   - `index.json` 的 canonical、槽位哈希与依赖图与当前提示词/槽位表一致；
   - `records.jsonl`/`ledger.jsonl` 每行都是合法 JSON；记录 `cid` 属于冻结判据；轮次在范围内；
   - 重新聚合的 E 与最后一轮 `score` 账本事件一致；覆盖率达标；最后一轮 `score` 已给出停机原因；
   - 不存在 `cost.pause`。

2. 输出为 JSON：`ok`、`summary`（至少 `round`、`E`、`coverage`、`stop`、`criteria_frozen`、`rho_C0`）、`errors`、`warnings`。退出码 0 才算通过；任何 error 都不得声称通过。
3. 失败时只做**最小修补**：按 `errors` 定位（例如补缺失快照、重跑 `score --write`、处理 `cost.pause` 并让用户确认、修 records 坏行），然后重跑 `verify`。不得修改判据锁、伪造账本或倒改快照来“通过”。
4. 冻结文件（契约、判据、槽位表、不变式、配置、成本阈值）漂移属于不可在 run 内修复的问题：停下，向用户说明，开新工作区重跑。

## 与主交付的衔接

`checks/run_checks.py` 在交付 manifest 声明 `"evolution": "<相对目录>"` 时会调用本控制器的 `verify --workspace <目录>`；其 JSON 的 `ok`、`summary`、`errors` 直接作为复验依据。未通过不得把演化结果写进最终交付。
