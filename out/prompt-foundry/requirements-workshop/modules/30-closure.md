> Load when: `stage=closure`，需要把缺口变成可验收需求并处理假设时。
> Reads: `C_BASELINE.json`、`COVERAGE.json`、`REQUEST.md`、`templates/REQUIREMENTS.template.json`、`templates/DECISIONS.template.json`。
> Produces: `REQUIREMENTS.json`、`DECISIONS.json`、`CONFIRMATION-03-closure.*`（本阶段全部关键点的用户确认记录）；gate 通过后自动渲染全部报告。

## 目标

为每个 `missing`/`partial` 维度补出具体、可验收、可执行的需求；同时记录假设和仍需用户确认的事项，使 PF 可以继续而不把未知伪装成已知。

## 需求规则

- 每个 `missing`/`partial` 维度至少有一条 `REQUIREMENTS.requirements` 条目；`dimension_id` 必须对应 C 维度。
- 每条需求必须有：
  - `id`（唯一，如 REQ-001）
  - `title`（短标题）
  - `requirement`（具体决定/行为/产物要求，不能只是“做好”“完善”）
  - `acceptance`（可判定验收证据或测试）
  - `priority`（must/should/could）
  - `resolution`（`supplemented` 新补；`clarified` 把原话明确化；`original` 原需求已明确、仅转写）
- 需求要具体到能进入 PF 的契约和计划。例：“给出全部关键界面流程清单与空/错/超时状态，字号与对比度满足固定阈值，关键路径可键盘完成”比“重视 UI 体验”可执行。
- 关键缺口优先使用 `must`；不要用 `could` 降低完整产品所需的关键维度。
- 一个维度可以有多条需求，但不要用多条空泛条目凑数。

## 假设与待确认

- `DECISIONS.json` 包含 `assumptions` 和 `questions` 两个数组。
- 假设：`id`、`text`、`basis`（为什么可以假设）、`impact`（影响什么）、可选 `dimension_ids`。
- 问题：`id`、`text`、`default`（未确认时采用的默认路径）、`needs_confirmation`、可选 `dimension_ids`。
- 用户没提供、又必须推进的信息，写成带默认路径的假设，并把真正需要用户拍板的事项列入 questions；不要把问题当作不做需求的理由。
- 涉及不可逆动作或目标冲突的问题不能被默认吞掉，应在报告中显著标为需确认。

## 步骤

1. 读取 `COVERAGE.json`，按维度逐条写需求。
2. 写 `REQUIREMENTS.json` 与 `DECISIONS.json`。
3. 写完后先向用户完整展示本阶段全部关键点，再运行 gate：

   ```bash
   python checks/rw_confirm.py summary --stage closure --slug <slug>
   # 把 CONFIRMATION-03-closure.md 的全部需求、验收标准、假设、问题默认路径完整展示给用户
   python checks/rw_confirm.py confirm --stage closure --slug <slug> --all-key-points \
     --method conversation --evidence "用户明确确认补充需求与决策全部关键点"
   python checks/rw_confirm.py check --stage closure --slug <slug>
   ```

   必须逐项覆盖全部需求及验收标准、全部假设和全部问题默认路径；不得只给摘要。用户要求修改时修订后重新 `summary`、重新确认；旧确认会失效。`check --stage closure` 退出 0 后才能运行 gate。

4. 运行 `python checks/rw_run.py gate --slug <slug>`。gate 会检查：
   - 每个 missing/partial 是否都有需求；
   - 需求字段与引用是否合法；
   - 假设/问题格式与引用是否合法。
5. 通过后 gate 会自动渲染 `C_BASELINE.md`、`COVERAGE_MATRIX.md`、`GAPS.md`、`COMPLETED_REQUIREMENTS.md`、`DECISIONS_AND_ASSUMPTIONS.md`、`RW_REPORT.md`、`requirements-pack.json`，并把运行标为 done。

## 注意

- 不要删除或降级缺口来通过门禁；修复内容本身。
- 如果某个维度确实不属于完整产物 C，回到 baseline 阶段按规则排除，并重新走 audit；不要在闭包阶段伪造需求。
