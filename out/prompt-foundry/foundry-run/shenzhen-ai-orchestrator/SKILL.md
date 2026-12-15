---
name: shenzhen-ai-orchestrator
description: 交付物B。用于按需编排 DSH 从一个空目录生产《模拟城市：深圳AI之都》单机像素游戏（Windows/Android/Linux）：每阶段启动新的顶层会话，默认串行/按需并行，禁止会话内子代理，实时限制 token、工具调用与时长，带阶段门、修复会话与手动新会话降级。用户要求执行、继续、检查或调整该游戏项目，或要把复杂多阶段软件项目交给 DSH 受控执行时加载。加载本技能只获取编排说明，不会自动启动模型会话、修改 DSH profile 或消耗模型费用。
---

# 交付物B · 深圳AI之都编排器

**你不是这个游戏的实现者。** 你的职责是用本编排器把工作拆给**新的顶层会话**，监督门禁，读取证据，不把游戏生产塞进当前会话，也不在本会话里开一堆子代理代替执行。

## 第一原则（硬约束）

1. **不把全部工作放进一个会话**：每个阶段/修复由编排器用 `dsh --profile headless --json ... -` 启动**新顶层会话**（不带 `--session-id`），阶段之间只通过报告与 `handoffs/*.json` 交接。
2. **会话内子代理一律禁止**：不得调用 `subagent`、`subagent_fork`、`workflow`、`ralph`、`connector_subagent`，没有放开参数。原因：嵌套子代理的消耗不会完整进入父会话的事件流，无法严格记账。**多智能体 = 编排器另开的独立顶层会话**（例如并行的 60a/60b QA 双阶段、串行修复/返工），每个会话都计入自己的 token/工具/时长预算。检测到违规即终止并 blocked。
3. **token / 上下文有上限**：每个阶段有 prompt 字符上限、token 上限、工具调用上限、时长上限；自动模式解析 NDJSON 事件并实时终止越限会话。默认总会话数 24、总 token 3,500,000，全部可配置。
4. **不信任 worker 自报**：门禁由编排器独立重跑；你只看 `state.json`、`gates/`、报告与产物。失败由新会话修复，最多 2 次；最终验收失败触发有限返工。
5. **不造假、不降标准**：不得删改验收项来让门通过；缺产物时标记 blocked。B 自己不含游戏成品、APK 或 exe。

## 立即执行（冷启动）

先定位**技能根目录** `$B`（即本 `SKILL.md` 所在目录，含 `orchestrator.mjs`；skill 工具通常会在结果里给出 base directory）。在**用户项目目录**下执行，把运行目录建在用户项目里，不要把游戏源码写进技能目录：

```bash
# 0) 环境与 headless 可用性（不发起模型调用；不会打印密钥）
node "$B/orchestrator.mjs" doctor

# 1) 初始化一次独立运行（默认工作区为 <run>/workspace）
node "$B/orchestrator.mjs" init --run runs/shenzhen-ai-capital
# 若 DSH Desktop 已配置 OpenCode Go（凭据在 DSH 凭据存储里）：
node "$B/orchestrator.mjs" init --run runs/shenzhen-ai-capital --provider opencode-go

# 2A) 自动：每阶段新开 headless 顶层会话；默认串行，--jobs 2 仅并行独立 QA 组
node "$B/orchestrator.mjs" run --run runs/shenzhen-ai-capital

# 2B) 没有 headless 凭据时：为下一个阶段生成提示，由用户/你在新顶层会话执行
node "$B/orchestrator.mjs" next --run runs/shenzhen-ai-capital
# 执行完成后独立重跑门禁：
node "$B/orchestrator.mjs" gate --run runs/shenzhen-ai-capital --stage <id>

# 查看/恢复
node "$B/orchestrator.mjs" status --run runs/shenzhen-ai-capital
node "$B/orchestrator.mjs" unblock --run runs/shenzhen-ai-capital --stage <id>
```

- **自动模式需要**：可解析的 DSH CLI（`dsh` 在 PATH、`DSH_CLI`，或桌面环境的 `DSH_NODE_EXECUTABLE` + `DSH_INSTALL_DIR` 回退）+ headless 可用的模型凭据。随附 headless profile 默认不读取 GUI 保存的密钥；默认做法是设置 `DEEPSEEK_API_KEY`。**若用户在用 DSH Desktop 的 OpenCode Go**：用 `init --provider opencode-go` 创建运行，它会通过 `--patch` 让 headless 复用 DSH 凭据存储里已有的 `OPENCODE_GO_API_KEY`（不修改 DSH profile、不需要用户再给 key）；用 `doctor --run <run>` 确认 `autoReady: true`。没有凭据时不要强行 run；改用手动模式或先向用户说明。
- **手动模式**：`next` 会写出任务书并打印“新建顶层会话后粘贴”的启动语；用户手动新建顶层会话，完成后用 `gate` 校验。手动模式下编排器无法实时拦截子代理/token，这是已知边界，必须在向用户汇报时说明。
- **进度与恢复**：`status` 显示阶段、尝试、token 与阻塞原因；`state.json`、`reports/`、`handoffs/`、`logs/` 是唯一事实来源。不要依赖对话记忆。
- **成本提醒**：`auto` 会真实调用模型并产生费用；只有用户要求开始/继续生产时才执行 `run`。遇到成本守卫或预算不足时停止并汇报，不要擅自调高限额重试。
- **诊断**：没有 CLI → 手动模式；没有凭据 → 手动模式或让用户配置凭据；阶段 blocked → 看 gate 日志与 `unblock`；最终验收 FAIL 会触发 70→80→90 返工循环一次，耗尽后停止。

## 加载地图（渐进、按需）

不要预读全部文件。按当前需要只读一个入口：

- 需要总路由/文件说明 → `INDEX.md`
- 人类用户上手、安装、限制 → `START-HERE.md`
- 改阶段、门禁、预算、并行 → `orchestration/stages.json` 与 `config/orchestrator.config.json`
- 理解为什么这样编排、DSH 事实依据 → `docs/DESIGN_DECISIONS.md`、`docs/DSH_MECHANISMS.md`
- 成本与子代理控制细节 → `docs/COST_CONTROL.md`
- 运行/故障/修复手册 → `docs/RUNBOOK.md`
- 查看游戏要做什么（种子，不是成品） → `seed/PRODUCT_BRIEF.md`，按阶段再看其余种子
- 实现阶段任务书 → 只读编排器为当前阶段生成/选中的 `orchestration/prompts/<阶段>.md`，不要全部加载

## 交付物边界

- 本技能目录是**交付物B**：编排系统、阶段任务书、种子需求、门禁、测试与文档。
- 它**不是**游戏源码或可执行包。《模拟城市：深圳AI之都》的源码、Windows/Linux/Android 产物由 `run` 编排的后续顶层会话生产。
- 本技能不会修改 DSH profile、不会安装插件；`install-skill` 只是在项目 `.dsh/skills/` 或用户技能目录复制本套件，供 DSH 发现。
