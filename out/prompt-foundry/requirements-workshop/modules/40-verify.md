> Load when: 运行 `stage=done`，需要交接、复核或发现 gate 失败后定位问题时。
> Reads: `RW_REPORT.md`、`requirements-pack.json`、`C_BASELINE.json`、`COVERAGE.json`、`REQUIREMENTS.json`、`DECISIONS.json`。
> Produces: 一份对调用者（PF 或用户）的诚实交接结论，以及交接前必须完成的阶段确认记录（`CONFIRMATION-01/02/03-*`）、最终 `CONFIRMATION.md` / `CONFIRMATION.json` 用户确认记录；不修改已完成审计，除非按失败项重跑受影响阶段。

## 复核清单

1. 运行 `python checks/rw_run.py verify --slug <slug>` 确认全链路仍然通过。verify 会从源 JSON 重算 Markdown 与 `requirements-pack.json` 并比对；若报“不一致”，重新运行 `render` 或补走对应 gate，不要把旧报告当当前结论。
2. 检查 `requirements-pack.json`：
   - `status` 是 `audited` 或 `blocked`（完整审计）或 `skipped`；
   - 完整审计的 `gate.decision` 应为 `PASS`，`unresolved_critical` 为空；
   - 若 `gate.decision=BLOCK`，向调用者明确阻塞项，不把审计当作通过。
3. 阅读 `RW_REPORT.md`，确认没有未闭合缺口、占位内容或自相矛盾的建议。
4. 若运行是 `SKIPPED`：只报告“预检覆盖充分，未做完整审计”，并给出 `PRECHECK.json` 的覆盖结论；不要声称做过完整审计。语义上仍不充分的，建议调用者用 `--force` 重跑。
5. 检查关键质量维度（游戏项目至少含 UI/UX 与可玩性）是否在基线、覆盖矩阵和需求中形成闭环；发现遗漏时回到 10–30 模块修复并重新 gate。

## 阶段关键点确认（交接前必须核验）

完整审计时，`baseline`、`audit`、`closure` 三个阶段都必须在各自 gate 前由用户确认全部关键点；对应记录为 `CONFIRMATION-01-baseline.*`、`CONFIRMATION-02-audit.*`、`CONFIRMATION-03-closure.*`。最终确认工具会拒绝绕过阶段确认的运行。

- 进入收尾前，三个阶段记录都必须为 `confirmed`，且与当前产物的哈希一致。可分别运行 `rw_confirm.py check --stage baseline|audit|closure --slug <slug>` 核验。
- 若某个阶段确认缺失、被驳回或已过期，不得只生成最终确认稿；回到对应阶段，按该阶段模块重新向用户完整展示、确认，再重新运行该阶段 gate。若内容变化影响后续阶段，后续阶段也必须重新确认。
- 最终一次确认不能替代阶段确认；不得只在 `CONFIRMATION.md` 里给简要摘要。

## 最终确认（交接前必须）

1. 生成/刷新最终确认稿：
   `python checks/rw_confirm.py summary --slug <slug>`
   这会写入运行目录的 `CONFIRMATION.md` 与 `CONFIRMATION.json`（状态通常为 `pending`；完整审计时同时列出三个阶段确认状态）。
2. 把 `CONFIRMATION.md` 完整展示给用户；如果直接在对话中展示，也必须完整列出全部关键点，不能只给摘要。至少包括所有补充需求及验收标准、假设、问题默认路径、C 基线与覆盖缺口、门禁结论和阶段确认状态。
3. 用户明确确认全部关键点后记录：
   `python checks/rw_confirm.py confirm --slug <slug> --all-key-points --method conversation|document --evidence "<用户明确确认全部关键点的依据>"`
   用户要求修改时用 `reject --note "<具体修改意见>"`，回到受影响阶段修订；若修改涉及阶段内容，该阶段确认会失效，必须重新确认受影响阶段及后续阶段，再重新 gate、重新生成最终确认稿并再次确认。未确认前不得交给 PF 或继续生产。
4. 交接前运行 `python checks/rw_confirm.py check --slug <slug>`，必须退出 0。`requirements-pack.json`、`C_BASELINE.json`、`COVERAGE.json`、`REQUIREMENTS.json`、`DECISIONS.json` 等变化会使相关旧确认失效，必须重新向用户确认。
5. 跳过型运行也要确认“接受跳过”；不得把 `SKIPPED` 的预检结论说成完整审计，也不得跳过用户确认。

## 交接格式

向 PF/用户返回：

- 运行目录与 `requirements-pack.json` 路径；
- 门禁结论（`PASS` / `SKIPPED` / `BLOCK`）及原因；
- 覆盖摘要（维度数、covered/partial/missing、缺口数）；
- 关键补充项与需确认假设（数量或路径）；
- 阶段确认结论（baseline/audit/closure 是否均已 confirmed）与对应文件路径；
- 最终用户确认结论与 `CONFIRMATION.json` 路径（未确认时明确写“仅待确认稿，未获确认”）；
- 下一步：PF 是否可继续生产，或必须先解决哪些阻塞/确认项。

不要用“已全面覆盖”代替具体证据；完整性的边界受领域骨架与本次请求范围限制。
