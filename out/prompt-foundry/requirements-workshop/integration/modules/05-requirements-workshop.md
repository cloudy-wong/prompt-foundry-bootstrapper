<!-- RW-PF-MODULE:05 -->
# 05 · 需求子系统（Requirements Workshop, RW）前置门

> Load when: 本次请求是项目开发类（游戏、应用、软件系统、内容/硬件等有多个产物层的项目），在主系统 `init` 之后、写 `BRIEF.md` 之前。
> Reads: `system/registry.json`、`modules/12-subsystems.md`、`mesh/PROTOCOL.md`、`requirements-workshop/output/rw-<slug>/` 下的交接文件、用户原始请求。
> Produces: `foundry-run/<slug>/requirements/request.md`（输入副本）；RW 子系统会话的计划/任务书/结果；`BRIEF.md` 中的 RW 门禁结论与确认摘要。

## 定位：RW 是子系统，不是主会话的内联步骤

- 主系统（Prompt Foundry）与 RW 是**不同顶层会话**：主会话不加载 RW 阶段模块、不运行 `rw_run.py`/`rw_confirm.py` 的阶段推进或确认命令、不替 RW 写产物。
- RW 子系统会话由 `modules/12-subsystems.md` 的 MESH 计划创建（`kind=subsystem`、`system=requirements-workshop`、`entry=requirements-workshop/AGENTS.md`、`path_base=root`）。该会话自己读 `requirements-workshop/AGENTS.md` 与 `INDEX.md`，完成预检/审计/阶段确认/最终确认/gate/verify。
- 主会话只做三件事：保存原始请求副本；创建/记录 RW 会话并启动；核对 RW 交回的文件与确定性检查结果。完整 RW 规则在子系统自己的入口与 `INDEX.md`，不要复制进主会话。

## 主会话必须执行的顺序

1. 把用户原始请求原样保存为 `foundry-run/<slug>/requirements/request.md`（输入副本）。不要改写。
2. 以 `MESH` 建立运行（`foundry_run.py init ... --execution-mode MESH`），按 `templates/SESSION_PLAN.json` 写 `orchestration/plan.json` 与 RW 会话任务书（`templates/SESSION.md`，包含 `system`、`entry`、`skills`、`path_base`）。RW 会话的写范围是 `requirements-workshop/output/rw-<slug>/`（`path_base=root`），输出至少声明：
   - `requirements-workshop/output/rw-<slug>/requirements-pack.json`
   - `requirements-workshop/output/rw-<slug>/RW_REPORT.md`
   - `requirements-workshop/output/rw-<slug>/CONFIRMATION.json` 与 `CONFIRMATION.md`
   - 完整审计时还有阶段确认 `CONFIRMATION-01-baseline.*`、`CONFIRMATION-02-audit.*`、`CONFIRMATION-03-closure.*`
3. 运行 `python checks/orchestrate.py init <run_dir>` 与 `run <run_dir>`（auto：DSH 新建顶层会话并记录 session 证据；没有 DSH CLI/凭据时才显式 `launch=manual` 并用 `next` 交用户新开顶层会话）；主会话不代做 RW。会话结果由 `record` 登记（auto 需要 `orchestration/runs/<id>.json` 证据），失败重试是新的顶层会话；需要额外阶段/模块会话时追加计划并 `sync`。
4. 会话结束后主会话**只读交接文件**并做确定性核对：
   - `python requirements-workshop/checks/rw_confirm.py check --runs-root requirements-workshop/output --slug rw-<slug>` 必须退出 0；
   - `python requirements-workshop/checks/rw_run.py verify --runs-root requirements-workshop/output --slug rw-<slug>` 必须退出 0；
   - 读取 `requirements-pack.json` 的 `status`/`gate.decision` 与 `CONFIRMATION.json` 的确认状态：完整审计应为 `audited`、`PASS`，跳过型为 `skipped`、`SKIPPED` 且有“接受跳过”的最终确认。
5. 把以下内容并入 `BRIEF.md`（只给路径与摘要，不复制完整需求清单）：
   - `RW 门禁：PASS`（或 `SKIPPED`）
   - `RW 子系统会话：<session-id>，结果：orchestration/results/<session-id>.json`
   - 产物路径：`requirements-workshop/output/rw-<slug>/requirements-pack.json`；报告：`.../RW_REPORT.md`
   - 阶段确认与最终确认：`CONFIRMATION-01/02/03-*`（跳过型不适用）、`CONFIRMATION.json` 为 confirmed；用户确认记录来自 RW 会话，不由主会话代签。
   - 补齐需求的关键主题与必须由用户确认的假设/问题（如不可逆事项）。
6. 只有在门禁结论、有效 pack、确认记录、`rw_confirm.py check` 与 `rw_run.py verify` 均通过后，主会话才进入 `modules/10-contract.md` 写正式契约与后续生产；否则停在此阶段并写明阻塞，不得把未通过写成通过。

## 不变量与边界

- 输出只在 `requirements-workshop/output/rw-<slug>/`；`foundry-run/<slug>/requirements/` 只放原始请求副本。
- 阶段确认（baseline/audit/closure）与最终确认必须在 RW 子系统会话中由用户明确确认并记录；主会话不得用最终确认替代阶段确认，也不得伪造/代签确认。需求变化或用户驳回后旧确认失效，需由 RW 会话重新确认。
- 主会话不运行 RW 阶段推进命令、不修改 RW 产物；只读交接与运行确定性核对脚本。
- RW 会话失败/阻塞时：记录 `sessions` 结果状态与原因，按 `modules/12-subsystems.md` 重试或停机；主会话不内联接管。
- 纯回答、非项目开发或一句话决策不加载本模块；在 `BRIEF.md` 写“不适用 RW”及理由。

## 交接文件读取清单

`requirements-pack.json` → `RW_REPORT.md` → 阶段确认记录 → `CONFIRMATION.md` → `CONFIRMATION.json`。
`requirements-workshop/INDEX.md` 与各阶段命令属于 RW 子系统会话的运行细节；主会话在需要核对时才按路径读取，不预读。
