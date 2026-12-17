# Requirements Workshop 输出

本目录保存本 PF 的 RW 生成需求，供 PF 和用户读取。每个 PF 项目运行使用一个子目录：

- `rw-<slug>/`：对应 PF run `foundry-run/<slug>/` 的完整 RW 输出。
- 目录存在不代表运行完成；以 `STATE.json`（stage/status）和 `CONFIRMATION.json` 为准。未完成或被替代的运行可作为历史保留，PF 不得把它们当作当前需求。

## PF 读取顺序

1. `rw-<slug>/requirements-pack.json`：机器可读需求包。
2. `rw-<slug>/RW_REPORT.md`：人类可读审计报告。
3. `rw-<slug>/CONFIRMATION-01-baseline.*`、`CONFIRMATION-02-audit.*`、`CONFIRMATION-03-closure.*`：三个阶段全部关键点的确认稿与确认记录（完整审计）。
4. `rw-<slug>/CONFIRMATION.md` / `CONFIRMATION.json`：最终交付的全部关键点确认稿与确认记录。
5. `rw-<slug>/STATE.json`、`PRECHECK.json`、`REQUIREMENTS.json`、`DECISIONS.json`：状态与完整审计证据。

PF 只有在三个阶段确认均已有效、用户明确确认最终全部关键点且
`python requirements-workshop/checks/rw_confirm.py check --runs-root requirements-workshop/output --slug rw-<slug>`
退出 0 后，才可继续生产。

## 强制规则（不可跳过）

- 每次 RW 运行必须通过 `--runs-root requirements-workshop/output` 写入本目录；不要写到 `foundry-run/<slug>/requirements/` 作为输出。
- 原始用户请求作为输入保存在 `foundry-run/<slug>/requirements/request.md`；运行目录内的 `REQUEST.md` 是 RW 保存的副本。
- 不要手改 `STATE.json`、`requirements-pack.json` 或用户确认记录；修订后要重新 gate、重新确认受影响阶段及后续阶段，并重新最终确认。
- 旧位置的 `rw-<slug>` 若存在，仅保留为兼容链接，不构成第二份输出。
- PF 为生成确认稿可以先读取需求包，但每个关键阶段 gate 前都必须先暂停并取得用户对该阶段全部关键点的确认，不得先 gate 后补确认，也不得用最终一次确认替代阶段确认。
- 只有用户明确确认全部关键点且最终确认检查退出 0 后，才能把需求用于合同/生产；不得跳过确认或伪造确认。
