# 交付物B 独立审查报告

- 审查对象：`foundry-run/shenzhen-ai-orchestrator`（下称 B），交付物B“深圳AI之都编排系统”
- 审查角色：独立审查者 `reviewer`（新上下文；只读审查，只创建本报告文件）
- 审查时间：2026-12-15 05:29–06:12（Asia/Shanghai）
- 最终核对快照：2026-12-15 06:10–06:12 的磁盘状态（审查期间 B 被并发修改，以下结论均以最终快照为准；审查后交付方仅计划做 EVAL/manifest 收尾与复跑）
- 方法：阅读入口、文档、阶段任务书、编排器与库代码、测试、检查器、种子；实际运行测试/检查/CLI；用 `/tmp` 下的一次性场景做边界复现；对照本机安装的 DSH 0.2.3-alpha.4 的 README、源码与真实 `--help` 核对机制事实。
- 未做：未发起任何真实模型会话或真实游戏生产（本环境无 headless 凭据，遵守任务限制）；未修改 B 的任何已有文件、DSH profile/插件或 Prompt Foundry 根目录文件。

## 一、审查范围与方法

### 1.1 阅读范围

已阅读（并非只信文档，关键结论均回查代码/实测）：

- 入口与交付文档：`BRIEF.md`、`SKILL.md`、`INDEX.md`、`START-HERE.md`、`README.md`、`AGENTS.md`、`STATE.md`、`EVAL.md`、`manifest.json`、`examples/README.md`。
- 文档：`docs/DESIGN_DECISIONS.md`、`docs/DSH_MECHANISMS.md`、`docs/COST_CONTROL.md`、`docs/RUNBOOK.md`。
- 编排：`orchestration/stages.json`、全部 12 张任务书、`orchestration/prompts/_protocol.md`。
- 代码：`orchestrator.mjs`、`lib/config.mjs`、`lib/dsh.mjs`、`lib/gates.mjs`、`lib/prompts.mjs`、`lib/run.mjs`、`lib/runner.mjs`、`lib/stages.mjs`、`lib/util.mjs`。
- 检查器/测试：`checks/check-kit.mjs`、`checks/verify-delivery.mjs`、`tests/fake-dsh.mjs`、`tests/helpers.mjs`、`tests/kit.test.mjs`、`tests/orchestrator.test.mjs`。
- 种子：`seed/PRODUCT_BRIEF.md`、`seed/GAMEPLAY_SPEC.md`、`seed/ART_DIRECTION.md`、`seed/TECH_AND_ACCEPTANCE.md`。
- DSH 本机安装：`@deepseek-ai/dsh@0.2.3-alpha.4` 的 `dsh-headless/README.zh.md`、`dsh-headless/src/json-stream.ts`、`dsh-base/cordis.patch.yml`、`dsh-fs-sandbox/README.zh.md`、`dsh-skill-filesystem/README.zh.md`、`dsh-permission-presets/README.zh.md`，以及真实 headless `--help`。

### 1.2 实际运行命令与结果（最终快照）

| 命令 | 退出码 | 结果 |
|---|---|---|
| `cd B && node --test --test-concurrency=1 tests/` | 0 | **26 tests / 26 pass / 0 fail**；duration ≈ 40.8s（15 个动态编排用例 + 11 个套件/静态用例） |
| `cd B && node checks/check-kit.mjs` | 0 | **124/124 项通过，0 失败** |
| `cd B && node orchestrator.mjs doctor` | 0 | Node 26.15.0；Linux x64；DSH CLI 已找到（`desktop-env`）；真实执行 `--profile headless --help`，exit 0；未发现 `DEEPSEEK_API_KEY`；`自动模式就绪：否`（已正确提示缺凭据） |
| `cd B && node orchestrator.mjs --help` | 0 | 命令与选项正常输出；`--allow-subagents` 已从帮助与实现中移除 |
| `for f in $(find . -name '*.mjs') node --check` | 0（每个） | 15 个 `.mjs` 全部语法检查通过，BAD=0 |
| `cd <Foundry 根> && python3 checks/run_checks.py foundry-run/shenzhen-ai-orchestrator` | 0 | `ok=true`，`errors=[]`，`warnings=[]`；`listed_files=55`，`task_checks_declared=2`，satisfies Foundry 结构检查 |
| `node checks/verify-delivery.mjs --help` | 0 | 帮助可用；`--phase core|full` 说明存在 |
| 临时复现：运行目录/工作区路径含空格，假 DSH 全流程 12 阶段 | 0 | `status=completed`，12 个阶段门禁全部通过，95 交付校验通过（验证门禁命令路径已正确加引号） |
| 临时复现：`init --run <非空且无 state.json 的目录> --force` | 2 | 拒绝初始化；已有 `logs/x.txt` 保留，未删除/覆盖（验证 init 安全修复） |
| 临时复现：首轮 worker 写报告/handoff、修复轮不写新报告/handoff | 1（阻塞） | 修复轮门禁明确报 `[handoff]`/`[report]` 失败，阶段 blocked，旧证据不再被接受（验证 stale 清理） |
| 临时复现：手动模式 `gate --json` | 0 | stdout 为可 `JSON.parse` 的纯 JSON；`run` 结束行不再打印 `undefined` 预算字段 |
| 核对 `SKILL.md` frontmatter：用 DSH 安装内的 `yaml` 解析 | — | `name=shenzhen-ai-orchestrator`、`description` 非空（229 字符），合法 YAML |

注：`tests/` 全流程测试使用假 DSH（`tests/fake-dsh.mjs`）与合成产物，不调用真实模型；全流程测试依赖系统 `zip`/`unzip`/`tar` 生成本地模拟归档。

### 1.3 DSH 机制事实核对（对照源码/CLI，不只信文档）

- 版本：本机安装包 `@deepseek-ai/dsh` 的 `package.json` 为 **0.2.3-alpha.4**，与 B 文档一致。
- headless 帮助：实际运行 `--profile headless --help` exit 0；确有 `--json`、`--session-id <id>`、`--permission-mode <preset>`、`--approval-policy <ask|never>`、`--add-dir <path>`、`-` 等选项，与 B 记录一致。
- 新会话语义：`dsh-headless/README.zh.md` 明确“每次调用默认使用全新的 `session-<uuid>`”；只有传入 `--session-id` 才沿用；B 的启动器不传 `--session-id`（已核对 `lib/dsh.mjs` 与测试中对假 DSH argv 的断言），实现与“每阶段/修复新顶层会话”一致。
- NDJSON 事件：`dsh-headless/src/json-stream.ts` 的 `projectJsonRun` 输出 `session`、`status`（`turn_start`/`step_start`/`step_end`，`step_end` 带可选 `usage`）、`tool_call`（字段 `tool`）、`tool_result`、`text`、`thinking`、`final`（`sessionId`、`reason`、`text`）；B 的守卫读取字段与源码一致。`step_end` 的 usage 是**按步骤**累计（重试尝试也在同一 step 汇总），B 逐条累加不会把累计总量重复计算。
- 完成判定：DSH README 说明“只有进程退出码为 0 且 `final.reason.kind === 'completed'` 才视为完成”；B 的 `runHeadlessSession` 同时检查 exit code=0、收到 final、reason.kind=completed，一致。
- 凭据路线：headless README 写明启动环境、`<运行命令目录>/.env`、`$DSH_HOME/.env`；B 的 worker cwd 是 `<run>/workspace`，文档现已正确区分，并新增 `doctor --run`。
- 技能发现：`dsh-skill-filesystem/README.zh.md` 证实项目根 `.dsh/skills`、`.agents/skills`、`$DSH_HOME/skills` 等根、必须 `name`/`description` frontmatter、只支持顶层目录/扁平文件、不递归发现；watcher 刷新无需重启。B 的安装位置与说明一致。
- 沙箱：`dsh-fs-sandbox/README.zh.md` 证实 `workspace-write` 只允许写会话工作区、显式额外根与平台临时目录；`dsh-base` 的 headless 组合挂载 `fs-sandbox`。因此 B 让 worker 把报告/handoff 写在 `<workspace>/.orchestrator/` 的设计与真实沙箱一致（真实 headless 行为未实测，见“未验证”）。
- 工具面：`dsh-base` 当前挂载 `tool-subagent`（工具名 `subagent`/`subagent_fork`）、`tool-workflow`（`workflow`）、`tool-agent-team`（默认 Team 关闭，任务板工具）、`tool-subagent-control`（`send_message`/`list_agents`/`wait_agent` 等）。B 一律禁 `subagent`/`subagent_fork`/`workflow`/`ralph`/`connector_subagent`；没有发现未列入但能创建嵌套子代理的默认挂载工具。`ralph` 在 headless base 中未挂载，禁止它是冗余保护。`tool-agent-team` 任务板工具不创建子代理，但若未来版本改变该组合，需要复测。
- 文档诚实性：B 对沙箱、无凭据、手动模式无法硬守卫、真实模型未执行、守卫仅会话事件级等限制的说明与源码/CLI 一致；未发现把未运行检查写成通过的情况。EVAL 明确区分“合成自测”“真实 CLI 探测”“未验证”。

### 1.4 审查过程说明

审查开始时（05:29）B 尚未写入 EVAL/manifest，且随后被交付方持续修改；本审查过程中发现并反馈了多项真实缺陷，交付方在定稿前修复或收窄了设计边界（见第三节“已复核关闭”）。本报告只对 06:10–06:12 的最终快照负责；更早快照中的问题不重复计为未关闭缺陷。

## 二、结论

**通过（未发现 Critical/High 缺陷）。**

- **Critical：0 项；High：0 项；Medium：1 项；Low：4 项；Info：4 项。**
- B 的主要目标经实际运行与源码核对成立：每阶段/修复由新顶层 headless 会话执行且不传 `--session-id`；默认串行/同组按需并行；受控的写范围、快照与阶段门；有界修复与最终返工；token/工具调用/时长事件守卫；手动新会话回退；渐进加载；种子需求未缩水；测试、结构检查与 Foundry 结构检查均通过。
- 唯一 Medium 是“最终校验/QA 证据仍然只能证明结构而非真实性”的能力边界（已如实写入 EVAL/文档），不阻塞交付，但用户应知情。
- 本结论不表示游戏已实现或已通过真实游戏验收；真实 headless 模型会话、真实 workspace-write 沙箱行为、Windows/Android 实机与真实游戏生产均未在本环境验证（见第五节）。
- T1–T10 逐项为通过；T10 的独立审查由本报告完成，EVAL/manifest 的最终数字与报告条目由交付方在本报告定稿后收尾（见 L-1）。

## 三、问题清单

### Critical

无。

### High

无。

### Medium

#### M-1 最终交付校验与部分 QA 门禁是“结构校验”，不能证明游戏产物真实/非空壳
- **证据**
  - `checks/verify-delivery.mjs` 当前已明显加固：文档最低 120 字节；`.artifacts/art`、`.artifacts/e2e`、`.artifacts/qa-visual`、`.artifacts/verify` 有 PNG 签名/≥300×300/≥4KB 的 `imageRules`；平台包名精确匹配 `ShenzhenAI-1.0.0-{win-x64,linux-x64,android}.*`；平台包 >1MB；Windows/Linux 需含 `resources/app.asar`；APK 需含 `AndroidManifest.xml`/Web 资源/`classes.dex`；`unzip`/`tar` 缺失时 **fail-closed**；归档名中检查 `.cache/.orchestrator/.env`；SHA256SUMS 真实哈希校验。阶段 90 门禁已运行 `--phase core`，95 运行 full。
  - 但通过条件仍是可构造的：`tests/helpers.mjs` 的一页式短文档、随机字节归档、随机 `app.asar`、合成 PNG 组成的场景可以让 95 门禁通过（`tests/orchestrator.test.mjs` 全流程用例断言 `gate95.passed`）；PNG 可以是与游戏无关的任意有效图片；`docs/*.md` 最低 120 字节即可；`unzip/tar` 只校验归档条目名与大小，不运行产物。**判断：它不会再被“文本改名 .png / 小空包”骗过，但一个精心构造的“结构完整但游戏是空壳”的交付仍可通过最终脚本；真实性最终依赖 90 独立验收与 QA 的诚实执行。**
  - 60a 功能 QA 门禁仍只有 `.artifacts/qa-functional/**` 的 glob（无 `imageRules`、无命令），60a 的“独立功能证据”机器门槛明显弱于 60b；`verify-delivery` 对 QA 报告只检查文件存在与 >200 字节。60b 现有 8 张有效 PNG 门槛，已好于此前。
  - EVAL、`docs/COST_CONTROL.md` 已写明“verify-delivery 只做结构与文件校验，不证明包能在真机运行/失败依赖独立 QA 与验收”；未再发现把结构校验宣称为真实性证明的表述。
- **影响**
  - 这不是 B 的编排错误（B 无法用普通脚本证明任意模型产出的游戏“好玩/精美/不是空壳”），但 T5/T9/T10 的核心质量主张（非空壳、精美、可玩）最终仍依赖模型会话的诚实与 90 的语义判断；如果用户把 B 当“自动质量保证”，会高估机器门禁。
  - 60a 是最弱的机器环节：一个低质量的 QA 会话只需写一份 ≥150 字带四节的报告和任意一个文件即可通过 60a（后续 90 仍可能发现）。
- **最小修复建议**
  1. 给 60a 增加与 60b 类似的可机械检查项（如至少 N 个有效 PNG/证据文件、报告必须含 “结论：PASS/FAIL” 与缺陷分级关键词、至少执行并记录一组只读命令），并让 `verify-delivery` 检查 60a 报告的关键内容而非仅长度。
  2. 若要减少“构造性假产物”，可让编排器用**自己的**只读冒烟脚本加载 `dist/index.html`/`release/web/index.html` 检查真实游戏标记（应用标题、Canvas/核心脚本、无外链等），而不是只看 worker 写的 `npm test/e2e`；但不要承诺能证明美术/趣味。
  3. 保持现有诚实披露；把“结构校验≠真实性”写进脚本末尾提示与 README（目前主要在 EVAL/COST_CONTROL 中）。

### Low

#### L-1 交付定稿的文档收尾项（非代码缺陷）
- **证据**：审查快照中 `EVAL.md` 仍有两处旧数字（T10 行写 `listed_files=50`，结构检查节一处写 52；实际 `run_checks` 为 55），T10 行状态仍是“独立审查报告最终版待定稿后确认”；`manifest.json` 当前 55 个文件，尚未包含本报告 `REVIEW_REPORT.md`。交付方已说明会在报告定稿后加入报告并重跑 `--run-task-checks`。
- **最小修复**：报告落盘后同步 EVAL 的 T10 证据、`listed_files` 数字、`--run-task-checks` 最新输出；把 `REVIEW_REPORT.md` 加入 `manifest.files`（如作为交付物）；再跑一次 `python3 checks/run_checks.py ... --run-task-checks` 记录退出码。此项完成前 T10 的“最终证据同步”不完整。

#### L-2 门禁命令与 worker 日志的密钥暴露面
- **证据**：`lib/gates.mjs` 运行门禁命令（worker 产出的 `npm test`/`npm run build` 等）时传入 `env: { ...process.env, ... }`；`lib/dsh.mjs` 的 headless worker 也继承 `process.env`（模型调用需要 `DEEPSEEK_API_KEY`）。`lib/dsh.mjs` 将 worker 的 NDJSON/tool_result 与 stderr 原样写入 `logs/`。`docs/RUNBOOK.md` 已提示“日志可能包含模型输出（避免让模型打印密钥）”，但未说明门禁脚本也会以完整环境运行、无沙箱。带 bash 的 worker/构造脚本理论上可读取并打印密钥。
- **影响**：本地可信用户+配合模型场景下风险有限（worker 本身就需要密钥才能调用模型），但若日志被共享或 worker 被提示注入，可能泄露。需求 M8“日志不回显密钥”只能保证编排器自身不主动输出，不能保证模型/脚本输出。
- **最小修复**：门禁命令环境剥离 `DEEPSEEK_API_KEY` 等模型/签名密钥（门禁不需要它们；模型凭据只保留给 DSH 子进程），并在日志说明中明确“worker/门禁输出按敏感材料处理”。无法从 worker 进程隐藏其模型密钥（headless 需读取），只能靠权限/容器隔离。

#### L-3 `verify-delivery` 用法将 `--run` 标为可选，但实际缺省会失败
- **证据**：`checks/verify-delivery.mjs` 的帮助文案为 `[--run <运行目录>]`；第 6 节若没有 `runDir` 会添加失败检查 `已提供运行目录以核对 QA 报告`。90/95 门禁都显式传 `--run`，不影响主流程。
- **最小修复**：帮助文案把 `--run` 标为必填（或明确无 `--run` 时跳过 QA 报告并改用另一个退出码约定）。

#### L-4 手动模式“只有一个待校验尝试”的文档描述对 QA 双阶段不完全成立
- **证据**：`docs/RUNBOOK.md` 写“手动模式下只有一个‘待校验’尝试可存在”。但 `prepareManualNext` 在 60a 已 `awaiting` 时，允许对依赖已满足的 60b 执行 `next --stage 60b-visual-ux-qa`，从而同时存在两个 `prepared` 的手动尝试；`gate` 分别校验它们，`run` 会在任一 `awaiting` 时停止。此行为本身看起来不危险（且手动 QA 并行有价值），但文档不精确。
- **最小修复**：文档改为“每个阶段至多一个待校验尝试；无 `--stage` 时只准备下一个就绪阶段；依赖满足时可按阶段分别准备 60a/60b”。

### Info

- **I-1 守卫是“会话工具事件级”，不是进程级隔离**：带 bash 与 DSH 凭据的 worker 理论上可在编排器之外执行 `dsh --profile headless ...`，绕过 `maxSessions`/token 记账；`EVAL`、`COST_CONTROL`、`DSH_MECHANISMS`、README 已披露，B 面向可信用户与配合执行的模型。不可据此说 B 能防恶意 worker；要强隔离应使用 OS/容器/受限权限。
- **I-2 并行全局预算检查存在已披露的竞态**：`prepareAttempt` 先检查 `sessionsStarted+1 > maxSessions` / token 全局上限，再在异步准备中递增；jobs>1 时两个并行阶段在接近上限处可能同时通过检查，导致超 1 个会话/一批 token。默认 `jobs=1` 时不会发生；`COST_CONTROL.md` 已说明“并行启动时可能有一瞬间的竞态”。
- **I-3 多智能体的定义已收窄为“新顶层会话”**：为严格记账，会话内子代理（包括曾经的 `--allow-subagents`）被彻底禁止，`workflow/ralph/connector_subagent` 也禁；多智能体通过 `--jobs` 并行同组独立阶段（默认 QA 60a/60b）与串行阶段/修复/返工实现。若用户原意是“能按需调用子代理”，这属于能力取舍（成本控制优先），当前 BRIEF M4、SKILL、README、测试已统一为该口径，无文档/实现冲突。
- **I-4 归档泄漏检查只看 zip/tar 条目名，无法查看 `resources/app.asar` 内部**：如果 `.cache/.orchestrator/.env` 被打进 `app.asar`，`verify-delivery` 的条目名正则不能发现；80 任务书已要求用白名单/打包配置排除并在 `PLATFORM_BUILD.md` 留证据，这属于 worker 执行层面的残余风险。

### 审查期间发现并已复核关闭的关键问题（不计入上述未关闭数量）

以下问题在审查早期快照中真实存在，交付方在最终快照前修复/收窄，本报告已复核：

1. **Sandbox 写范围缺陷（原 Critical 候选）**：原设计让 worker 把报告/handoff 写到 `<run>/reports|handoffs`，而 headless worker 的 cwd 是 `<run>/workspace`，在真实 DSH `workspace-write`/fs-sandbox 下会被拒绝，自动模式会系统性失败。已改为 worker 写 `<workspace>/.orchestrator/...`、门禁归档到 run 目录，并把 npm/Playwright/Gradle/Electron 缓存默认重定向到 `<workspace>/.cache/`；`.orchestrator/`、`.cache/` 加入快照忽略；文档/DSH_MECHANISMS 增加依据。最终 `lib/run.mjs`、`lib/prompts.mjs`、`lib/gates.mjs`、`lib/dsh.mjs` 与 EVAL 已一致。
2. **Stale 证据（原 High 候选）**：旧 worker 报告/handoff 留在工作区，修复轮未写新文件仍可通过；最终 90 返工还可能复用旧 `VERIFICATION.md`/旧截图。已加入新尝试前清理 `.orchestrator` 报告/handoff，并为 60a/60b/70/90 增加 `resetOnAttempt`（清理 QA 证据、QA_RESPONSE、VERIFICATION 与 verify 截图）；新增“过期证据清理”测试。修复前我在 `/tmp` 复现过“修复轮不写报告/handoff 仍通过”，修复后同一场景 blocked。
3. **95 校验过晚 + 路径空格**：原只有 95 运行 verify-delivery，上游 QA/产物问题到 95 才发现且 95 修不了；`{workspace}` 等路径未加引号，目录含空格时最终门禁必然失败。已新增 `verify-delivery --phase core` 并在 90 门禁运行；95 门禁命令对路径加双引号。含空格运行目录的 12 阶段端到端复现现为 completed。
4. **`init --force` 误删非运行目录**：无 `state.json` 的非空普通目录（含 `logs/`、`reports/`、`seed/` 等）会被递归删除；无 `--force` 时也会覆盖 `config.json`。已改为非空且无 state.json 的目录一律拒绝（`--force` 也不清理），并新增测试；我在 `/tmp` 复现现为 exit 2 且原文件保留。
5. **EVAL/manifest 缺失与结构检查失败**：原 `EVAL.md`、`manifest.json` 缺失，`check-kit` 110/115，Foundry `run_checks.py` 失败；check-kit 自身对 `VERDICT: PASS`、`顶层会话` 的检查范围有误。已补齐 EVAL/manifest/证据日志，修正检查范围并同步内容；现 `check-kit` 124/124、Foundry 结构检查 ok。
6. **子代理放开路径无法记账（原 High 候选）**：原 `--allow-subagents` 只统计父会话中 `subagent` tool_call 次数，子代理作为独立 Session 的 token/工具调用不进入父会话 NDJSON，token 上限不覆盖子代理实际消耗。交付方最终选择**从设计上移除会话内子代理放开能力**（参数无效、配置无 delegation/allowWorkflow 开关、守卫一律终止 subagent/workflow/ralph/connector），多智能体由独立顶层会话实现；BRIEF/SKILL/文档/测试同步。这是对“严格成本记账”的合理且更强的处理，原 High 关闭。
7. **verify-delivery 空壳/假产物门槛过松**：原只按扩展名数截图、平台包 >100KB、文本改名 `.png` 可过。已加入 PNG 签名/尺寸/大小、30/50/60b imageRules、平台包 >1MB、app.asar/归档条目、精确 1.0.0 命名、`unzip/tar` fail-closed、哈希校验、归档 `.cache/.orchestrator/.env` 泄漏检查；剩余边界见 M-1。
8. **其他小修**：`gate --json` 非纯 JSON、`run` 结束行的 `maxSessions` 显示 undefined、`doctor.autoReady` 未计凭据、`.env` 凭据路径文档不一致/缺 `doctor --run`、`--dsh-command node:/path` 不支持、install-skill 未复制 EVAL/manifest/tests 导致安装副本 check-kit 失败、>2MB 文件快照只比 size、`status` 不显示 `unknownUsageSteps`、`00-charter` 修复提示指向已清理的 worker 报告路径——均已在最终快照修复/同步。

## 四、T1–T10 逐项核对

| 验收项 | 结论 | 证据（最终快照） |
|---|---|---|
| **T1 渐进加载与技能格式** | 通过 | `SKILL.md` frontmatter 用 DSH 安装的 `yaml` 实际解析：`name=shenzhen-ai-orchestrator`、`description` 229 字符；目录发现路径/不递归/watcher 规则对照 `dsh-skill-filesystem` README 一致；`tests/kit.test.mjs` 的 SKILL、install-skill（安装到临时项目并可执行 `--help`）用例通过；`check-kit` 124/124。任务书只注入当前阶段卡+协议+依赖摘要，`buildStagePrompt` 上限 30000 断言通过。 |
| **T2 CLI 可用** | 通过 | `--help` exit 0；`doctor` exit 0；实际调用本机 DSH CLI 执行 `--profile headless --help` exit 0；`doctor --json`/测试确认不打印测试密钥；`autoReady` 在无凭据时为否；`doctor --run` 检查真实工作区。 |
| **T3 全流程仿真** | 通过（合成） | `node --test ... tests/` 26/26；全流程用例完成 12 阶段、12 个唯一 sessionId、假 DSH argv 无 `--session-id`、QA 时间区间重叠、95 门禁用真实 `verify-delivery`；90 门禁运行 core。假 DSH 与合成产物不等同真实模型，见未验证。 |
| **T4 硬守卫** | 通过 | 专项测试覆盖：token 超限立即终止（blocked，不自动修复）、subagent 默认禁止且 legacy `--allow-subagents` 无效仍终止、workflow 禁止、工具调用上限、时长上限；`lib/dsh.mjs` 对真实 `json-stream.ts` 字段（session/status step_end usage/tool_call.tool/final）消费一致；供应商不报 usage 时记 `unknownUsageSteps`（状态已显示）并文档披露。守卫为会话事件级、非进程隔离（I-1）。 |
| **T5 修复与预算** | 通过 | 门禁失败后新会话修复、attempts=2、sessionId 不同；连续失败 1+2 后 blocked；`unblock` 保留历史；90 失败触发 70/80/90 返工（新会话）、上限后 blocked；stale 清理/验收标准锁定/外部 workspace 测试通过；预算优先于修复上限（达到 maxSessions/总 token 即停）符合设计。 |
| **T6 并行与写范围** | 通过 | `--jobs 2` 时 60a/60b 并发（假会话起止重叠）；写范围快照/基线防“修复洗白”；越权写入手动场景被 `[scope]` 拦截；`selectBatch` 仅同并行组且写范围不相交才并行；`.orchestrator/.cache` 忽略；30/50/60b 有效 PNG 规则；`lockedFiles` 锁 `docs/ACCEPTANCE.md`；>2MB 文件改比 size+mtime。并行预算竞态已文档化（I-2）。 |
| **T7 手动模式** | 通过 | `next` 生成绝对路径任务书与“新建顶层会话”启动语；假运行器模拟外部会话后 `gate` 校验；首轮越权失败→下一次 `next` 修复提示；`gate --json` 纯 JSON；手动 token 保持 0 表示未测量；手动无法硬拦子代理/token 的边界在 SKILL/START-HERE/COST_CONTROL 如实写明。 |
| **T8 游戏需求覆盖** | 通过 | 四份种子含用户原话与硬约束：星露谷气质温暖精细像素美术、深圳/城市湾/地标、深且广玩法（6 区县、17 建筑、12 科技、≥12 事件、5 NPC、10 主线任务、钓鱼、天气昼夜、Lv0–4/城市大脑）、Windows/Android/Linux 产物名、趣味/吸引人/不降级为原型；12 张任务书引用种子；`check-kit` 关键词检查；B 内无 APK/EXE 冒充。 |
| **T9 安全与诚实边界** | 通过 | `init` 不覆盖已有运行、拒绝非空无 state 目录（`--force` 也不删）、不删外部 workspace；默认 `workspace-write`/`never`、无敌对子代理/ workflow 放开；doctor 测试不泄露密钥；文档写明无 headless 凭据、手动模式无硬守卫、沙箱/真实模型未实测、守卫非进程级；残余 L-2 为日志/门禁环境暴露面。 |
| **T10 独立验证与结构检查** | 通过（收尾待回填） | 结构检查：`node checks/check-kit.mjs` exit 0（124/124）；Foundry `python3 checks/run_checks.py ...` exit 0（`ok=true`，errors/warnings 空，listed_files=55，task_checks=2）；`evidence/foundry-task-checks.json` 记录两个 task_checks exit 0。本报告即独立子代理审查（审查期间反馈已被采纳并修复）。EVAL T10 行/listed_files 数字与 manifest 的 REVIEW_REPORT 条目按交付方计划在本报告定稿后同步（L-1）。 |

## 五、未验证与残余风险

1. **无真实 headless 模型会话**：本环境无 `DEEPSEEK_API_KEY`，且任务禁止发起真实模型调用。假 DSH 只验证编排协议、事件消费、门禁与守卫逻辑，不验证模型实际行为、模型是否遵从任务书、真实 token 用量与模型成本。
2. **无真实游戏生产**：B 的下游游戏（源码、Web、Windows/Linux/Android 包）未在本环境生成；种子/任务书/门禁只编码了要求。T3/T5/T8 等的“通过”是流程/合成证据，不代表游戏已经实现或达到美术/趣味标准。
3. **真实 workspace-write 沙箱行为未实测**：`.orchestrator` 写入、`.cache` 注入、报告归档、gate 命令在真实 DSH headless 沙箱下的表现，依据 `dsh-fs-sandbox`/`dsh-sandbox-local` 文档与当前源码推断，并用假运行器验证协议路径；未在真实 headless 会话中跑通。若 DSH 升级改变可写根，需要复测。
4. **真实环境/平台未验证**：Windows 下 DSH CLI `.cmd`、Windows ACL 沙箱、Gradle/Electron 打包；Android SDK/Gradle、真机/模拟器；Linux Electron GUI 冒烟；Playwright/Chromium 实际可用性；本机未做真实 npm 网络安装。`START-HERE`/`RUNBOOK` 已列为外部前提，但未实测。
5. **模型行为与独立性**：QA/90 的“独立”是流程上由新顶层会话执行；机器无法保证 90/QA 不会敷衍或合谋，也无法证明 PNG 来自当前构建而非合成图片。M-1 所述结构校验边界仍存在。
6. **provider usage 缺失**：模型提供方不报告 usage 时，token 守卫不能精确计量；状态会累计 `unknownUsageSteps` 并在 `status` 显示，但不会阻断或自动降级；此时只有工具数/时长等限制有效。
7. **守卫非进程隔离**：带 bash 与凭据的 worker 可自行调用 `dsh` 另起会话，绕开 `maxSessions`/token 记账；文档已披露，但代码未（且现实上难以）做进程级隔离。恶意/被提示注入的 worker 不在 B 的防御承诺内。
8. **并行预算竞态**：`jobs>1` 时接近上限的并行批次可能同时通过检查，全局会话/token 上限可能被超出约一个批次；默认 `jobs=1` 安全，`COST_CONTROL.md` 已说明。
9. **结构校验对压缩内容有意外的抽检盲区**：`.cache/.orchestrator/.env` 的归档泄漏检查只能看 zip/tar 条目名，不能看 `app.asar` 内部；依赖 80 任务书的打包卫生要求与 `PLATFORM_BUILD.md` 证据。
10. **DSH 版本漂移**：机制事实核对针对本机 `0.2.3-alpha.4`；未来版本若改变 headless 参数、NDJSON 事件字段、工具名或沙箱规则，B 需要更新 `lib/dsh.mjs` 并复测（文档已提示）。

## 六、值得肯定的设计

- **确定性与分离**：编排器零依赖 Node，模型只做阶段语义工作；阶段、门禁、预算在 `stages.json`/`config` 中声明，改配置不改代码即可调整，符合“适用复杂多阶段项目”的目标。
- **真正的新顶层会话隔离**：所有自动阶段/修复都省略 `--session-id`，阶段间仅通过工作区/归档报告、handoff 与摘要交接；每个 attempt 的 sessionId、token、工具、子代理、gate 都落盘，证据链完整。
- **成本守卫严格且尊重真实事件协议**：默认零会话内子代理/workflow/ralph，最终直接移除了无法记账的子代理放开路径；token/tool/timeout 从真实 NDJSON 事件解析，守卫命中 blocked 且不自动重试烧钱；全局会话/ token 上限与阶段预算双保险。
- **门禁不只信自报**：门禁独立重跑命令、检查 handoff schema/报告章节/requiredFiles/glob/doc 标记/写范围/有效 PNG/验收标准锁定；90 独立验收使用 core 校验，95 用 full 校验；stale 证据清理、`resetOnAttempt`、`ACCEPTANCE` 锁定和归档泄漏检查都针对真实失败模式。
- **写范围与并发设计扎实**：快照基线覆盖修复周期、忽略目录明确、并行组与写范围相交保护、`--jobs` 限流、锁防并发编排、状态原子写（tmp+rename）。
- **手动模式边界诚实且可用**：`next` 给出可直接粘贴的新顶层会话启动语；`gate` 独立校验；手动 token=0、无法硬守卫、子代理不可用等限制在多个入口文档明确说明，没有把手动模式包装成等价自动守卫。
- **种子没有降格**：用户原话与“星露谷气质温暖像素美术、深圳 AI 之都、深且广、吸引人、Windows/Android/Linux”被保留并具体化为可验收的内容矩阵、美术规则、技术路线与 T1–T10；明确禁止“原型/占位/只有数据没有交互”，没有退化成“做个原型”。
- **文档诚实**：未把真实模型、真机、沙箱、Windows 等未验证项写成通过；检查器/测试/CLI 的实际退出码、限制与真实事件格式都可在 `EVAL.md`、`evidence/`、源码中核对。
- **自测覆盖广**：26 个测试覆盖全流程、并行、修复、守卫、无子代理放开、手动、返工、验收锁定、过期证据、外部 workspace、init 安全、doctor；124 项 check-kit 结构检查与 Foundry 结构检查可重复运行，且测试依赖 `/tmp` 不污染 B。
- **对独立审查的响应质量高**：审查发现的 sandbox 写范围、stale 证据、95 验证过晚、init 误删、子代理记账缺口、verify-delivery 空壳门槛等问题均被按根因修复并补测试，而不是只在文档里解释；这本身是交付质量的正向信号。

## 七、审查收尾建议（交付方执行）

1. 将本报告纳入 `manifest.files`，并在 EVAL 的 T10 行引用本报告结论（通过；Critical 0 / High 0）。
2. 同步 EVAL 的 `listed_files` 数字（当前快照实际为 55）与 `--run-task-checks` 最终输出；保留 `evidence/` 最新日志。
3. 本报告定稿后重跑一次 `python3 checks/run_checks.py foundry-run/shenzhen-ai-orchestrator --run-task-checks` 与 `node checks/check-kit.mjs`，把真实退出码写入 EVAL。
4. 若后续迭代处理 M-1/L-1–L-4，建议优先补 60a 的机器证据规则与门禁命令环境的密钥剥离；其余作为已知能力边界记录即可。
