# 60 · 打包与交付

> Load when: 验证通过或已达停机条件，准备交付；LITE 纯回答时可只做最后答复核验。
> Reads: `BRIEF.md`、`EVAL.md`、`STATE.json`/`STATE.md`、最终文件、`templates/EVAL.md`、`checks/foundry_run.py`、`checks/run_checks.py`、ORCH/MESH 时 `checks/orchestrate.py` 与 `orchestration/`、`manifest.json` 结构。
> Produces: `foundry-run/<slug>/` 交付包（BRIEF.md、最终文件、manifest.json、EVAL.md、STATE.json/STATE.md；ORCH/MESH 另有 orchestration/ 计划、任务书、结果与状态）、给用户的交付说明；可执行交付的薄 `AGENTS.md` 或运行说明；`stage=done`、`status=done`。

## 打包

- `verify` gate 通过后进入 package 阶段：完成最终文件与 `manifest.json`/`EVAL.md`，运行 `python checks/foundry_run.py gate --slug <slug>`（package gate），通过后 `stage=done`、`status=done`。`STATE.json`/`STATE.md` 由控制器生成与更新，不要手改。
- 默认目录 `foundry-run/<slug>/`，包含：`BRIEF.md`、最终交付文件、`manifest.json`（name/version/文件清单/检查命令）、`EVAL.md`、`STATE.json`、`STATE.md`、`runtime.log.jsonl`（非 LITE 必需；LITE 文件交付视需要）。清单路径写相对路径，每个路径必须真实存在。
- 文件类交付包必须声明 `route`（缺失即失败）；非 LITE 交付必须包含写明“目标/当前阶段/下一步”的 `STATE.md`（`run_checks.py` 会检查），并至少登记一条可运行的 `task_checks`。META 交付还必须至少有一条声明了存在且非空的**可运行代码** `script` 的 `task_checks` 并已实际运行；只交目录结构与文档不算完成。
- ORCH 交付：`manifest.json` 写 `"execution_mode": "ORCH"` 与 `"orchestration": "orchestration/plan.json"`，文件清单包含 `orchestration/plan.json`、`orchestration/sessions/*.md`、`orchestration/results/*.json`（及 `launch/`、`state.json`，如存在）；`EVAL.md` 记每个会话 id/kind、串并联关系、启动方式（自动/手动）、实际检查命令与退出码、计量限制。`run_checks.py` 会调用 `orchestrate.py check --complete` 复验，未完成或有并行写冲突会失败。
- MESH 交付：`manifest.json` 写 `"execution_mode": "MESH"` 与 `"orchestration": "orchestration/plan.json"`，文件清单包含 `orchestration/plan.json`、`orchestration/sessions/*.md`、`orchestration/results/*.json`（及 `launch/`、`state.json`，如存在）；`EVAL.md` 记每个会话 id/kind/依赖、主系统与子系统分会话关系、启动方式、技能路径、实际检查命令与退出码、计量限制。`run_checks.py` 会调用 `orchestrate.py check --complete` 复验。
- 启动证据：auto 运行把 `orchestration/runs/<id>.json`（摘要：真实 session id、顶层会话头校验、token/工具计数、违规项）与 `<id>.jsonl`（原始 DSH 事件流）列入 manifest 文件清单；`EVAL.md` 记录每个会话的 DSH session id 与 `dsh_session.py verify` 结果。`launch=manual` 必须写明“手动、未验证/未计量”，不得伪造 auto 证据。
- META 继承：若产物含子系统或多阶段链，交付包内要有其 `mesh/PROTOCOL.md`、`checks/orchestrate.py`、`checks/dsh_session.py`、`config/dsh/` 覆盖层、`system/registry.json`、`skills/session-mesh/SKILL.md`、会话模板与入口标记，并在 `EVAL.md` 记录产物根 `orchestrate.py registry`、`selftest`、`dsh_session.py doctor/selftest` 与正反夹具的实际退出码。继承是否发生以实际文件与运行结果为准，不以“已继承”的文字声明为准。
- 交付包 `manifest.json` 最小形状：`{"name": "<包名>", "version": "1.0.0", "route": "BUILD", "entry": "report.md", "index": "report.md", "files": ["BRIEF.md", "EVAL.md", "STATE.json", "STATE.md", "report.md", "recompute.py"], "task_checks": [{"name": "复算关键数字", "command": "python recompute.py", "script": "recompute.py", "evidence": "python recompute.py"}], "checks": ["python checks/foundry_run.py verify --slug <slug>"]}`；其中 `files` 用检查器读取的键名，列出所有要检查的文件。文件类交付必须写 `route`（LITE/BUILD/FOUNDRY/META）；非 LITE 的交付必须带至少一条 `task_checks`（`name`、`command` 必填，`script` 路径必须存在，`evidence` 默认等于 command 且须出现在 `EVAL.md`）；META 的 `script` 必须是可运行代码文件。`run_checks.py` 默认只验证声明与记录；`gate` 会以 `--run-task-checks` 实际执行并写入结果，`verify` 供外部复核。检查器在 Prompt Foundry 根目录；若交付包自带检查器，改写为包内命令。
- 面向 Harness 的可执行交付：在交付根目录放薄的 `AGENTS.md`（指向其入口/INDEX 的加载说明）与运行说明；不要把全部规则复制进入口。
- 交付包不放占位、空章节或失效链接；依赖要声明；不写入无关的草稿与临时大日志。
- `foundry-run/` 组织规则：一次运行独占一个 `foundry-run/<slug>/` 子目录，`<slug>` 只用小写字母、数字和连字符，能概括任务且不复用已有目录；除版本库占位文件 `.gitkeep` 外，`foundry-run/` 顶层只放 `<slug>/` 子目录，不直接散落文件。运行目录顶层只放入口与核心交付文件（`BRIEF.md`、`EVAL.md`、`manifest.json`、`STATE.json`、`STATE.md`、`runtime.log.jsonl` 等）和按用途命名的子目录（如 `checks/`、`evidence/`、`orchestration/`、`templates/`）；脚本、测试、证据、素材、草稿分别归类，不用 `new/`、`temp/`、`final2/` 等含义不明的名称；完成前清理临时文件与缓存，不把大体积中间产物留在交付目录。

## 交付前检查

运行 `python checks/foundry_run.py gate --slug <slug>` 直到进入 `done`，再用 `python checks/foundry_run.py verify --slug <slug>` 独立复核；保留实际输出、退出码与结果，写入 `EVAL.md`。检查失败先修补，不把失败或未验证写成完成。用户需要运行代码时给出最短运行命令与依赖。

## 最终答复

给出：结果与位置（路径/文件）、`stage/status` 与最后一次 gate 的退出码、外部 `verify` 结果、实际运行的检查与结果、假设与未验证项、剩余风险、下一步（如有）。结论能对到证据。无法完成时给最强部分与缺口，不模糊带过。确实停机时先运行 `stop --slug <slug> --reason "<原因>"`；本轮结束且工作区根存在 `memory/` 时转 `modules/70-memory.md`。
