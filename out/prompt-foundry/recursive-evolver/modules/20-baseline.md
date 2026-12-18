# 20 · P0（唯一允许的整篇生成）

> Load when: 判据已冻结，需要建立第 0 轮提示词并等待用户确认 P0。
> Reads: `criteria.json`、`criteria.lock.json`、`schema.json`、`invariants.json`、`config.json`、`templates/prompt.json`、任务输入。
> Produces: `prompt.json`、`history/r000.json`、`index.json`、`p0.pending`、账本 `baseline` 事件；用户确认后 `p0-ack` 与账本 `p0_ack` 事件。

## 动作

1. 读取 `schema.json` 被声明的槽位与角色，整篇写出 P0（槽位化 JSON），这是整个运行中唯一允许整篇生成的位置。形状见 `templates/prompt.json`：
   - `text` 槽位 `{ "text": "..." }`
   - `input_decl` 槽位 `{ "vars": {name: {type, required, desc}} }`
   - `procedure` 槽位 `{ "steps": [{id, text, uses, produces}] }`
   - `output_decl` 槽位 `{ "schema": {field: {type, desc}} }`
   - `rules` 槽位 `{ "rules": ["..."] }`
2. 提交基线：

   ```bash
   python recursive-evolver/checks/evolve_run.py baseline --file p0.json
   ```

   脚本会校验 C0/C1 与所有不变式；失败则按 `rejects` / `level` 最小修补后重试，不写盘。成功时写 `prompt.json`、`history/r000.json`、`index.json`、`p0.pending`，并在账本追加 `baseline` 事件。
3. **停下**，把 P0 全文展示给用户；不要在这一步之后继续调 `apply` 或 `score --write`。
4. 用户明确确认后运行：

   ```bash
   python recursive-evolver/checks/evolve_run.py p0-ack --evidence "<用户确认 P0 的依据>"
   ```

   `p0.pending` 存在期间 `apply` 与 `score --write` 都以退出码 3 拒绝；`p0-ack` 删除标记并写 `p0_ack` 账本事件。

## 边界

- P0 之后不得整篇重写；只允许经 `apply` 的单槽位补丁。
- `baseline` 会拒绝覆盖已有 `prompt.json`（确要重来加 `--force`，它会清空快照、记录、账本与成本状态）。
- 不代签用户确认，不把 `p0.pending` 当成已确认，不手改 `prompt.json` 绕过机械门。
