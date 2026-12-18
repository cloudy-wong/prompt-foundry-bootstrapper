# 10 · 判据派生、审计与冻结

> Load when: `output-spec.json` 已导入，需要从契约派生判据、向用户确认并冻结。
> Reads: `output-spec.json`、`criteria.json`、`checks/evolve_run.py` 的 `spec` 命令、`templates/output-spec.json`。
> Produces: `criteria.json`、`criteria.lock.json`、账本 `spec_freeze` 事件、用户确认依据。

## 派生

```bash
python recursive-evolver/checks/evolve_run.py spec derive
python recursive-evolver/checks/evolve_run.py spec audit
```

`spec derive` 是纯程序反推：每个 `sections` 项生成一条章节判据，每个 `include`/`exclude` 条款生成一条正则判据，每个 `measures` 项生成一条量纲判据；权重归一化，全部标 `provisional=true`。`rho_C0` 是机械可判权重占比。

`spec audit` 的 `verdict`：`FULL`（契约与判据都有效）、`DERIVED`（只反推出草稿，待确认）、`CRITERIA_ONLY`、`REFUSE`（无机械锚点，停下补问）。`J.SPEC_DRIFT` 表示 `output-spec.json` 与判据记录的 `spec_hash` 不一致，必须停下重走流程。

## 展示给用户并冻结

把 `criteria.json` 的全部判据（id、名称、条款、权重、机械/语义判定方式）展示给用户，说明机械可判占比与语义剩余风险。只有用户明确确认后运行：

```bash
python recursive-evolver/checks/evolve_run.py spec freeze --confirm --evidence "<用户确认判据的依据>"
```

- 缺少 `--confirm` 或非空 `--evidence` 会被拒绝（退出码 2）。
- `freeze` 会把 `provisional` 全部转正、写 `frozen=true` 与确认记录，并把
  `output-spec.json`、`criteria.json`、`schema.json`、`invariants.json`、`config.json`、`cost-limits.json`
  六个文件的哈希写入 `criteria.lock.json`。
- 已经冻结的工作区不能再次 `freeze`/`derive`/`spec import`；需要改契约、槽位表、不变式或阈值就换新工作区重跑。不要在冻结后手改这些文件，锁漂移会让后续 `apply`/`score`/`archive`/`verify` 失败（退出码 3 或错误项）。
- 冻结前可以用 `spec check --artifact <样本>` 跑机械条款，看一个真实交付物样本的 `score` 与逐条结果。

## 边界

- 不用模型编造判据；`derive` 的结果只来自契约条款。
- 不把 `provisional` 判据当停机集；未冻结前 `score` 不会把它算进 E。
- 用户确认只对当前判据有效；冻结后判据变化即锁漂移，必须重新开始。
- 未运行过的 `spec audit` / `spec check` 不写成通过。
