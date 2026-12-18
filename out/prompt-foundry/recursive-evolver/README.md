# Recursive Evolver（RMP-RE 子系统）

把一份提示词/工作流做成可解析的槽位集合，在**冻结的交付物判据**下做受约束的递归优化：交付物契约 → 机械派生判据 → 用户确认并冻结 → P0 → 逐轮单槽位补丁 → 评审记录 → 内容哈希评分 E → 成本守卫 → 哈希链账本 → 复核与归档。所有确定性判定都在 `checks/evolve_run.py` 中执行，模型只负责提案、C2/C3 语义评审和向用户确认。

本子系统通过 Prompt Foundry 的 MESH 机制作为独立顶层会话运行：主会话只读交接文件，不加载本目录的阶段模块。触发说明见 `modules/16-evolution.md` 与 `skills/recursive-evolution/SKILL.md`。

## 工作区

默认在 `foundry-run/<slug>/evolution/`；用 `init --slug <slug>` 创建（或用 `--workspace DIR` 指定别的目录）。

| 文件 | 内容 |
|---|---|
| `output-spec.json` | 交付物契约：载体、受众、章节、必含/禁含正则、量纲 |
| `criteria.json` | 从契约机械派生的判据；冻结后转正并带确认记录 |
| `criteria.lock.json` | 六个冻结文件的哈希锁 |
| `schema.json` | 槽位表（角色受限，槽位名与数量自由） |
| `invariants.json` | 不变式集合（`slot_set`/`output_covered`/`vars_defined`/`max_chars`/`no_placeholder`） |
| `config.json` | 轮数上限 `max_rounds`、预算、`tie_epsilon`、`min_coverage` 等 |
| `cost-limits.json` | 成本阈值：字符数、涨幅、载荷比、p2、每轮记录数、连续无改善 |
| `prompt.json` | 当前提示词（槽位化、可解析） |
| `history/r000.json …` | P0 与逐轮快照，供回退、diff 与哈希链复核 |
| `records.jsonl` | C2/C3 评审记录（只追加，坏 JSON 行 fail-closed） |
| `ledger.jsonl` | init/baseline/p0_ack/apply/record/score/cost_ack/usage/spec_freeze 等事件 |
| `index.json` | 槽位哈希索引（apply/baseline 自动重建） |
| `cost.json` / `cost.pause` | 最近一次成本评估与暂停标记 |
| `p0.pending` | P0 待用户确认的硬闸标记 |
| `archive/` | `archive` 生成：`REPORT.md`、`prompt.json`、`history.md`、`criteria.json`、`criteria.lock.json`、`ledger.jsonl` 等 |

## 命令

在 Prompt Foundry 根目录运行：

```bash
python recursive-evolver/checks/evolve_run.py --help
python recursive-evolver/checks/evolve_run.py selftest
python recursive-evolver/checks/evolve_run.py init --slug <slug> [--max-rounds 30]
python recursive-evolver/checks/evolve_run.py spec import --file output-spec.json
python recursive-evolver/checks/evolve_run.py spec audit
python recursive-evolver/checks/evolve_run.py spec derive
python recursive-evolver/checks/evolve_run.py spec freeze --confirm --evidence "<用户确认依据>"
python recursive-evolver/checks/evolve_run.py spec check --artifact sample.md
python recursive-evolver/checks/evolve_run.py baseline --file p0.json
python recursive-evolver/checks/evolve_run.py p0-ack --evidence "<用户确认依据>"
python recursive-evolver/checks/evolve_run.py record --json '<review record>'
python recursive-evolver/checks/evolve_run.py score --write
python recursive-evolver/checks/evolve_run.py apply --slot NAME --file new_slot.json
python recursive-evolver/checks/evolve_run.py check
python recursive-evolver/checks/evolve_run.py diff
python recursive-evolver/checks/evolve_run.py cost check
python recursive-evolver/checks/evolve_run.py cost ack --evidence "<用户确认依据>"
python recursive-evolver/checks/evolve_run.py cost record --input N --output N
python recursive-evolver/checks/evolve_run.py verify [--workspace DIR]
python recursive-evolver/checks/evolve_run.py history [--out FILE]
python recursive-evolver/checks/evolve_run.py archive [--force]
```

`--workspace DIR` 可显式指定工作区；`--slug SLUG` 选择 `foundry-run/<slug>/evolution/`；两者都不给时使用最近一次激活的工作区（只有一个候选时也会自动选中）。退出码：`0` 成功/通过；`1` 被机械门或校验拒绝；`2` 用法/输入错误；`3` 判据/P0 未确认、未冻结或锁漂移；`4` 成本守卫暂停。

## 判据与冻结锁

- `spec derive` 只从 `output-spec.json` 的条款机械派生 `criteria.json`（章节、必含、禁含、量纲），不调用模型。
- `spec freeze` 必须带 `--confirm` 与非空 `--evidence`，把临时判据转正，并把 `output-spec.json`、`criteria.json`、`schema.json`、`invariants.json`、`config.json`、`cost-limits.json` 的文件哈希写进 `criteria.lock.json`。
- 冻结后任一文件被改动都会让 `apply`、`score --write`、`archive` 与 `verify` 以退出码 `3` 或错误项拒绝；需要换契约/结构/阈值时重新初始化一个新工作区。
- `spec audit` 输出 `REFUSE` / `DERIVED` / `CRITERIA_ONLY` / `FULL` 与机械可判占比 `rho_C0`；`REFUSE` 时停下向用户补问（一次最多 3 个问题）。

## P0 与单槽位迭代

- 整篇生成只允许发生在 P0。`baseline --file p0.json` 会校验 C0/C1 与全部不变式，写 `prompt.json`、`history/r000.json`、`index.json` 与 `p0.pending`。
- `p0.pending` 存在时 `apply` 和 `score --write` 被拒绝（退出码 3）；用户看过 P0 全文并确认后运行 `p0-ack --evidence` 解锁。
- `apply` 一次只替换 `schema.json` 声明的一个槽位；写盘前自动过 C0/C1、不变式回归与候选成本守卫，被拒绝时不写任何快照/账本/提示词。
- 变更槽位时 `diff` 给出 `changed`、`affected`（依赖闭包）与载荷比；`check` 复核当前提示词的结构、交叉引用与不变式。

## 评审、评分与停机

`record` 写入一条 C2/C3 评审，`cid` 必须是冻结判据 id；`slot` 用于把判据关联到槽位内容哈希。示例见 `templates/record.json`。

`score` 的 E 是冻结判据（`provisional=false`）的加权得分：

```text
E = Σ_{d∈stop_set} w_d · v_d / Σ_{d∈stop_set} w_d
```

某条判据的支撑槽位自记录轮次起内容哈希没变时，旧评审直接沿用（`carried`）；某判据在有效轮次内没有评审则缺失，覆盖率 = 已覆盖权重 / 总权重，低于 `min_coverage`（默认 0.8）时退出码 1 且 `--write` 不写账。`improved` 由 `ΔE > tie_epsilon` 判定；`--write` 把 `score` 事件写入账本。

停机原因由 `score` 一次性计算并写入 `stop`：`no_improvement`（ΔE 未严格超过 ε）、`max_rounds`（默认上限 30）、`no_change`（槽位内容与上一版完全相同）、`budget_exhausted`（`config.budget` 耗尽）或 `cost_pause`。停机后才能通过 `verify`。

## 成本守卫

默认阈值：`prompt_chars=8000`、`prompt_growth=0.5`、`payload_ratio=0.9`、`p2=0.8`、`records_per_round=30`、`no_improve_streak=2`，可选 token 预算 `config.budget`。`cost check` 与 `apply` 写盘前都会评估候选提示词；超限时写 `cost.pause` 并以退出码 4 拒绝写盘。

遇到暂停必须停手，把 `reasons`/`surge` 报告给用户；用户明确确认后运行 `cost ack --evidence "<依据>"`。ack 只对当前轮生效（`acked_round`），下一轮重新评估。`cost record --input N --output N` 可由宿主写入真实用量到账本。

## 哈希链账本与复核

- `ledger.jsonl` 记录 `baseline` 的哈希、每轮 `apply` 的前后提示词哈希与槽位哈希、`p0_ack`/`spec_freeze`/`cost_ack` 的确认依据、`score` 的 E 与停机原因、`usage` 用量。只追加，坏 JSON 行导致失败。
- `verify` 检查：必需文件；判据锁与 `frozen`；契约/判据一致性；槽位表与不变式；C0/C1；P0 已确认；`r000…rNNN` 顺序、`prompt.json` 与最新快照一致、每轮 `apply` 事件哈希与单槽位变化吻合；索引；records 的 `cid`/轮次；重新聚合的 E 与账本 `score` 事件一致；覆盖率；最后一轮 `score` 已有停机原因；无 `cost.pause`。
- `verify` 输出 JSON：`{ok, summary:{round, E, coverage, stop, ...}, errors, warnings}`；退出码 `0` 才算通过。`checks/run_checks.py` 在交付 manifest 声明 `"evolution": "<相对目录>"` 时会调用本控制器的 `verify --workspace` 复验。
- `archive` 必须先通过 `verify`；它写 `archive/REPORT.md`（轮次、E、覆盖率、停机原因、成本、rho_C0、假设与剩余风险）、`archive/prompt.json`、`archive/history.md`（逐轮改稿史）以及判据锁、账本等副本。

## 交接给主会话

1. `verify --workspace foundry-run/<slug>/evolution` 退出 0；
2. `history` 与 `archive` 成功，归档包含 `prompt.json`、`history.md`、`REPORT.md`、`criteria.json`、`criteria.lock.json`、`ledger.jsonl`；
3. 主会话在交付 `manifest.json` 写 `"evolution": "evolution"`，在 `EVAL.md` 记录用户对判据与 P0 的确认依据、`verify` 命令与退出码、轮次/E/覆盖率/停机原因/成本/rho_C0/剩余风险；
4. 主会话只读这些交接产物，不内联本子系统的阶段模块。

## 边界

- 脚本不能证明 C2/C3 语义判断正确，也不能证明模型真实 token 用量（除非宿主用 `cost record` 记账）；机械检查只验证结构、哈希、聚合与声明。
- 判据、槽位表、不变式、配置与成本阈值冻结后不可变；需要修改就开新工作区，不能静默绕过锁。
- 手动模式或未实际执行的命令不得写成通过；`verify` 的失败项应最小修补后重跑，不能伪造。
- 本目录不依赖外部路径，运行状态都在工作区内；本目录下的 `.state/active.json` 只记录最近工作区指针，不包含判据或提示词内容。
