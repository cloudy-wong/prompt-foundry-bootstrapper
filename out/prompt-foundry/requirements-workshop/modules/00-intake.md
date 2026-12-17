> Load when: 收到项目需求、尚未创建 RW 运行，或需要判断是否应运行完整审计时。
> Reads: `AGENTS.md`、`INDEX.md`、请求原文。
> Produces: 一个 RW 运行目录（`STATE.json`、`REQUEST.md`、`PRECHECK.*`）；门禁决策交给调用者。

## 做什么

1. **保存原始请求**：把用户原文（含平台、交付目标、约束和所有已有描述）保存成请求文件。不要先把它改写成“更完整”的需求，否则后续无法审计原始缺口。若 PF 已保存请求，直接使用它的路径。
2. **判断领域**：游戏、软件/应用、其他分别对应 `game`、`software`、`general`。只有用户明确指定领域时才传 `--domain`；否则让预检自动判域。拿不准时保留自动判域，并在后续 C 基线中校正。
3. **创建运行**：
   `python checks/rw_run.py init --slug <slug> --request-file <file>`
   - 默认生成到本 RW 的 `output/<slug>/`。若调用者是 PF，使用 `--runs-root <PF>/requirements-workshop/output`，slug 用 `rw-<pf-slug>`，生成物集中到 `<PF>/requirements-workshop/output/rw-<pf-slug>/`；原始请求可保留为 `foundry-run/<pf-slug>/requirements/request.md` 输入副本。
   - 只有调用者明确要求“即使覆盖足够也做完整审计”时才加 `--force`。
   - `init` 会写预检 JSON/Markdown。若预检结论不是 `RW_REQUIRED` 且未强制，运行已经 `done`，此时向调用者报告 `SKIPPED`、查看 `requirements-pack.json`，不要继续造审计层；跳过型无需阶段确认，但交接前仍要运行最终 `summary`，向用户完整展示预检覆盖与跳过依据，并确认“接受跳过”（最终确认同样必须加 `--all-key-points`）。
4. **预检要求完整审计时**（`RW_REQUIRED` 或 `--force`）：读 `PRECHECK.json` 的 `critical_missing`、`missing` 和 `dynamic_hints`，作为下一阶段的输入；加载 `modules/10-baseline.md`。完整审计的 baseline、audit、closure 每个阶段都必须在 gate 前完成该阶段全部关键点的用户确认，不能用最终一次确认替代。

## 注意

- 不要因为预检显示某些关键词命中就认为该维度已覆盖；预检只用于触发判断。
- 不要改写原始请求文件。审计通过 `COVERAGE.json` 的 `evidence` 字段引用原话。
- 运行目录已存在时 `init` 会拒绝覆盖；换一个 slug 或由用户确认清理，不要绕过。
