<!-- RW-PF-MODULE:05 -->
# 05 · 需求系统（Requirements Workshop, RW）前置门

> Load when: 本次请求是项目开发类（游戏、应用、软件系统、内容/硬件等有多个产物层的项目），且在 PF `init` 之后、写 `BRIEF.md` 之前。
> Reads: `requirements-workshop/AGENTS.md`、`requirements-workshop/INDEX.md`、`requirements-workshop/output/rw-<slug>/STATE.json`、用户原始请求、`requirements-workshop` 当前阶段模块。
> Produces: `requirements-workshop/output/rw-<slug>/` 下的 RW 运行、`requirements-pack.json`、`RW_REPORT.md`、阶段确认记录（`CONFIRMATION-01-baseline.*`、`CONFIRMATION-02-audit.*`、`CONFIRMATION-03-closure.*`）、最终 `CONFIRMATION.md`、`CONFIRMATION.json`；PF `BRIEF.md` 中的 RW 门禁结论与用户确认记录。

## 强制规则（不可跳过）

1. 所有生成内容写入 `requirements-workshop/output/rw-<slug>/`；每次 PF 运行一个独立目录，不把 PF run 的 `requirements/` 当作输出目录。
2. PF 只从该目录的 `requirements-pack.json` 读取需求，并核对 `RW_REPORT.md`、阶段确认记录（`CONFIRMATION-01/02/03-*`）、`CONFIRMATION.md`、`CONFIRMATION.json`；原始请求只作为输入副本留在 `foundry-run/<slug>/requirements/request.md`。
3. **执行过程中的关键点确认**：完整审计时，`baseline`、`audit`、`closure` 三个阶段都必须在各自 `gate` 前，向用户完整展示该阶段全部关键点，并让用户明确确认后记录 `--stage <stage> --all-key-points`；不得只给摘要，也不得用最终一次确认替代。
4. **最终交付确认**：最终交付前必须向用户完整展示最终 `CONFIRMATION.md` 的全部关键点并以 `--all-key-points` 记录最终确认；最终确认要求三个阶段确认全部完成且仍然有效。只有全部确认通过后才能进入 PF 合同/生产；未确认、被驳回或需求内容变化时不得继续，不得伪造确认。

## 必须先做的事

1. 把**用户原始请求**原样保存为 `foundry-run/<slug>/requirements/request.md`（输入副本）。不要先改写成“更完整”的版本，否则审计不到原始缺口。
2. 运行：

   ```bash
   python requirements-workshop/checks/rw_run.py init \
     --runs-root requirements-workshop/output \
     --slug rw-<slug> \
     --request-file foundry-run/<slug>/requirements/request.md
   ```

   - PF slug 为 `<slug>`；RW slug 用 `rw-<slug>`。生成内容集中到 `requirements-workshop/output/rw-<slug>/`，不要写到 PF run 的 `requirements/` 作为输出。
   - 只有用户明确要求“无论如何都完整审计”时才加 `--force`；只有用户明确指定领域时才加 `--domain game|software|general`。
3. 读取 `requirements-workshop/output/rw-<slug>/STATE.json` 与 `requirements-pack.json`：
   - `status=done` 且 pack 的 `status=skipped`：记录 `RW 门禁：SKIPPED`，引用 `PRECHECK.json` 的覆盖结论；仍需完成第 4 步的最终确认（确认接受跳过），不得称完整审计。
   - 当前 `stage` 为 `baseline`、`audit` 或 `closure`：按对应模块（10/20/30）完成本阶段产物；**先完成本阶段全部关键点确认，再运行 gate**。三个阶段分别做，顺序固定，不得跳过或合并：
     1. 写本阶段产物：`baseline` → `C_BASELINE.json`；`audit` → `COVERAGE.json`；`closure` → `REQUIREMENTS.json` 与 `DECISIONS.json`。
     2. 运行 `rw_confirm.py summary --stage <stage>` 生成/刷新阶段确认稿。
     3. 把 `CONFIRMATION-01-baseline.md` / `CONFIRMATION-02-audit.md` / `CONFIRMATION-03-closure.md` 中的**全部关键点**完整展示给用户。基线阶段包括全部层、维度、排除与校准；审计阶段包括全部覆盖行、证据与缺口；闭包阶段包括全部需求及验收标准、全部假设和全部问题默认路径。不得只给摘要。
     4. 用户明确确认本阶段全部关键点后，运行 `confirm --stage <stage> --all-key-points --method conversation|document --evidence "<用户明确确认本阶段全部关键点的依据>"`，再运行 `check --stage <stage>`；`check` 必须退出 0。
     5. 只有 `check --stage <stage>` 退出 0 后才运行 `rw_run.py gate`。gate 失败按要求修复；修复或用户要求修改导致阶段内容变化后，旧确认失效，必须重新 `summary`、完整展示、确认，再重新 gate。每个阶段都使用相同的 `--runs-root requirements-workshop/output` 与 `--slug rw-<slug>`。

     阶段确认命令模板：

     ```bash
     python requirements-workshop/checks/rw_confirm.py summary --stage <stage> \
       --runs-root requirements-workshop/output --slug rw-<slug>
     python requirements-workshop/checks/rw_confirm.py confirm --stage <stage> \
       --all-key-points --method conversation \
       --evidence "<用户明确确认本阶段全部关键点的原话或依据>" \
       --runs-root requirements-workshop/output --slug rw-<slug>
     python requirements-workshop/checks/rw_confirm.py check --stage <stage> \
       --runs-root requirements-workshop/output --slug rw-<slug>
     ```

   - 任何 RW gate 非 0：修复当前阶段；无法修复则停在这个 PF run，不得静默进入合同/生产。
4. 三个阶段都完成、闭包 gate 通过后（或跳过型运行 `init` 完成后），`requirements-pack.json` 应为 `status=audited`、`gate.decision=PASS`（或 `status=skipped`、`SKIPPED`）。**进入 PF 合同/生产前还必须取得用户对最终全部关键点的明确确认**：

   ```bash
   python requirements-workshop/checks/rw_confirm.py summary \
     --runs-root requirements-workshop/output --slug rw-<slug>
   ```

   - 完整审计时，先确认 `CONFIRMATION-01-baseline.*`、`CONFIRMATION-02-audit.*`、`CONFIRMATION-03-closure.*` 三个阶段均为 confirmed 且仍然有效；缺失或过期时回到对应阶段补做，不得只做最终确认。最终确认工具会强制校验阶段确认。
   - 把 `requirements-workshop/output/rw-<slug>/CONFIRMATION.md` 中的全部关键点完整展示给用户；如果直接在对话中展示，也必须完整列出，不能只给摘要。至少覆盖所有补充需求及验收标准、假设、问题默认路径、C 基线与覆盖缺口、门禁结论和阶段确认状态。
   - 只有用户明确同意全部关键点后，才记录最终确认：

     ```bash
     python requirements-workshop/checks/rw_confirm.py confirm \
       --all-key-points --method conversation \
       --evidence "<用户明确确认最终全部关键点的原话或依据>" \
       --runs-root requirements-workshop/output --slug rw-<slug>
     python requirements-workshop/checks/rw_confirm.py check \
       --runs-root requirements-workshop/output --slug rw-<slug>
     ```

     `check` 必须退出 0。`--method` 可用 `conversation` 或 `document`。
   - 用户要求修改时：阶段内容用 `reject --stage <stage> --note "<具体修改意见>"`，最终内容用 `reject --note "<具体修改意见>"`；修订受影响阶段，重新确认受影响阶段及后续阶段、重新 gate，再重新生成最终确认稿并再次向用户确认。未确认前不得继续。不得伪造确认或把 `pending` 说成已确认。
   - 需求包、`C_BASELINE.json`、`COVERAGE.json`、`REQUIREMENTS.json`、`DECISIONS.json` 等变化会使相关旧确认失效，必须重新确认。阶段确认不能被最终确认替代。

5. 确认完成后，把以下内容并入 PF `BRIEF.md`：
   - `RW 门禁：PASS`（或 `SKIPPED`）
   - `RW 产物：requirements-workshop/output/rw-<slug>/requirements-pack.json`；报告：`requirements-workshop/output/rw-<slug>/RW_REPORT.md`
   - `阶段确认：baseline / audit / closure 均已确认全部关键点`（跳过型运行写“不适用”）；路径：`requirements-workshop/output/rw-<slug>/CONFIRMATION-01-baseline.json` 等
   - `用户确认：已确认`；确认记录：`requirements-workshop/output/rw-<slug>/CONFIRMATION.json`（记录方式与依据摘要）
   - 补齐需求的关键主题（至少包含 UI/UX 质量与可玩性等由 C 基线圈出的缺口；不要把完整清单复制进 BRIEF，给路径与摘要即可）
   - 必须由用户确认的假设/问题；不得默认吞掉不可逆事项
6. 进入 PF 生产前运行：

   ```bash
   python requirements-workshop/checks/rw_run.py verify \
     --runs-root requirements-workshop/output --slug rw-<slug>
   ```

   非 0 时把 PF run 停在当前阶段，并在 BRIEF 中写明阻塞；不能把未通过作为已通过交付。

## PF 的规范读取路径

PF 后续只从以下位置读取当前需求，不从旧的 `foundry-run/<slug>/requirements/` 读取 RW 生成输出：

- 机器可读需求：`requirements-workshop/output/rw-<slug>/requirements-pack.json`
- 人类报告：`requirements-workshop/output/rw-<slug>/RW_REPORT.md`
- 阶段确认：`requirements-workshop/output/rw-<slug>/CONFIRMATION-01-baseline.json`、`CONFIRMATION-02-audit.json`、`CONFIRMATION-03-closure.json` 及其 `.md` 确认稿
- 用户确认：`requirements-workshop/output/rw-<slug>/CONFIRMATION.json` 与 `CONFIRMATION.md`
- 原始请求输入副本：`foundry-run/<slug>/requirements/request.md`

旧位置若仍存在 `requirements/rw-<slug>`，只能是安装/迁移时保留的兼容链接，不是规范输出位置。

## 语义要求

- 只有原始请求明确给出决定且能引用原话时才可标 `covered`；关键词命中不等于覆盖。
- 完整产物 C 采用“领域骨架 + 请求触发的动态维度 + 用户校正”；每个骨架维度必须纳入或带理由排除。
- 每个 `missing`/`partial` 维度都要有可验收需求；UI 质量、可玩性、测试与运营等层不能被“程序做完”掩盖。
- 预检 `PASS`/`PASS_WITH_NOTES` 只是跳过完整审计的触发判断，不是语义完备证明。怀疑仍有缺口时使用 `--force` 并记录原因。
- 阶段确认和最终确认都必须来自用户对当次全部关键点的明确同意；不得用沉默、最终一次简要确认或对未展示内容的默认同意代替。

## 非项目任务

纯回答、非项目开发或只需一句话决策的请求不加载本模块；在 BRIEF 中写“不适用 RW”及理由。
