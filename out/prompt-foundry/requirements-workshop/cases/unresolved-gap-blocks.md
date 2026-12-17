# 用例 · 未闭合缺口阻塞

构造一个完整审计 run，使其 `COVERAGE.json` 至少有一个 `missing`/`partial` 维度。

期望：

- 若补全该维度的需求条目，`gate closure` 退出 0，报告/包生成；`verify` 退出 0。
- 若删除唯一的闭合需求或把其 `dimension_id` 改成别的维度，`gate closure` 或 `verify` 非 0，并明确指出该未闭合维度。
- 输出文档不会把 BLOCK 状态写成 PASS。
