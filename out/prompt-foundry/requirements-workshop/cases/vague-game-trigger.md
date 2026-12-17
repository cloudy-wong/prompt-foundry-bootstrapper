# 用例 · 模糊游戏需求触发

输入：`examples/vague_game_request.md`。

期望：

- 判域为 `game`；预检返回 `RW_REQUIRED`；`critical_missing` 至少包含美术/技术/UI 与可玩性/测试/运营层中的多个维度。
- 完整审计生成 C 基线，且 UI/UX 与可玩性层不得缺失。
- 覆盖矩阵中每个维度都有状态；所有缺失/部分缺口被需求条目闭合。
- 最终 `requirements-pack.json` 的 `gate.decision=PASS`，`unresolved_critical=[]`；UI 质量与可玩性相关缺口有对应需求。
