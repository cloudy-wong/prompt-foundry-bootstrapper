> Load when: `stage=audit`，需要基于 C 基线审计原请求覆盖率时。
> Reads: `C_BASELINE.json`、`REQUEST.md`、`PRECHECK.json`、`templates/COVERAGE.template.json`。
> Produces: `COVERAGE.json`、`CONFIRMATION-02-audit.*`（本阶段全部关键点的用户确认记录），并通过 `gate --slug <slug>`。

## 目标

对 C 的每个维度给出有证据的覆盖结论。这不是关键词命中检查，而是：原请求是否已经明确到这个维度足以支撑后续生产。

## 判定规则

- `covered`：原请求明确给出了这个维度的决定或可执行约束，且能引用原话作为证据；`severity` 必须为 `none`。
- `partial`：原请求提到了相关方向，但缺少决定、边界、验收标准或关键选择；`gap` 要写清缺什么。
- `missing`：原请求没有提到该维度；`evidence` 写明“原请求未提及”，并给出 `gap`。
- 只有 `missing`/`partial` 才填 `severity`（critical/high/medium/low）；关键维度的缺口至少为 high，通常应为 critical。
- 不要因为“后面可以再定”就标 covered；那正是需要补的缺口。

## 步骤

1. 列出 `C_BASELINE.json` 的全部纳入维度。
2. 在 `COVERAGE.json` 的 `rows` 中为每个维度写**恰好一行**，字段：
   `dimension_id`、`status`、`severity`、`evidence`、`gap`。
3. `evidence` 优先引用原请求短语；引用不到就明确写“原请求未提及”。不要编造用户没有说过的话。
4. `gap` 写成可执行的问题，而不是空泛评价。反例：“美术不够”；正例：“未确定美术风格参考、资产规格与版权来源”。
5. 写完后运行 `python checks/rw_run.py gate --slug <slug>`。gate 会检查维度是否齐全、状态/严重度是否合法、missing/partial 是否有 gap。它不能判断语义对错，所以你需要重新对照原请求。

## 阶段关键点确认（gate 前必须）

写完 `COVERAGE.json` 后，先向用户完整展示覆盖审计的全部关键点，再运行 gate：

```bash
python checks/rw_confirm.py summary --stage audit --slug <slug>
# 把 CONFIRMATION-02-audit.md 的全部覆盖行、证据、缺口和摘要完整展示给用户
python checks/rw_confirm.py confirm --stage audit --slug <slug> --all-key-points \
  --method conversation --evidence "用户明确确认覆盖审计全部关键点"
python checks/rw_confirm.py check --stage audit --slug <slug>
```

- 必须展示全部覆盖行及其证据/缺口，不能只给覆盖率摘要。
- 用户要求修改时，修订 `COVERAGE.json` 后重新 `summary`、重新确认；旧确认会因内容哈希变化失效。
- `check --stage audit` 退出 0 后才能运行 `gate --slug <slug>`；未确认不得进入 closure。

## 常见错误

- 漏掉 skeleton 中的维度，或把动态维度从覆盖矩阵中省略（gate 会失败）。
- 用 `covered` 逃避补充需求，却没有原话证据。
- 把“提到 UI”当作 UI 质量已覆盖；界面流程、可读性/无障碍、可玩性、长期品质是不同维度。
