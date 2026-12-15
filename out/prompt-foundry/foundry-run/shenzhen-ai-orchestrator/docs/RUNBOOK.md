# 运行手册（Runbook）

## 1. 命令速查

| 命令 | 作用 |
|---|---|
| `node orchestrator.mjs doctor [--run <run>] [--json]` | 检查 Node、DSH CLI、模型凭据引用（环境/工作区 `.env`/`$DSH_HOME/.env`/DSH 凭据存储）与工具链；带 `--run` 时读取该运行配置（含 provider 预设）并检查真实工作区；不调用模型、不打印密钥 |
| `node orchestrator.mjs init --run <dir> [--workspace <外部目录>] [--provider <name>] [--force]` | 初始化运行：复制种子、配置、状态与空工作区；`--provider` 应用 `config/providers/<name>.json`；拒绝覆盖已有运行，也拒绝任何非空且无 `state.json` 的普通目录（`--force` 同样不清理它） |
| `node orchestrator.mjs next --run <dir> [--stage <id>]` | 为下一个（或指定）阶段准备任务书与“新顶层会话启动语”，不启动模型 |
| `node orchestrator.mjs gate --run <dir> --stage <id>` | 校验一个手动完成的尝试（门禁命令由编排器独立重跑），通过则推进 |
| `node orchestrator.mjs run --run <dir> [--jobs 2] [--stage <id>] [--manual]` | 自动执行全部阶段/指定阶段；默认串行新会话；`--manual` 只准备下一份任务书 |
| `node orchestrator.mjs status --run <dir> [--json]` | 查看阶段状态、尝试、token、阻塞原因 |
| `node orchestrator.mjs unblock --run <dir> --stage <id>` | 解除 blocked/failed 阶段，允许用新会话重试（保留历史尝试记录） |
| `node orchestrator.mjs install-skill [--scope project|user] [--project-root <dir>] [--force]` | 把 B 安装为 DSH 本地 skill（复制，不改 DSH profile） |
| `node orchestrator.mjs help` | 显示帮助 |

通用选项：`--run`、`--json`、`--stage`、`--jobs`、`--manual`、`--dsh-command`、`--permission`。会话内子代理没有放开选项（始终禁止）。

Provider 预设：当前提供 `opencode-go`。在已用 DSH Desktop 登录 OpenCode Go 的机器上：

```bash
node orchestrator.mjs init --run runs/shenzhen-ai-capital --provider opencode-go
node orchestrator.mjs doctor --run runs/shenzhen-ai-capital     # autoReady: true
# 只在准备开始生产时：
# node orchestrator.mjs run --run runs/shenzhen-ai-capital
```

预设给运行配置写入两个值：`dsh.extraArgs`（`--patch` 到 headless 覆盖层）和 `dsh.credentialRefs: ["OPENCODE_GO_API_KEY"]`。覆盖层会让 DSH headless 重新启用凭据插件，并设置与 Desktop 相同的 `opencode-go / deepseek-v4.1-flash`。B 不修改任何 DSH profile，也不会读出/打印凭据值。

## 2. 运行目录里有什么

```
<run>/
  state.json         阶段/尝试/session/token/守卫/阻塞，唯一调度事实源
  config.json        本次运行的有效配置（由 init 复制并合并默认值）
  seed/              复制自套件的需求种子（运行期不修改）
  workspace/         游戏项目根（worker 的 cwd；除非 init 指定外部 --workspace）
    .orchestrator/   worker 写入的报告/handoff（在沙箱可写范围内）；门禁会复制到本目录的 reports/ 与 handoffs/
    .cache/          npm/Gradle/Electron/Playwright 等缓存的默认落点（自动模式注入环境变量）
  prompts/           <stage>.aN.md 每次尝试的完整任务书
  reports/           <stage>.md 阶段报告归档（固定四节；门禁从 workspace/.orchestrator/reports 复制）
  handoffs/          <stage>.json 机器可读交接归档（门禁从 workspace/.orchestrator/handoffs 复制）
  gates/             <stage>.json 最近一次门禁结果
  snapshots/         工作区快照（阶段基线 + 每次尝试）
  logs/              <stage>.aN.ndjson、.stderr.log 与门禁命令日志
  plans/             预留给人工/后续分诊记录
  delivery/          预留的交付整理目录（游戏自身交付在 workspace 内）
```

- `state.json` 的 `status`：`initialized`、`running`、`awaiting_manual`、`completed`、`blocked`、`paused`。
- 阶段状态：`pending`、`awaiting`（手动待校验）、`running`、`done`、`failed`（瞬时；下一次会建修复）、`blocked`。
- 不要手动改 `state.json`/`snapshots/` 来绕过门禁；需要时用命令与配置。
- **为什么报告/handoff 写在 workspace/.orchestrator 下**：DSH headless 的 `workspace-write` 沙箱（尤其 Windows ACL 后端）可能拒绝写工作区之外的文件。让 worker 把交接文件写在工作区内是兼容性保证；编排器会独立把它们复制到运行目录归档，绝不把上一次尝试的旧归档当成本次输出。
- 自动模式给 headless 进程注入的缓存变量（若同名进程环境变量未设置）：`npm_config_cache`、`XDG_CACHE_HOME`、`GRADLE_USER_HOME`、`ELECTRON_CACHE`、`electron_config_cache`、`PLAYWRIGHT_BROWSERS_PATH`，均落在 `<workspace>/.cache/` 下；可在 `<run>/config.json` 的 `workerEnv` 中覆盖。手动模式需自行处理缓存权限/路径。

## 3. 自动模式的标准流程

1. `doctor`：确认 DSH CLI 与凭据提示。若 `autoReady=否`，配置凭据或转手动。
2. `init`：选一个干净运行目录。
3. `run`：建议先用 `--stage 00-charter` 或 `--jobs 1` 小步验证；观察 stderr 的 `[B]` 进度。
4. 若某阶段失败：
   - 门禁失败（handoff/报告/命令/写范围）且修复次数未用尽 → 自动新开修复会话；
   - 成本守卫/超时/DSH 非正常退出 → 直接 blocked，不自动重试。查看 `status`、`gates/<stage>.json`、`logs/`。
   - 修复后可用 `unblock --stage <id>` 再 `run --stage <id>`；或换手动模式。
5. 完成后：`state.status=completed`；游戏成果在 `workspace/`，交付说明是 `workspace/DELIVERY.md`，验收在 `workspace/docs/VERIFICATION.md`。
6. 最终验收 FAIL：编排器会自动设置返工周期（默认 1 轮）并重置 70/80/90；继续运行 `run`（如果是一次 `run` 进程内则自动继续）。若再次失败则 90 blocked；需人工判断是修产品还是返工。

### 某个阶段单独运行

```bash
node orchestrator.mjs run --run <dir> --stage 30-art
```
- 依赖必须已完成（否则报错）。不能重跑已完成阶段；如确实需要，用新 run 或在未来版本扩展。 
- 若该阶段 blocked，`run --stage` 会在内部重置本阶段重试预算（会记录新的尝试），`sessionsStarted` 继续累加，不会重置全局成本计数。 

## 4. 手动模式的流程

```bash
node orchestrator.mjs next --run <dir>
# 复制打印的启动语，在 DSH 中新开顶层会话（工作目录=任务书中的 workspace）发送
node orchestrator.mjs gate --run <dir> --stage <id>
# 通过 → 继续 next；失败 → 再次 next 生成修复任务书（新顶层会话）；耗尽修复次数会 blocked
```

- 手动模式下只有一个“待校验”尝试可存在；在 `gate` 前重复 `next` 会返回同一份任务书（不会丢失）。
- `next --stage <id>` 可用于指定重试一个 blocked 阶段（依赖必须已完成）。
- 没有 headless 凭据时不要使用 `run` 自动模式；会立即失败提示，不会调用模型。
- 手动模式没有事件流，无法统计 token/硬拦子代理；见 `docs/COST_CONTROL.md` 第 4 节。 

## 5. blocked 场景处理

| 原因 | 证据 | 处理 |
|---|---|---|
| 找不到 DSH CLI | `doctor` 输出 | 设置环境变量 `DSH_CLI`；或在 `<run>/config.json` 设置 `dsh.command`（如 `["node","/path/dsh/lib/bin.js"]`）；或手动模式 |
| headless 凭据缺失 | `doctor` warnings；会话 stderr | 配置 `DEEPSEEK_API_KEY` 或 provider 凭据到环境/`.env`；或手动模式 |
| headless 启动失败/权限预设不存在 | `stopReason`、`logs/*.stderr.log` | 检查 `permissionMode` 与 profile 支持的权限预设；确认无需审批（`--approval-policy never`） |
| 成本守卫（token/工具/子代理/workflow/超时） | `blockReason`、`state.json` | 这是有意阻断：先看是否任务书不清/模型跑偏；调整任务书或预算后 `unblock` 重试；不要盲目加预算 |
| 阶段门连续失败达到修复上限 | `gates/<stage>.json` 的失败检查 | 读报告/日志；修改任务书、阶段配置或环境；`unblock` 后用新会话重试或手动完成 |
| 最终验证 FAIL 且返工轮已用尽 | `docs/VERIFICATION.md`、`gates/90-final-verify.json` | 由人决定继续修（可 `unblock` 90 或 70 后 run --stage）还是扩大返工轮数并重新运行。B 不自动无限返工 |
| 手动未通过校验 | `gate` 输出 | 按失败项修复；用 `next` 新开修复会话 |

## 6. 配置修改

修改 `<run>/config.json`（只影响该 run）或套件 `config/orchestrator.config.json`（以后 init 的默认）：

- `jobs` / `--jobs`：并行上限，受并行组与写范围限制。
- `limits.maxSessions`、`limits.maxTotalTokens`、`limits.budgetOverrides`、`repairs`、`finalVerificationCycles`。
- 会话内子代理没有放开项：`subagent/subagent_fork/workflow/ralph/connector_subagent` 一律被守卫终止；多智能体通过并行/串联独立顶层会话实现（如 QA 双阶段）。
- `permissionMode`、`permissionOverrides`：默认 `workspace-write`。**提高权限会扩大 worker 能改动的范围，属于用户显式决策；B 不会自动提升。**
- `limits.gateCommandTimeoutSec`：单条门禁命令超时（默认 600s；执行 e2e/打包时可按需提高）。
- `dsh.extraArgs`、`dsh.addDirs`、`dsh.command`、`profile`、`approvalPolicy`。

修改阶段/门禁：编辑 `orchestration/stages.json`、对应 `orchestration/prompts/*.md`，然后运行 `node --test --test-concurrency=1 tests/*.test.mjs` 与 `node checks/check-kit.mjs`（其中一些断言写死了阶段数量/关键门禁，改设计时要同步更新测试与文档，避免自欺）。

## 7. 权限与安全

- 自动模式默认 `--approval-policy never`：无人在线审批；worker 的越权操作只能依赖 sandbox 预设与写范围快照事后拦截，**不是实时拒绝**。`workspace-write` 提供文件系统沙箱，但具体能力取决于 DSH/宿主实现。
- B 不尝试获取/打印密钥；日志可能包含模型输出（避免让模型打印密钥）。如共享 `logs/`，按敏感材料处理。
- 门禁命令（`npm test`/`build`/`e2e` 等）由编排器运行，环境中的常见模型 API key（`DEEPSEEK_API_KEY`/`OPENAI_API_KEY` 等）会被剥离，降低测试/脚本日志泄露面；worker 的模型调用仍需它自己的凭据。worker 输出与门禁日志都应按敏感材料保存，不要提交到公开仓库。
- 不自动改 DSH profile、不安装插件、不改定时任务；`install-skill` 仅复制文件到项目或用户技能目录。
- 运行 `npm install`/打包工具由 worker 会话执行；锁定文件变化需在写范围内。 

## 8. Windows 注意事项

- CLI 解析顺序：`config.dsh.command` → `DSH_CLI` → PATH 上的 `dsh` → Desktop 环境回退。Windows 下 `.cmd/.bat` 可能需 shell 包装；最稳妥是配置 `dsh.command` 为数组或可执行文件全路径。
- 路径含空格时 B 内部使用数组参数/spawn 而非拼接 shell（除显式 shell 的门禁命令）；门禁命令可包含空格路径，命令本身在项目脚本中定义。
- 自测的假 DSH 全流程测试会生成 zip/tar.gz；需要系统有 `zip`、`unzip`、`tar`（Windows 10+ 常带 tar，但 zip 可能需安装）。这些工具是**测试**需求；B 核心编排不依赖它们。真实游戏生产阶段的 Android/Electron 工具链另按 `seed/TECH_AND_ACCEPTANCE.md` 准备。

## 9. 停止、清理与回滚

- 运行结束后 `.lock` 自动删除；若进程被强杀留下 `.lock`，`status` 等命令会检测 PID 是否存活并清理过期锁。
- 删除一次运行：确认路径后删除 `<run>`（如果用了外部 `--workspace`，不会在 run 内，需要自行决定是否保留）。**init --force 只清理运行目录内 B 管理的文件；若外部工作区已指定，不会删除外部工作区。**
- `init --force` 只对已经带有 `state.json` 的 B 运行目录生效；对非空普通目录（即使带 `--force`）一律拒绝，以免把用户的 `logs/report` 等文件当草稿删掉。
- 重试 blocked 阶段：`unblock`（保留历史尝试与预算计数）。 
- 重新开始：新建另一个 run 目录（推荐），不要在旧 run 上覆盖历史证据。

## 10. 安全地验证 B 自身

```bash
node --test --test-concurrency=1 tests/*.test.mjs  # 动态全流程/守卫/手动/返工 + 静态套件检查
node checks/check-kit.mjs                     # 结构检查
node orchestrator.mjs doctor                  # 真实 CLI 探测
```
