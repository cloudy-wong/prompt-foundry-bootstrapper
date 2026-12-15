# 60 · 打包与交付

> Load when: 验证通过或已达停机条件，准备交付；LITE 纯回答时可只做最后答复核验。
> Reads: `BRIEF.md`、`EVAL.md`、`STATE.md`、最终文件、`templates/EVAL.md`、`checks/run_checks.py`、`manifest.json` 结构。
> Produces: `foundry-run/<slug>/` 交付包（BRIEF.md、最终文件、manifest.json、EVAL.md、STATE.md）、给用户的交付说明；可执行交付的薄 `AGENTS.md` 或运行说明。

## 打包

- 默认目录 `foundry-run/<slug>/`，包含：`BRIEF.md`、最终交付文件、`manifest.json`（name/version/文件清单/检查命令）、`EVAL.md`，必要时 `STATE.md`。清单路径写相对路径，每个路径必须真实存在。
- 交付包 `manifest.json` 最小形状：`{"name": "<包名>", "version": "1.0.0", "route": "BUILD", "entry": "report.md", "index": "report.md", "files": ["BRIEF.md", "EVAL.md", "report.md", "recompute.py"], "task_checks": [{"name": "复算关键数字", "command": "python recompute.py", "script": "recompute.py", "evidence": "python recompute.py"}], "checks": ["python checks/run_checks.py foundry-run/<slug>"]}`；其中 `files` 用检查器读取的键名，列出所有要检查的文件。文件类交付必须写 `route`（LITE/BUILD/FOUNDRY/META）；非 LITE 的交付必须带至少一条 `task_checks`（`name`、`command` 必填，`script` 路径必须存在，`evidence` 默认等于 command 且须出现在 `EVAL.md`）。默认 `run_checks.py` 只验证声明与记录，不执行这些命令；对可信交付包可显式加 `--run-task-checks` 执行并取得退出码。实际运行与退出码由 `modules/40-verify.md` 负责，并写入 `EVAL.md`。检查器在 Prompt Foundry 根目录；若交付包自带检查器，改写为包内命令。
- 面向 Harness 的可执行交付：在交付根目录放薄的 `AGENTS.md`（指向其入口/INDEX 的加载说明）与运行说明；不要把全部规则复制进入口。
- 交付包不放占位、空章节或失效链接；依赖要声明；不写入无关的草稿与临时大日志。

## 交付前检查

运行 `python checks/run_checks.py <run_dir>` 与任务专属检查/测试，保留实际输出与退出码并写入 `EVAL.md`。检查失败先修补，不把失败或未验证写成完成。用户需要运行代码时给出最短运行命令与依赖。

## 最终答复

给出：结果与位置（路径/文件）、实际运行的检查与结果、假设与未验证项、剩余风险、下一步（如有）。结论能对到证据。无法完成时给最强部分与缺口，不模糊带过。更新 `STATE.md`；本轮结束且工作区根存在 `memory/` 时转 `modules/70-memory.md`。
