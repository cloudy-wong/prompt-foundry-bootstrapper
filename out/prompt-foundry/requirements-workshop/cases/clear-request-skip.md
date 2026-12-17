# 用例 · 覆盖充分跳过

输入：`examples/sample_request_skip.md`。

期望：

- 预检不返回 `RW_REQUIRED`（可以是 `PASS` 或 `PASS_WITH_NOTES`）。
- `init` 不强制时直接标记 `status=done`，生成 `SKIPPED` pack 与报告。
- 报告明确说这是关键词预检结论，不是完整审计。
- 如加 `--force`，则仍可走完整审计。
