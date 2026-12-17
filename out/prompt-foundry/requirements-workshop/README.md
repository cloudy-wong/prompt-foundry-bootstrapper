# Requirements Workshop（RW）

RW 是一个可直接由 DSH 执行的需求前置系统：它不直接开发项目，而是以“完整产物 C”为基准，对模糊需求做覆盖审计，补齐缺少的层次，并用确定性门禁阻止未闭合的缺口进入生产。

## 强制规则（不可跳过）

1. **输出位置**：默认运行根为 `output/`；接入 PF 时必须写入 `<PF>/requirements-workshop/output/rw-<slug>/`。每个 PF 运行一个独立目录，所有链接位置固定的需求、审计、报告和确认文件都在其中；不得把 PF run 的 `requirements/` 当作输出目录。
2. **PF 读取**：PF 只从 `requirements-workshop/output/rw-<slug>/requirements-pack.json` 读取需求，并核对同目录的 `RW_REPORT.md`、阶段确认记录（`CONFIRMATION-01/02/03-*`）、`CONFIRMATION.md`、`CONFIRMATION.json`。原始请求只作为输入副本留在 `foundry-run/<slug>/requirements/request.md`。
3. **执行过程中的关键点确认**：完整审计时，C 基线与范围、覆盖审计、补充需求与决策三个阶段必须在各自 gate 前，向用户完整展示该阶段全部关键点并取得确认；用 `--stage baseline|audit|closure --all-key-points` 记录，不得用最终一次简要确认替代。
4. **最终交付确认**：完成三个阶段确认后，最终结果仍须向用户完整展示全部关键点并确认；只有最终确认及全部阶段确认记录有效、`rw_confirm.py check` 退出 0，才可交给 PF 或继续生产。需求内容变化会使相关旧确认失效。

## 一句话使用

把工作目录设为 RW 根目录，准备一个请求文件 `<file>`，执行：

```bash
python checks/rw_run.py init --slug game-001 --request-file <file>
```

- 预检覆盖不足时，运行进入 `baseline → audit → closure` 三个阶段；按 `INDEX.md` 加载模块、写对应的 JSON，先完成该阶段全部关键点的用户确认，再逐阶段 `gate`。
- 预检已覆盖充分时，运行记录为 `SKIPPED`，不启动完整审计；`--force` 可强制完整审计。
- 完成后读取运行目录中的 `RW_REPORT.md` 与 `requirements-pack.json`，按“阶段关键点确认与最终确认”一节完成最终确认；未确认不得交给 PF 或下游继续生产。

## 运行产物

默认运行目录为 `output/<slug>/`（可用 `--runs-root` 改到其他位置；PF 接入时就是 `<PF>/requirements-workshop/output/rw-<slug>/`）。完整审计包含：

- `C_BASELINE.json` / `C_BASELINE.md`：完整产物 C 的层、维度、排除与校准。
- `COVERAGE.json` / `COVERAGE_MATRIX.md`：逐维度覆盖结论与缺口。
- `GAPS.md`：所有 `partial`/`missing` 及其闭合需求。
- `REQUIREMENTS.json` / `COMPLETED_REQUIREMENTS.md`：补齐后的可验收需求。
- `DECISIONS.json` / `DECISIONS_AND_ASSUMPTIONS.md`：假设与待确认问题。
- `requirements-pack.json`、`RW_REPORT.md`：给 PF/用户的机器可读与可读结论。
- `CONFIRMATION-01-baseline.*`、`CONFIRMATION-02-audit.*`、`CONFIRMATION-03-closure.*`：三个阶段各自的全部关键点确认稿与确认记录（`.md` / `.json`）；完整审计必须逐阶段确认。
- `CONFIRMATION.md`、`CONFIRMATION.json`：最终交付的全部关键点确认稿与确认记录；最终确认要求上述三个阶段确认均已完成且仍然有效。

`requirements-pack.json` 的 `gate.decision` 为 `PASS`（完整审计闭合）、`SKIPPED`（预检跳过）或 `BLOCK`（存在未闭合缺口；正常 gate 流程不应交付这种 pack）。

## 阶段关键点确认与最终确认

完整审计的每个关键阶段都必须单独确认。以 `baseline` 为例，写 `C_BASELINE.json` 后、运行 `gate` 前：

```bash
python checks/rw_confirm.py summary --stage baseline --slug <slug>
# 将 CONFIRMATION-01-baseline.md 的全部关键点完整展示给用户
python checks/rw_confirm.py confirm --stage baseline --all-key-points \
  --method conversation --evidence "用户明确确认 C 基线与范围全部关键点"
python checks/rw_confirm.py check --stage baseline --slug <slug>
python checks/rw_run.py gate --slug <slug>
```

`audit` 与 `closure` 阶段分别使用 `--stage audit`、`--stage closure`，其确认稿分别为 `CONFIRMATION-02-audit.md`、`CONFIRMATION-03-closure.md`。每个阶段都要展示该阶段全部关键点，不能只给摘要。阶段记录 `--all-key-points` 必须显式声明用户确认了全部关键点；前序阶段未确认或内容已变化时，后续阶段确认会失败。

三个阶段的确认完成后，运行完成后、交接给 PF/下游前执行最终确认：

```bash
python checks/rw_confirm.py summary --slug <slug>
# 将 CONFIRMATION.md 的全部关键点完整展示给用户
python checks/rw_confirm.py confirm --slug <slug> --all-key-points \
  --method conversation --evidence "用户明确确认最终需求全部关键点"
python checks/rw_confirm.py check --slug <slug>
```

- `summary` 生成/刷新对应阶段或最终的全部关键点确认稿，并在 JSON 中记录待确认状态、内容哈希与关键点数量。
- 用户明确确认全部关键点后才运行 `confirm`；`--method` 为 `conversation` 或 `document`，`--evidence` 写用户明确确认的依据。用户要求修改时用 `reject --note "<修改意见>"`；阶段修改使用 `--stage <stage>`，修订后重新确认受影响阶段及后续阶段，最终修改后重新最终确认。
- `check` 只在“当前内容与确认时哈希一致、状态为 confirmed、范围覆盖全部关键点”时退出 0；最终确认还要求三个执行阶段确认全部有效。需求包或相关源 JSON 变化后，旧确认自动失效。
- 阶段确认和最终确认都是流程证据，不替代语义评审；确认稿列出全部关键要点，完整需求原文与验收标准在 `requirements-pack.json` 和 `REQUIREMENTS.json`。

## 完整性基准

- `baselines/game.json`：游戏领域，包含设计与策划、美术与音频、程序与技术、UI/UX 与可玩性、测试与质保、运营与合规交接；UI/UX 与可玩性是独立层。
- `baselines/software.json`：软件/应用领域，含产品体验、架构、实现、质量、交付、运营。
- `baselines/general.json`：其他项目兜底。
- 每个基线维度的 `signals` 只用于预检分诊；进入完整审计后必须逐维度语义判断，不能因为命中关键词就标 covered。
- C 基线可动态新增维度、按规则排除维度并记录校准；不静默漏层。

## 确定性与自测

```bash
python checks/rw_run.py precheck --request-file examples/vague_game_request.md --json
python checks/rw_run.py selftest
python checks/rw_run.py verify --slug <slug>
python checks/rw_confirm.py --help
```

自测覆盖：领域加载、模糊请求触发、详细夹具不触发、骨架漏项拒绝、未闭合缺口拒绝、假设引用检查、渲染与跳过路径、接入器对陌生 05 模块的保护与幂等安装。`verify` 会从源 JSON 重算 Markdown 与 `requirements-pack.json` 并比对，能发现“只改源 JSON 不重新渲染”的漂移；这些检查仍只证明结构与门禁逻辑，不证明语义判断质量。

## 限制

- 预检是关键词分诊，可能误报或漏报；完整审计才是语义环节，`--force` 可纠正漏报。
- 门禁能检查覆盖矩阵完整性、缺口闭合、引用与假设字段；它不能证明每条需求在领域上绝对完备。
- 用户确认只能证明用户看到了当时的确认稿并作出决定，不替代独立的语义评审；确认后若需求包变化，必须重新确认。
- PF 自动触发依赖安装钩子后在真实 PF 运行中加载模块；见 `integration/PF_HOOK.md`。
