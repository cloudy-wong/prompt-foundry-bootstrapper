# Session Mesh · 子系统分会话编排协议

> 本文件是可移植的会话编排协议。任何包含子系统、模块化阶段或长任务链的提示词系统都可以原样继承它；它不依赖 Prompt Foundry 的目录布局。运行时规则以本文件与 `checks/orchestrate.py` 为准。

## 1. 目的与核心规则

一个系统的不同组成部分不应挤在同一个会话语境里。会话网格（Session Mesh，执行模式 `MESH`）规定：

- **主系统与每个子系统使用不同的顶层会话**。主会话只做路由、契约、计划、集成与验收；子系统在自己的会话里运行自己的入口与检查。
- **每个会话按子系统、模块、内容或阶段组织**。一个会话只承担一个有界目标；需要时增加新会话（同子系统多阶段、按模块、按内容分片、独立验证或集成）。
- **上下文靠文件交接，不靠对话记忆**。每个会话只读任务书列出的输入与技能，只写声明的写范围；上游结果落盘后下游只读交接摘要与必要片段。
- **固定不变的部分提取为技能**。稳定流程、查表规则、命令清单放到 `skills/<id>/SKILL.md`（frontmatter 含 `name`、`description`），在任务书里引用路径按需加载；技能不复制任务数据，也不替代确定性脚本。
- **禁止用会话内子代理冒充外部会话**。每个会话是新的顶层会话；会话内不得再嵌套启动会话或子代理。需要扩容时写进结果 JSON 的 `issues`，由主会话用 `sync` 增加会话。
- **手动模式如实计量**。无法自动启动/计量时，把启动语交用户在新顶层会话执行，并在结果或记录里写“手动模式，未计量”。

## 2. 系统注册表

系统根目录的 `system/registry.json` 是唯一的系统清单：

```json
{
  "schema": 1,
  "name": "system-name",
  "main": {"id": "main", "entry": "AGENTS.md", "index": "INDEX.md"},
  "subsystems": [
    {"id": "sub-id", "entry": "sub/AGENTS.md", "index": "sub/INDEX.md", "trigger": "when to use", "handoff_out": ["sub/output/..."]}
  ],
  "skills": [{"id": "skill-id", "path": "skills/skill-id/SKILL.md"}],
  "policy": {"handoff": "file-only", "nested_subagents": false}
}
```

`entry` 与 `index` 必须存在；每个技能文件必须存在并可加载（SKILL.md 以 `---` frontmatter 开头，含 `name`、`description`）。用 `python checks/orchestrate.py registry` 校验。

## 3. 每次运行的会话计划

会话产物位于运行目录的 `orchestration/`，与 ORCH 共用同一控制器：

```text
foundry-run/<slug>/orchestration/
  plan.json                 # 会话、依赖、短任务书路径、输入/输出、写范围、技能、预算
  state.json                # 控制器维护；不要手改
  sessions/<id>.md          # 自包含任务书
  results/<id>.json         # 每个会话的结果
  launch/<id>.md            # next 生成的启动语
```

`plan.json` 字段：`schema=1`、`mode="MESH"`、`launch`（`auto` 默认；`manual` 是显式未验证降级）、`slug`、`main`（与注册表 main 一致）、`reason`、`budget.max_sessions`、`sessions[]`。每个会话：

- `id`、`kind`：`subsystem` | `module` | `content` | `work` | `verify` | `integrate`；
- `title`、`depends_on`、`brief`、`inputs`、`outputs`、`write_scope`、`acceptance`、`budget`（`max_attempts/max_tokens/max_tool_calls/max_seconds`）；
- 子系统会话另写 `system`（注册表子系统 id）、`entry`（与注册表一致）、`skills`（注册表技能路径列表）；
- `path_base` 默认 `"run"`（相对运行目录）；子系统输出在系统根下的，写 `"root"`（相对系统根）。
- 模块/内容会话写 `entry`（要加载的模块或入口文件）与可选 `skills`。

规则：`outputs` 必须落在 `write_scope` 内；并发（无依赖路径）会话写范围不得重叠；写范围不得触及 `BRIEF.md`、`EVAL.md`、`manifest.json`、`STATE.*`、`orchestration/` 控制文件；verify 会话必须依赖全部非 verify 会话，写范围与非 verify 会话不重叠。`sessions` 至少 1 个；`subsystem` 会话必须匹配注册表；含 `subsystem` 的 MESH 运行中主会话不得内联执行该子系统。

## 4. 生命周期命令

```bash
python checks/orchestrate.py registry
python checks/orchestrate.py init <run_dir>          # 校验 plan + 任务书，建 state
python checks/orchestrate.py run <run_dir>           # auto：用 DSH 新建顶层会话执行就绪会话并记录证据
python checks/orchestrate.py next <run_dir>          # manual：就绪会话与 launch/<id>.md 启动语
python checks/orchestrate.py record <run_dir> --session <id> --status done --result orchestration/results/<id>.json
python checks/orchestrate.py sync <run_dir>          # 计划追加会话后同步 state（不允许删会话）
python checks/orchestrate.py check <run_dir> --complete
python checks/orchestrate.py status <run_dir>
python checks/dsh_session.py doctor                  # 诊断 DSH CLI、provider 覆盖层、worker 覆盖层
```

主会话流程：注册/判定子系统 → 写 `plan.json` 与任务书 → `init` → **`run`（auto）**：`checks/dsh_session.py` 以 `dsh --profile headless --json`、**不传 `--session-id`** 的方式逐个/并行启动就绪会话，捕获真实 `sessionId`、token/工具计数与最终事件，再按结果调用 `record`。DSH 会话使用 `config/dsh/worker.overlay.yml`（关闭工作区 AGENTS 自动指令、禁用嵌套 agent 工具）和可选的 `opencode-go` 凭据覆盖层。失败重试是**新顶层会话**，直到 `max_attempts`；超限标 `blocked` 并停机。

`launch=auto` 时：`record` 要求 `orchestration/runs/<id>.json` 启动证据；done 记录要求 `launch_verified=true`；`check --complete` 会重新运行 `dsh_session.py verify`，确认（a）DSH 流给出 session id 且最终 turn 为 `completed`，（b）持久化会话头存在且 `delegationDepth=0`、无 `origin: subagent`/`parentSession`（证明是顶层会话而非子代理），（c）worker 的 `tool_call` 未出现 `subagent`/`subagent_fork`/`workflow`/`ralph`/`connector_subagent`，也未执行嵌套 DSH 会话命令，（d）token/工具调用未超出预算。没有 DSH 自动启动能力时，必须显式把 `launch` 设为 `manual`，用 `next` 交用户新开顶层会话；此时检查只报告 `manual-unverified`，token/工具/时长未计量，不能声称已验证。

## 5. 会话组织、拆分与技能

- **何时拆分**：上下文预计接近预算上限、已经发生过一次压缩、一个会话要串行多个长阶段、存在互不依赖的写范围、或需要另一个子系统时。小任务、强耦合决策、单文件改动不拆。
- **按什么拆**：子系统、模块/阶段、内容分片、验证、集成。每种会话写清目标、输入、输出、写范围、验收、预算、上下文与停机。
- **动态加会话**：把新会话加入 `plan.json`、写任务书、运行 `sync`，然后 `next`。不得删除已完成会话或改写历史结果。
- **技能提取**：同一稳定流程被两个以上会话使用时，提取到 `skills/<id>/SKILL.md`，注册到 `registry.skills`，在任务书“技能”一节列出路径。技能是可按需加载的薄程序，不是长文档；确定性判断仍交给脚本。
- **成本纪律**：主会话不读子系统全部模块；任务书只列必要输入；大日志留文件给路径；重复压缩说明该拆会话。不为了并行而并行。
- **worker 角色**：worker 是独立顶层会话，不是主系统；任务书是它的唯一权威。自动启动时工作区 AGENTS 指令被覆盖层关闭，防止 worker 误按主协议自行开新运行；worker 内不能再开会话或子代理。

## 6. 继承（产物复用同一编排）

包含子系统或长多阶段链的产物系统应继承本协议，而不是重写一套会话管理：

1. 复制本文件到产物的 `mesh/PROTOCOL.md`；
2. 复制 `checks/orchestrate.py`、`checks/dsh_session.py`、`config/dsh/` 的 worker/provider 覆盖层、`templates/` 中的会话模板与 `skills/session-mesh/SKILL.md`；
3. 在产物根写 `system/registry.json`（登记产物自己的主入口、子系统和技能）；
4. 在产物入口/索引用标记区块指向本协议与控制器，并让产物检查实际运行 `registry`、`selftest` 与会话夹具；
5. 验证：`python checks/orchestrate.py registry` 与 `selftest` 退出 0；缺注册表、缺技能、缺 verify 依赖等负例必须失败。

用 `python checks/orchestrate.py scaffold <target_root> --name <name> [--wire]` 可生成上述骨架（不覆盖已有文件，除非显式 `--force`）。

## 7. 边界

`launch=auto` 时，控制器实际启动 DSH 顶层会话，并以 DSH 的 `--json` 流与持久化会话头交叉验证 session id、`delegationDepth=0`、无 `origin=subagent`/`parentSession`；它还会检查工具调用事件、预算并在 worker 覆盖层禁用嵌套 agent 工具。因此它能证明“本次被记录的完成会话来自 DSH 新建的顶层会话”，而不只是计划自述。它仍不验证模型语义质量，也不保证 worker 写出的结果文件内容真实（这由独立验证与任务检查承担）。`launch=manual` 没有会话来源证据，检查明确标 `manual-unverified`，token/工具/时长未计量，必须在交付记录中写明。
