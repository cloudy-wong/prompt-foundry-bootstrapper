# 00 · 触发、工作区与交付物契约

> Load when: 收到“按 RMP-RE 优化提示词/工作流”的交接，尚未建立演化工作区或尚未写交付物契约。
> Reads: `AGENTS.md`、`INDEX.md`、`materials/` 或主会话交接的任务书与输入、`checks/evolve_run.py --help`。
> Produces: 工作区默认文件（`session.json`、`schema.json`、`invariants.json`、`config.json`、`cost-limits.json`）、`output-spec.json`、`spec audit` 结论。

## 何时进入

- 交付物契约可写（载体、章节、必含/禁含、量纲），且允许逐轮局部修改提示词，需要完整改稿史、E 与成本记录。
- 只是短提示词的一次性优化，或没有可判定的交付物条款：不做本流程，回到 Prompt Foundry 的普通阶段。

## 动作

1. 确认优化对象、输入 X、预算与轮数上限。默认 `max_rounds=30`，可用 `init --max-rounds N` 显式指定；轮数上限一旦冻结不可在运行中改。
2. 建立工作区（已存在则不要重复初始化）：

   ```bash
   python recursive-evolver/checks/evolve_run.py init --slug <slug>
   ```

   工作区在 `foundry-run/<slug>/evolution/`；默认文件由脚本写出，不要手写或套用别的模板。
3. 写 `output-spec.json`：`carrier`（markdown/json/code/table/prose/text）、`audience`、`sections`（章节名数组）、`include`/`exclude`（`name`、`pattern` 正则、`min`、`weight`）、`measures`（`chars/words/lines/sections` 与 `<=/>=/==`）。没有 `exclude` 会有 Goodhart 警告。
4. 导入并审计：

   ```bash
   python recursive-evolver/checks/evolve_run.py spec import --file output-spec.json
   python recursive-evolver/checks/evolve_run.py spec audit
   ```

   - `REFUSE`：停下，向用户补问最多 3 个问题（载体、必含/禁含、合格与不合格样本），不得继续造判据。
   - `DERIVED`：契约成立但没有判据，进入 `modules/10-spec.md` 运行 `spec derive`。
   - `FULL`：契约与判据都存在，仍检查是否已冻结。
   - `CRITERIA_ONLY`：判据存在但契约不成立；补契约或放弃定向。

## 边界

- 不把“更有说服力/更专业”这类不可检形容词当判据；没有机械锚点（`rho_C0=0`）时不得进入迭代。
- 不伪造样本或确认；不修改 Prompt Foundry 其他文件；只写本工作区。
- 默认按最合理假设推进；只有必要材料缺失或不可逆时才一次最多问 3 个问题并给默认路径。
