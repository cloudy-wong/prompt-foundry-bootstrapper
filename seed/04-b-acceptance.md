# 04 · B 的验收

验收分三层：机械检查、行为/逻辑检查、质量审查。任何确定性能判定的项目，先由脚本检查；模型只负责语义与设计审查。

## 1. A 的验收

A 必须自身完整、可执行、可维护：

- `checks/verify_a.py` 通过：入口、路由、模块、seed、模板、检查脚本齐全，加载头和文档边界符合要求，没有把 A 写成单一完整提示词。
- `checks/verify_b.py` 存在并可运行；它检查 B 的结构与合同。
- 文档里给出的命令都可以实际执行；没有未声明的依赖。
- A 只写 `out/` 与 `work/`；造厂过程没有改本套件（除任务允许的 `out/`、`work/` 外）。
- 交付说明能让一个没看过 A 的人用一句话启动 B。

## 2. B 的机械验收（必须全过）

在 A 根目录运行：

```bash
python checks/verify_b.py out/prompt-foundry
```

对应的验收项：

1. B 根目录存在且为目录；
2. 必需文件齐全：`AGENTS.md`、`INDEX.md`、`README.md`、`CASES.md`、`manifest.json`、阶段模块（含 `15-orchestrate.md`）、4 个 playbook、`references/paper-methods.md`、`templates/BRIEF.md`、`templates/EVAL.md`、`templates/ORCH_PLAN.json`、`templates/SESSION.md`、`templates/SESSION_RESULT.json`、`checks/run_checks.py`、`checks/foundry_run.py`、`checks/orchestrate.py`；
3. 常驻预算：`AGENTS.md ≤ 2500` 字符，`INDEX.md ≤ 3500` 字符，合计 ≤ 5000 字符；
4. 每个 `modules/*.md` 与 `playbooks/*.md` 的头部含 `Load when:`、`Reads:`、`Produces:`；模块/playbook 不超过 7000 字符；
5. `INDEX.md` 为每个阶段模块与 playbook 写了加载条件；
6. 行为关键词分布在各模块/playbook 中：一句话入口、零提问默认、最多 3 个问题、LITE/BUILD/FOUNDRY/META、BRIEF/验收测试、候选、Pareto/择优、独立验证、局部修补、不整篇重写、预算/停机、人类确认、记忆、元层、断点续跑、失败处理；
7. `references/paper-methods.md` 覆盖全部 22 篇论文，且包含借用机制/边界的区分；
8. `CASES.md` 至少覆盖模糊、清晰、对抗三个用例；
9. B 用户文档中不出现对 A 的 `seed/`、`ROUTER.md`、`modules/00-builder-contract.md` 的依赖；B 自包含；
10. `manifest.json` 可解析，至少含 `name/version/entry/index/files/checks`，且 `files` 列出的路径存在；
11. 没有占位符、空文件、悬空内部链接或名为 `PROMPT.md`/`SYSTEM.md` 的单一主提示词文件；
12. `checks/run_checks.py` 可编译，实际运行 `--help` 退出码为 0；
13. 外部模式增量已落在 B 中：单写者/子代理共享上下文、上下文压缩与复述（状态文件）、预检护栏、错误压缩、有限重试、最小轨迹、显式控制流；不能只写在 A 的设计文档里。
14. B 的用户文档（`AGENTS.md`、`INDEX.md`、`README.md`、`CASES.md`）不含构建路径 `out/prompt-foundry`，不含“构建方/构建者/造厂”等构建语境，也不含构建验收报告；用户可以把 B 整体搬走而不改文档。
15. B 入口明确声明“运行协议而非文档模板”与首个可观察动作（判定路由、写 `STATE.md`），并明确禁止把目录结构仿制成交付物模板；`prompt-system` playbook 要求可运行机制与实际运行证据；B 的 `run_checks.py` 强制要求 `manifest.route`，对非 LITE 交付强制检查 `STATE.md` 的“目标/当前阶段/下一步”，对 META 交付强制至少一条带可运行代码 `script`（非 `.md`/`.txt`）的 `task_checks`（由 `checks/verify_b.py` 的夹具检查证明）。
16. B 提供 `checks/foundry_run.py` 运行控制器：`--help` 退出 0，`selftest` 在临时工作区通过并覆盖负例/变异（阶段顺序、缺失产物、任务检查失败、文档冒充脚本、篡改后降级、route/execution_mode 不一致与直接改 STATE.json、重复候选、ORCH 未完成、外部 verify）；入口与模块使用 `init/candidate/gate/verify`，完成条件是 `stage=done`、`status=done`（由 `checks/verify_b.py` 实际运行证明）。
17. B 支持 `SOLO/ORCH` 执行模式，提供 `modules/15-orchestrate.md`、`checks/orchestrate.py` 与 ORCH 模板；`orchestrate.py --help` 退出 0，`selftest` 通过并覆盖正反例；ORCH 交付的 `manifest.json` 写 `execution_mode="ORCH"` 与 `orchestration` 路径，`run_checks.py` 调用 `orchestrate.py check --complete` 复验（由 `checks/verify_b.py` 实际运行证明）。

`checks/verify_b.py` 会把结果打印出来；把该输出保存到 `work/verify.json`。若脚本失败，按 `modules/20-verify-repair.md` 局部修补，不修改校验器来让检查通过。

验收脚本还会用夹具证明：缺少 `manifest.route`、非 LITE 交付缺少 `STATE.md`、META 交付缺少可运行 `script` 或把文档文件当作 `script` 时，B 的 `run_checks.py` 必须拒绝。

## 3. B 的检查脚本验收

B 的 `checks/run_checks.py` 必须真的能检查交付包，而不只是摆设：

1. 运行 `python out/prompt-foundry/checks/run_checks.py --help`，退出码 0；
2. 在 `work/check-fixture/valid/` 造一个最小有效包：`BRIEF.md`（含 `T1`）、`EVAL.md`（含 `T1`）、`manifest.json`（声明 `"route": "LITE"` 并列出 `report.md`）、非空 `report.md`；运行 `python .../run_checks.py work/check-fixture/valid/`，应退出 0；
3. 复制一份到 `work/check-fixture/invalid/` 并删掉 `report.md`（或加入一个占位），再运行，应退出非 0 且打印失败原因；另验证无 `route`、非 LITE 无 `STATE.md`、META 的 `script` 指向 `.md` 均被拒绝；
4. 记录两次结果到 `work/verify.json`。失败时修 B 的脚本，不改判据。

这是对 B 继承“确定性检查脚本化”的硬验收；不要只写“已支持”。

运行控制器的硬验收：

1. `python out/prompt-foundry/checks/foundry_run.py --help` 退出 0；
2. `python out/prompt-foundry/checks/foundry_run.py selftest` 退出 0，输出负例/变异用例数；
3. `python out/prompt-foundry/checks/orchestrate.py --help` 退出 0；`python out/prompt-foundry/checks/orchestrate.py selftest` 退出 0；
4. 至少实际走一次临时工作区的 `init → gate → candidate → gate → produce → gate → verify → gate → package → gate → done → verify`；若环境/预算无法全流程，就运行 `selftest` 并如实记录覆盖范围；
5. 不得手写 `STATE.json` 伪造通过；把真实输出与退出码写入 `work/verify.json`。

## 4. 行为验收（逻辑试跑）

按 `seed/05-test-cases.md` 对 B 推演每个用例：

- 路由是否合理；
- 会加载哪些模块/playbook；
- 交付契约与验收测试是什么；
- 需要哪些证据/工具，缺失时如何降级；
- 是否有明显违反“零提问默认、真实交付、独立验证、停机”的地方。

在 `work/SMOKE.md` 记下推演结论。**逻辑试跑不等于实际执行**；如果实际运行了某个用例，要注明运行范围、结果与未运行部分。不要把推演写成真实测试。

## 5. 质量审查（模型/人）

按以下问题复审 B（至少一次独立视角）：

- 入口是否足够薄？是否存在一个文件在事实上包含了全部系统？
- 模块/playbook 的触发条件是否清晰，会不会加载后仍不知道下一步？
- “一句话入口”是否真的能在缺失细节时推进，而不是先问用户一堆问题？
- 验证是否独立？脚本与模型判断是否分工清楚？
- 失败后是否只做局部修补，是否有停机上限？
- 记忆是不是数据而不是指令？会不会把错误固化？
- 边界是否诚实，是否把论文里的方法过度外推？
- 如果 B 要生产提示词系统，它是否继承渐进式结构，而不是给一条完整提示词？
- 如果有人只仿照 A/B 的文件结构整理了一组文档、没有运行机制与证据，B 会不会误判为完成？B 的入口与检查器是否能拦住并转入真实执行？
- 运行控制器是否真的管理阶段、实际执行任务检查、能拒绝篡改后的交付？外部 `verify` 是否在会话外重新执行而不是相信 `EVAL.md` 的自述？`selftest` 的负例/变异是否真的会失败？
- ORCH 是否真的用外部顶层会话、落盘计划/任务书/结果、写范围互斥、有独立 verify 会话？是否用会话内子代理或 worker 嵌套编排冒充外部编排？`orchestrate.py check --complete` 与 `run_checks.py` 是否真的能拒绝未完成/伪造结果的编排？
- 它是否真的执行单写者与上下文纪律，而不是把所有工作交给并行代理？上下文压缩是否保留决策与失败？
- 它是否使用预检护栏、错误压缩、有限重试和最小轨迹？这些确定性步骤是否有脚本或明确记录？
- 它是否完全自包含：能否整体搬走后直接使用，没有引用 A 的构建路径、构建方或构建验收过程？

发现问题按局部修补处理；严重问题未解决时不能交接。最终交付说明必须写明哪些是机械通过、哪些是逻辑推演、哪些未验证。
