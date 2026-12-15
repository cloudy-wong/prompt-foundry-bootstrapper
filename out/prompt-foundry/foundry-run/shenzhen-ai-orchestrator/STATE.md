# STATE · 交付物B（深圳AI之都编排系统）

## 目标

交付可渐进按需加载、由 DSH 执行即可生产《模拟城市：深圳AI之都》单机游戏的编排系统 B：按需新开顶层 headless 会话、多智能体通过独立顶层会话并行/串行（禁止会话内子代理）、成本守卫、阶段门与修复、种子需求、任务书、检查器与文档。

## 当前阶段

已交付（60-package 完成，40-verify 通过）。最终独立审查通过：Critical 0 / High 0 / Medium 1 / Low 4 / Info 4（见 `REVIEW_REPORT.md`；该报告为 06:10–06:12 的接入前快照）。**之后完成 OpenCode Go 接入增量**：`init --provider opencode-go` 可复用 DSH Desktop 已保存的 `OPENCODE_GO_API_KEY`，无需 `DEEPSEEK_API_KEY`，不修改 DSH profile。按用户要求**尚未启动真实生产**（未执行 `run`）。

## 路由与加载

- 路由：FOUNDRY
- 已加载：`AGENTS.md`、`INDEX.md`、`modules/00-intent.md`、`10-contract.md`、`20-plan.md`、`30-produce.md`、`40-verify.md`、`60-package.md`、`playbooks/code.md`、`templates/BRIEF.md`、`templates/EVAL.md`、`checks/run_checks.py`。
- DSH 事实：`dsh-doc` skill + 安装包内 `dsh`、`dsh-headless`、`dsh-permission-presets`、`dsh-fs-sandbox`、`dsh-sandbox-local`、`dsh-skill-filesystem`、`dsh-tool-skill` 的 README/源码；运行版本 0.2.3-alpha.4。
- 未加载：`modules/70-memory.md`（工作区根无 `memory/`）。

## 最终产物

- 入口：`SKILL.md`、`INDEX.md`、`START-HERE.md`、`README.md`、`AGENTS.md`。
- 编排：`orchestrator.mjs` + `lib/*.mjs`（12 阶段 DAG、新顶层 headless 会话、NDJSON 硬守卫、手动模式、最终返工循环、可配置并行组）。
- 阶段：`orchestration/stages.json`、`orchestration/prompts/` 12 张任务书 + `_protocol.md`。
- 需求种子：`seed/` 四份文件（星露谷气质像素美术、深圳 AI 之都玩法深度/广度、Windows/Android/Linux、T1–T10）。
- 校验：`checks/check-kit.mjs`（130 项）、`checks/verify-delivery.mjs`（core/full、PNG/归档/哈希/QA/验收/泄漏校验）。
- 测试：`tests/` 27 项（15 动态 + 12 套件），含假 DSH 全流程、并行、守卫、修复、手动、返工、验收锁定、过期证据、外部 workspace、init 安全、doctor、OpenCode Go provider 预设/凭据存储检测。
- 文档：`docs/DESIGN_DECISIONS.md`、`DSH_MECHANISMS.md`、`COST_CONTROL.md`、`RUNBOOK.md`；`templates/`、`examples/`；`REVIEW_REPORT.md` 独立审查报告；`evidence/` 最终日志；`BRIEF.md`、`EVAL.md`、`manifest.json`。

## 关键决策

- 确定性零依赖 Node 编排器负责流程；语义工作交给每次新建的顶层 headless 会话（不传 `--session-id`）。
- **会话内子代理/workflow/ralph/connector 一律禁止，无放开开关**：嵌套消耗不进父会话事件流，无法严格记账。多智能体 = 独立顶层会话并行（60a/60b QA）或串行修复/返工，各自计入预算。
- 默认串行（`jobs=1`）；同一 `parallelGroup` 且写范围不相交时才可用 `--jobs N` 并行（当前仅 QA 组）。
- worker 写工作区 `.orchestrator/` 交接（兼容 workspace-write/Windows ACL），门禁读取并归档；每次尝试前清理旧交接、按阶段重置证据；阶段 00 后锁定验收标准。
- 自动模式注入 `<workspace>/.cache/` 缓存变量；门禁命令剥离常见模型 API key；手动模式无法硬控 token/子代理，已披露。
- OpenCode Go：`--provider opencode-go` 写入 `dsh.extraArgs`（`--patch` 到 provider overlay）与 `dsh.credentialRefs: ["OPENCODE_GO_API_KEY"]`；overlay 让 headless 重新启用 DSH 凭据插件并设 provider/model。`doctor --run` 读取运行配置，按 refs 键名检查凭据存储（不读/不打印值）。不修改 DSH profile。默认路径仍是 headless/`DEEPSEEK_API_KEY`。
- 最终校验分层：阶段 90 `verify-delivery --phase core`（上游问题触发返工），阶段 95 完整校验（含 DELIVERY/SHA256SUMS）。包版本/名称固定 1.0.0；`unzip/tar` 缺失 fail-closed。
- init 只允许在空目录或已有 `state.json` 的 B 运行目录上操作；非空普通目录（即使 `--force`）一律拒绝。
- 守卫是会话工具事件级、非进程级隔离/不防恶意 worker；provider 不报 usage 时 token 计量不精确。均已写入限制。

## 失败与修补

全部过程中反馈均已修并留测试/文档：stale 交接与验收证据、并发 QA 写范围误判、95 验证过晚、凭据 `.env` 路径、`gate --json`、`run` 上限显示、`init --force` 误删、外部工作区、init-skill 副本完整性、大文件快照、doctor `autoReady`、嵌套子代理记账漏洞（改为彻底禁止）、verify-delivery 结构门槛与泄漏检查、打包卫生。无未处理 Critical/High；Medium 1 项（结构校验可被精心构造的假产物通过）作为已知能力边界披露；Low 项已处理或复核。

OpenCode Go 接入的边界（EVAL 已披露）：未做新的独立审查；只做了 provider 路径的单短提示真实 headless 冒烟，未跑完整阶段；overlay 未包含 Desktop 的 `dsh-opencode-go-session` 会话亲和插件；凭据检测只解析 refs 键名，不检查 records/其他 provider 形式。

## 验证与证据

- `node --test --test-concurrency=1 tests/` → exit 0，27/27（`evidence/self-test.log`）。
- `node checks/check-kit.mjs` → exit 0，130/130（`evidence/check-kit.log`）。
- `node orchestrator.mjs doctor` → exit 0；真实 headless `--help` exit 0；默认路径未发现 `DEEPSEEK_API_KEY`（`evidence/doctor.log`）。
- `node orchestrator.mjs doctor --run /tmp/b-ocgo-ready`（provider=opencode-go）→ autoReady=true，命中 DSH 凭据存储（`evidence/doctor-opencode-go.json`）。
- `python3 checks/run_checks.py foundry-run/shenzhen-ai-orchestrator` → exit 0，ok=true，listed_files=60（`evidence/foundry-checks.json`）。
- `python3 checks/run_checks.py foundry-run/shenzhen-ai-orchestrator --run-task-checks` → exit 0，ok=true；两 task check 均 exit 0（`evidence/foundry-task-checks.json`）。
- 独立审查：通过（Critical 0/High 0/Medium 1/Low 4/Info 4；`REVIEW_REPORT.md`），但为接入前快照。
- OpenCode Go 真实 headless 短提示冒烟：`final.reason.kind="completed"`，无 `DEEPSEEK_API_KEY`（`evidence/opencode-go-headless-smoke.ndjson`）；未启动完整阶段。

## 未验证 / 下一步（使用 B 时）

- 默认 headless/DeepSeek 路径未执行真实模型会话（无 `DEEPSEEK_API_KEY`）；完整游戏生产、真机打包未执行。OpenCode Go 只做了单短提示真实 headless 冒烟。
- 用 OpenCode Go 启动（用户确认后）：`node orchestrator.mjs init --run <dir> --provider opencode-go` → `doctor --run <dir>` → `run --run <dir>`。不提供该参数则走默认 headless/DeepSeek；无凭据用 `next`/`gate` 手动模式。详见 `START-HERE.md`。
- DSH 版本变更后复跑 `doctor` 与自测；真实 workspace-write 沙箱下 `.orchestrator/.cache` 写入路径尚未用真实会话实测。
