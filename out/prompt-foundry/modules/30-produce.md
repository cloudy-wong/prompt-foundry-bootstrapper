# 30 · 生产

> Load when: 契约与计划已就绪，要产出真实交付物；LITE 直接用本模块产出答案。
> Reads: `BRIEF.md`（如有；LITE 可用回答内等价小契约）、所选 `playbooks/<type>.md`（如有）、ORCH 时 `modules/15-orchestrate.md`，MESH 时 `modules/12-subsystems.md`，两者都读 `orchestration/plan.json`、`templates/EVAL.md`（仅结构，需要时）、已选候选与证据计划（如有）、`STATE.md`（如有）。
> Produces: 真实成品（文件类默认写入 `foundry-run/<slug>/`；LITE 纯回答直接给出）、ORCH/MESH 的会话结果与集成产物、证据台账、状态记录（如有/更新）、待验证清单。

## 开始前

每个阶段开始先重读 `STATE.md`（如有）的“目标 / 当前阶段 / 下一步”与 `BRIEF.md`（如有）的硬要求（复述防漂移），结束再更新。只加载当前阶段高信号材料；不把全部历史、参考、模板塞进上下文。最小充分上下文优先。

## 制作

- 按 BRIEF（或 LITE 的等价小契约）的 M/T 与匹配的 playbook 产出完整成品：文档写完整，代码可运行并实际运行，数据可复算，提示词系统按 `playbooks/prompt-system.md` 模块化并带可运行机制。不能只给方案、骨架、文档结构或“你可以这样做”。
- 文件类交付默认写到 `foundry-run/<slug>/`；文件名与 BRIEF 一致；LITE 直接回答不强行造文件；不写占位、空章节、悬空链接。
- 需要外部事实但无工具/网络时，明确标“未核验”，给出可执行核验步骤，不编造。
- 落选候选若影响成品选择，在 `EVAL.md` 或交付说明记一句理由。

## ORCH：外部会话执行

- 按 `orchestration/plan.json`（默认 `launch=auto`）运行 `python checks/orchestrate.py run <run_dir>`：控制器用 `checks/dsh_session.py` 启动**新的 DSH 顶层会话**（不传 `--session-id`），按拓扑并行启动 ready 会话、捕获真实 session id 与 token/工具计数，并自动 `record` 结果；`orchestrate.py run` 内部会校验顶层会话头并重跑 `check --complete`。
- 只有 DSH CLI/凭据不可用时才用 `manual`：计划显式写 `"launch": "manual"`，运行 `next` 生成启动语交用户新开顶层会话并 `record`；`EVAL.md` 必须写“手动模式，未验证/未计量”。不能把 manual 写成 auto 或已验证。
- 每个会话结束（无论成功/失败）都运行 `orchestrate.py record <run_dir> --session <id> --status ... --result orchestration/results/<id>.json`；结果 JSON 含真实检查命令与退出码。失败/重试由 `next` 产生新会话，不重用旧会话上下文。
- 主会话只读结果摘要、证据与必要片段，不把全部原始产物读入上下文；集成到最终交付文件后重新运行受影响检查。所有会话 done 并运行 `orchestrate.py check <run_dir> --complete` 通过后，才运行 produce gate。
- 不在 worker 内再启动外部会话/子代理，不用会话内子代理替代外部编排；不绕过 `orchestrate.py` 手写状态。
- 自动启动的 worker 不加载工作区 AGENTS（worker overlay 关闭主协议指令），只按任务书执行；worker 内不得再跑 DSH 会话或嵌套 agent。

## MESH：子系统分会话

- 按 `orchestration/plan.json`（`mode=MESH`）优先用 `orchestrate.py run <run_dir>`（auto）启动 ready 会话；`kind=subsystem` 的会话在 DSH 新建的顶层会话按 `system/registry.json` 的 `entry` 执行，主会话不读/不执行子系统的阶段模块；`kind=module/content` 会话按任务书入口加载。manual 降级规则同 ORCH。
- 每个会话只读任务书列出的输入与技能路径，写范围互斥；结束用 `record` 登记结果；失败用新会话重试；新增会话追加计划、写任务书后 `sync`，不删除已完成会话。
- 主会话只读会话结果、交接产物与必要片段，不把子系统全部过程读入上下文；固定流程复用 ≥2 次时提取到 `skills/<id>/SKILL.md` 并登记 `system/registry.json`。全部会话 done 且 `orchestrate.py check <run_dir> --complete` 通过后才运行 produce gate。

## 证据台账

维护“主张 → 来源/文件/命令/时间”：数据数字对应复算命令，引用对应可查来源，测试对应实际命令与退出码。改动某事实就更新台账；不把假设写成事实；时间敏感内容标日期。无来源的结论降级为假设或删除。

## 上下文、错误与轨迹

- 上下文压缩：重复日志压成结论与路径，**决策、边界、未决问题、失败原因不能压掉**。
- 错误压缩：错误转成“失败项 + 关键原因 + 下一步”，不倾倒整份日志；大输出写文件并保留路径。
- 有限重试：只对瞬时工具错误重试；确定性检查失败交 `modules/50-repair.md`。
- 最小轨迹/可观测性：控制器的 `STATE.json`/`runtime.log.jsonl` 记录阶段与 gate；在 `EVAL.md` 记加载过的模块、关键命令、验收项、失败与修补；不导出隐藏推理。

## 结束

产出真实成品后运行 `python checks/foundry_run.py gate --slug <slug>`（produce gate）；退出 0 才进入 verify。把仍待验证的项列给 `modules/40-verify.md`。LITE 至少做一次轻量核验（事实边界、可直接使用性），不需要多代理或重读整套参考。
