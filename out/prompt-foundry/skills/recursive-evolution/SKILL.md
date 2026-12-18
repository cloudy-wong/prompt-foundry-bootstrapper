---
name: recursive-evolution
description: 对提示词/工作流做判据驱动的递归演化：先写交付物契约并冻结判据，再建立 P0、逐轮单槽位补丁、按内容哈希评分、成本守卫、哈希链复核与归档。需要按 RMP-RE 机制优化提示词、又不允许绕过机械门时加载本技能；它只给操作顺序，不替代 recursive-evolver 子系统与 checks/evolve_run.py。
---

# Recursive Evolution 操作技能

细节以 `recursive-evolver/` 的入口、`README.md` 与 `checks/evolve_run.py --help` 为准；本技能只给稳定操作顺序。

1. 确认优化对象、输入 X、交付物契约 Y 与预算/轮数；在 Prompt Foundry 根运行 `python recursive-evolver/checks/evolve_run.py init --slug <slug>`。工作区在 `foundry-run/<slug>/evolution/`。
2. 写 `output-spec.json`（载体/章节/必含/禁含/量纲），依次 `spec import` → `spec audit` → `spec derive`；把判据完整展示给用户，确认后 `spec freeze --confirm --evidence "<依据>"`。
3. 写 P0 并 `baseline --file p0.json`；把 P0 全文展示给用户，确认后 `p0-ack --evidence "<依据>"`。
4. 每轮：`record` 写入本轮 C2/C3 评审（cid 必须是冻结判据 id）→ `score --write` 看 E/ΔE/停机；需要改稿时只提交一个槽位：`apply --slot NAME --file new_slot.json`；再 `check`、`diff`、`cost check`。不要绕过脚本改 `prompt.json`。
5. 停机（无严格改善/轮数上限/无改动/成本或预算耗尽）：`score --write` 后 `verify`；失败按 errors 最小修补，不改判据锁或账本。
6. 通过后 `history` 与 `archive`；把 `archive/REPORT.md`、`prompt.json`、`history.md`、`verify` 结果交回主会话（MESH 时写进结果 JSON）。

固定约束：整篇重写只在 P0；单槽位迭代；不伪造评审/确认/token；成本暂停后先向用户报告再 `cost ack`；不启动嵌套会话或子代理。
