# 30 · 交接

> Load when: 校验通过，或已到达失败/预算停机条件，准备给用户最终说明时。
> Reads: `work/STATE.md`、`work/verify.json`、`work/SMOKE.md`、B 的文件树。
> Produces: 给用户的最终说明与 `work/STATE.md` 的结束记录

## 必须说清的内容

按这个顺序交付，不要长篇小说：

1. **产物位置**：`out/prompt-foundry/`；给出关键文件树（`AGENTS.md`、`INDEX.md`、`modules/`、`playbooks/`、`references/`、`checks/`、`CASES.md`、`manifest.json`、`README.md`）。
2. **校验结果**：实际运行的命令、退出码、通过项；若某检查没有执行，明确写“未验证”。
3. **B 怎么用**：把工作目录设为 `out/prompt-foundry/`，给 Harness 发一句需求（例如“按 AGENTS.md 执行：<需求>”）。B 会自动加载它需要的入口与模块。
4. **边界**：B 是渐进式系统，不是单一完整提示词；确定性检查由脚本承担；运行时用到的材料在 B 自己的目录内。
5. **剩余风险**：尚未覆盖的任务类型、无法验证项、需要用户确认的下一步。

不要把整个 B 的正文贴进最终回复；除非用户明确要求，只给路径和入口。不要把 A 当成 B 交付：A 是造厂套件，最终产物是 `out/prompt-foundry/`。

## 完成判定

只有 `modules/20-verify-repair.md` 的完成条件都满足，或明确记录了停机原因，才写“可交接”。未通过时用“部分完成 / 未验证”措辞，不用“已完成”。交接前更新 `work/STATE.md` 的最终状态。
