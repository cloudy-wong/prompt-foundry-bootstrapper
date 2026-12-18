---
name: session-mesh
description: 按子系统/模块/内容分会话执行大型或带子系统的系统：主系统与每个子系统使用不同顶层会话，文件交接，固定流程用技能，会话计划/结果/启动证据由 checks/orchestrate.py 与 checks/dsh_session.py 校验；auto 模式让 DSH 自己新建顶层会话，manual 是显式未验证降级。系统需要按本协议把工作编排到新顶层会话时加载本技能；它只提供流程，不直接启动模型会话、不修改系统。
---

# Session Mesh 操作技能

本技能把稳定的会话网格流程从主入口中抽出。细节与字段以系统根目录的 `mesh/PROTOCOL.md` 为准；本技能只给操作顺序。

1. 读 `system/registry.json`，确认主入口、子系统与技能；`python checks/orchestrate.py registry` 必须退出 0。
2. 判定哪些工作必须交给子系统会话。主系统与每个子系统是不同顶层会话；主会话不加载子系统阶段模块、不替子系统执行命令。
3. 在 `foundry-run/<slug>/orchestration/plan.json` 写 MESH 计划：每个会话有 id、kind、brief、inputs、outputs、write_scope、acceptance、budget；子系统会话加 `system`、`entry`、`skills`，必要时 `path_base: "root"`。
4. 写每份自包含任务书到 `orchestration/sessions/<id>.md`，含目标、输入、输出、写范围、验收、预算、上下文、停机；引用技能路径而不是复制技能正文。
5. `init` → 先运行 `python checks/dsh_session.py doctor`；或 `python checks/orchestrate.py run <run_dir>`（auto：DSH 新建顶层会话、记录 session id/顶层会话头/工具纪律/预算并自动 record）。只有 DSH 不可用时才把 `launch` 设 manual，用 `next` 把启动语交用户新开顶层会话并 `record`。失败重试也是新顶层会话；不重用当前会话，不用会话内子代理。
6. 新会话用 `sync` 加入；不删除已有会话。上下文接近上限或已压缩一次就拆会话，不反复压缩。
7. 完成后 `check --complete`（auto 会重新验证升级后的启动证据）；再按系统自身阶段门验收。manual 必须写明“手动模式，未验证/未计量”。

固定流程（同一流程被多个会话复用）提取到 `skills/<id>/SKILL.md`，注册到 `registry.skills`，在任务书里引用；确定性判断交给脚本。
