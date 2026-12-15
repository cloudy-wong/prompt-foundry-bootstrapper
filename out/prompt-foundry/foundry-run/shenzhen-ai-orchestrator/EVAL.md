# EVAL · 交付物B（深圳AI之都编排系统）

- 日期：2026-12-15
- 路由：FOUNDRY
- 结论（截至本文件最后更新）：B 的可编排性、成本守卫、阶段门、手动回退与文档均已实现并通过 27 项自测、`check-kit`（130/130）与 Foundry 结构检查（含 `--run-task-checks`）。独立审查报告 `REVIEW_REPORT.md` 结论：**通过；Critical 0 / High 0 / Medium 1 / Low 4 / Info 4**（基于 2026-12-15 06:10–06:12 的接入前快照；Medium 为已披露的“结构校验不能证明真机运行”能力边界；Low 中 L-2/L-3 随后已修，L-4 复核为当前代码已限制单个待校验手动尝试、文档一致）。**OpenCode Go 接入是在独立审查之后追加的（见“OpenCode Go 接入”节，未重新独立审查）**；已用 DSH Desktop 已有的 OpenCode Go 凭据做过一次 headless 短提示真实冒烟（`final.completed`），但**默认 headless/DeepSeek 路径未执行真实模型会话，完整游戏生产未启动**（用户要求先接入、不启动）。

## 验收矩阵

| 验收项 | 对应产物/位置 | 证据（命令/文件/行） | 状态 |
|---|---|---|---|
| T1 渐进加载与技能格式 | `SKILL.md`、`INDEX.md`、`START-HERE.md`、`AGENTS.md`、`orchestrator.mjs install-skill` | `tests/kit.test.mjs` 的「SKILL.md 有合法 frontmatter」「install-skill ...」；实测安装到临时项目后 `node <dest>/orchestrator.mjs --help` exit 0；`node checks/check-kit.mjs` 中 SKILL/frontmatter 项 | 通过 |
| T2 CLI 可用 | `orchestrator.mjs`、`lib/dsh.mjs`、`docs/DSH_MECHANISMS.md` | `node orchestrator.mjs --help` exit 0；`node orchestrator.mjs doctor` exit 0，CLI 来源 `desktop-env`，实际执行 `--profile headless --help` exit 0；`tests/kit.test.mjs` 的 doctor 用例（stub CLI，退出码 0、不泄露测试密钥） | 通过 |
| T3 全流程仿真 | `tests/orchestrator.test.mjs`、`tests/helpers.mjs`、`lib/runner.mjs`、`checks/verify-delivery.mjs` | `node --test --test-name-pattern="全流程仿真" tests/orchestrator.test.mjs`：12 阶段完成、12 个唯一 sessionId、12 个新 headless 进程、token 统计 10800、QA 并发、真实 `verify-delivery` 门通过；完整套件见下方结构检查 | 通过 |
| T4 硬守卫 | `lib/dsh.mjs`、`lib/runner.mjs`、`tests/orchestrator.test.mjs` | 5 个专项测试：token 200000>上限即杀并 blocked、subagent 调用即杀、workflow 禁用、maxToolCalls=3 触发终止、maxSeconds=1 超时终止；另有「子代理不可放开」测试：即便传入遗留 `--allow-subagents`，`subagent` 调用仍被终止并 blocked；子代理/workflow 没有配置或参数放开开关 | 通过 |
| T5 修复与预算 | `lib/runner.mjs`、`orchestration/stages.json`、`tests/orchestrator.test.mjs` | 门禁失败后新开修复会话（attempts=2，kind=initial/repair，sessionId 不同）通过；单阶段连续失败 1+2 次后 blocked，`sessionsStarted` 停在 3；`unblock` 后恢复但保留历史；90 失败触发最终返工，3 个新会话（总共 15）后完成 | 通过 |
| T6 并行与写范围 | `lib/runner.mjs`、`lib/gates.mjs`、`lib/run.mjs`、`tests/` | 全流程 `--jobs 2`：60a/60b 两个假会话时间区间真实重叠、写范围门均 PASS；手动模式越权写 `evil.txt` 被 `[scope]` 拦截；基线快照使修复会话不能靠新快照“洗白”遗留越权文件；`selectBatch` 测试串行/并组/写范围相交退化 | 通过 |
| T7 手动模式 | `orchestrator.mjs next/gate`、`lib/prompts.mjs`、`lib/runner.mjs` | 测试先用 `next` 生成带路径的启动语与 prompt，再用假运行器模拟外部新顶层会话；首次 gate 因越权 failed，删除越权文件后 `next` 产出 a2(repair)，二次 gate 通过并把阶段标记 done；手动尝试 tokenUsed=0 体现未测量 | 通过 |
| T8 游戏需求覆盖 | `seed/*.md`、`orchestration/prompts/`、`tests/kit.test.mjs`、`checks/check-kit.mjs` | 种子/任务书含星露谷气质像素美术、深圳/城市大脑、Windows/Android/Linux、17 类建筑/12 科技/12 事件/5 NPC/10 任务/钓鱼、T1–T10 与最终产物名；`checks/check-kit.mjs` 的关键词检查；B 内无 APK/EXE | 通过（B 的需求编码；不代表游戏已实现） |
| T9 安全与诚实边界 | `BRIEF.md`、`START-HERE.md`、`docs/*.md`、`lib/runner.mjs`、`tests/` | `init` 无 `--force` 不覆盖已有运行（exit 2，状态保留），`--force` 不删外部工作区；默认 `workspace-write`/`never`/子代理 0/禁 workflow；doctor 测试断言测试密钥不出现在 stdout/stderr（含新增 DSH 凭据存储测试）；越权写门禁；文档列出默认路径无 headless 凭据、OpenCode Go 预设复用边界、手动模式无法硬守卫、未实测沙箱写入与完整真实生产等限制 | 通过 |
| T10 独立验证与结构检查 | `REVIEW_REPORT.md`、`EVAL.md`、`manifest.json`、Foundry 根 `checks/run_checks.py`（相对 B 为 `../../checks/run_checks.py`） | 独立子代理审查（只读，仅写 `REVIEW_REPORT.md`）结论通过（Critical 0/High 0；接入前快照）；过程反馈已采纳并修复；`python3 checks/run_checks.py foundry-run/shenzhen-ai-orchestrator` exit 0（ok=true，errors=[]，warnings=[]，listed_files=60）；`node checks/check-kit.mjs` exit 0（130/130）；`--run-task-checks` 结果见“结构检查” | 通过；OpenCode Go 增量未重新独立审查 |

## 独立验证

- 验证角色/方式：独立子代理 `reviewer`（新上下文，只读审查；只允许创建 `REVIEW_REPORT.md`，不得改 B 其他文件、不得发起真实模型调用），实际运行 `node --test --test-concurrency=1 tests/`、`node orchestrator.mjs doctor`、`node orchestrator.mjs --help` 并阅读源码/文档。
- 过程反馈（已修）：
  1. **stale 交接证据**：`prepareAttempt` 先前未清理上一轮 worker 报告/handoff，且最终验收旧 `VERIFICATION.md`/截图可能在返工时被复用。已修：每个新尝试前删除本阶段 `.orchestrator` worker 交接文件；对 60a/60b、70、90 设置 `resetOnAttempt`，强制清理 QA 证据/QA 响应/最终验收结论与截图；新增「过期证据清理」测试。
  2. **95 门禁命令路径空格**：已将 `{kit}`/`{workspace}`/`{run}` 路径用双引号包裹；有空格路径不会再被 shell 拆分。
  3. **check-kit 自身两处误判**：`VERDICT: PASS` 与「顶层会话」的检查范围修正（对照 seed+prompts+protocol），并补上 `EVAL.md`/`manifest.json`。
  4. **沙箱可写范围**：原先把报告/handoff 写在运行目录、worker cwd 在工作区，会在真实 workspace-write/Windows ACL 下失败。已改为 worker 写工作区 `.orchestrator/`，门禁读取并复制到运行目录归档；自动模式注入工作区 `.cache/` 缓存变量；文档补充 DSH 沙箱依据与未实测边界。
  5. **verify-delivery 结构校验加固**：有效 PNG（PNG 签名/宽高≥300/≥4KB）检查、QA 有效截图≥8、平台归档大小>1MB、Windows/Linux 包需含 `resources/app.asar`；仍明确“结构校验≠实机运行验证”。
  6. **init --force 误删风险**：即使没有 `state.json`，原实现也会递归清理运行目录中的受管名字。已修：只有带 `state.json` 的 B 运行目录允许 `--force`；任何非空且无 `state.json` 的普通目录一律以用法错误拒绝（`--force` 也拒绝），失败时不创建 state、不删用户文件。新增测试。
  7. **95 门禁失败过晚**：原只有 95 运行 verify-delivery，上游问题可能拖到 95 才失败。已修：`verify-delivery` 支持 `--phase core`（跳过 95 才产出的 DELIVERY.md/SHA256SUMS），阶段 90 门禁运行 core 校验；上游问题在 90 触发 70/80/90 返工。95 仍运行 full 校验。
  8. **凭据 `.env` 路径不一致**：headless worker 的 cwd 是 `<run>/workspace`，不会读 `<run>/.env`。文档已统一为进程环境 / `$DSH_HOME/.env` / `<run>/workspace/.env`；`doctor --run <run>` 现在按运行的真实工作区检查，新增测试（并验证仍不泄露密钥）。推荐用进程环境或 `$DSH_HOME/.env`，避免在工作区留下密钥文件。
  9. **CLI JSON/显示小 bug**：`gate --json` 此前在 JSON 后追加人工文案；已改为纯 JSON 并返回正确退出码（新增断言）。`run` 结束行的全局上限此前显示 undefined；已改用 `config.limits.maxSessions/maxTotalTokens`。
  10. **嵌套子代理的 token 记账漏洞**：审查指出父会话守卫只能看到 `subagent` 的 tool_call，看不到子代理自己的 token/tool 消耗，因此“×N 个子代理”并不是真正的成本上限。已从设计上移除会话内子代理放开能力：`--allow-subagents` 不再生效，阶段表/配置没有放开开关，守卫一律终止 `subagent/subagent_fork/workflow/ralph/connector_subagent`；多智能体改由独立顶层会话（并行 QA 双阶段、串行修复/返工）实现，每个会话都有独立可计量预算。新增“子代理不可放开（遗留参数无效）”测试与相应文档。
  11. **守卫边界披露**：文档明确守卫是会话工具事件级，不是对恶意 worker 的进程隔离；带 bash 与 DSH 凭据的 worker 理论上可绕过编排器自起进程，不纳入 `maxSessions`/token 记账。这一点写入 EVAL、README、COST_CONTROL、DSH_MECHANISMS，作为残余风险。
  12. **verify-delivery 加固**：归档工具 `unzip`/`tar` 缺失时改为 fail-closed；版本/文件名收紧为 `1.0.0` 精确模式；文档最低字节数从 50 提到 120；30-art/50-e2e 也新增有效 PNG 规则（各 3/2 张）；三端归档新增 `.cache/.orchestrator/.env` 泄漏检查。
  13. **打包卫生**：阶段 80 任务书写明 `.cache/`、`.orchestrator/`、`.env` 不得进入 Web/Electron/Android 产物，允许编辑 `.gitignore`（加入写范围），并要求用归档清单验证；verify-delivery 同步检查这些条目未进入三端归档。
- 最终报告：`REVIEW_REPORT.md` —— 结论“通过”，Critical 0 / High 0 / Medium 1 / Low 4 / Info 4。其 Medium 为 verify-delivery/QA 证据仍属结构校验的结构性局限（已在 EVAL/文档披露）；Low 中门禁环境的模型密钥剥离（L-2）与 `verify-delivery --help`/`--run` 要求（L-3）已在报告后修复并复跑；L-1（EVAL/manifest 收尾）已完成；L-4 的“可能同时多个待校验手动尝试”经复核在当前 `prepareManualNext` 中已被拒绝（同一时刻只允许一个 awaiting），文档与实现一致，无需改文档。报告的本体作为独立证据保留，未修改其内容。
- 报告后的补充修复：verify-delivery 改为缺少 `--run` 即用法错误（exit 2）；门禁命令环境剥离常见模型 API key；60a 门禁新增至少 2 张有效 PNG 证据规则（对应报告对 QA 机器证据的建议）；打包泄漏检查与 `.gitignore` 排除已完成。重跑全套测试 26/26、check-kit、Foundry 结构/任务检查均通过。
- 独立性边界：`REVIEW_REPORT.md` 是 **2026-12-15 06:10–06:12 的 v1.0.0 快照**，日期早于本次 OpenCode Go 接入；报告中“26 tests / 125 项 check-kit / listed_files=56”等数字属于该快照。接入增量（provider 预设、`credentialRefs`、`doctor --run`、OpenCode Go 凭据存储检测、相关测试）没有经过新的独立子代理审查，仅由本 EVAL 的测试与真实 headless 冒烟证据支持；不得把旧报告的结论视为覆盖了这部分新代码。
- 关键失败：独立审查未发现 Critical/High；无未处理的关键缺陷。Medium 1 项作为已披露能力边界保留，Low 项已处理/复核。

## 结构检查

- 命令：`python3 checks/run_checks.py foundry-run/shenzhen-ai-orchestrator`（在 Prompt Foundry 根目录）：exit 0，`ok=true`，`errors=[]`，`warnings=[]`；`listed_files=60`，`task_checks_declared=2`（日志 `evidence/foundry-checks.json`，最终复跑）。
- 命令：`python3 checks/run_checks.py foundry-run/shenzhen-ai-orchestrator --run-task-checks`：exit 0，`ok=true`；task check 1「交付物B 编排器自测」exit 0（27 tests / 27 pass），task check 2「交付物B 套件结构检查」exit 0（130/130）；日志 `evidence/foundry-task-checks.json`（最终复跑）。
- 任务专属检查（manifest.task_checks）：
  - `node --test --test-concurrency=1 tests/`：2026-12-15 实测 exit 0，27 tests / 27 pass / 0 fail，duration ≈ 41.3s（日志 `evidence/self-test.log`）。
  - `node checks/check-kit.mjs`：2026-12-15 实测 exit 0，130/130 项通过（日志 `evidence/check-kit.log`）。
  - `node orchestrator.mjs doctor` 已作为 T2 证据，不作为 task_checks 的可移植性必需项（不同环境可能无 DSH CLI）；实际结果见 T2/证据台账。

## OpenCode Go 接入（独立审查后的增量，不启动生产）

用户使用 DSH Desktop 的 OpenCode Go 模型（`opencode-go / deepseek-v4.1-flash`），不希望再单独提供 `DEEPSEEK_API_KEY`。本增量让 B 的自动模式复用 DSH 已保存的凭据，同时**不启动任何阶段/不改变 DSH profile**。

- 发现与根因：Desktop profile 的 `cordis.patch.yml` 设置 `agent-default-model` 为 `opencode-go / deepseek-v4.1-flash`，凭据在 `$DSH_HOME/.credentials.yaml` 的 `refs.OPENCODE_GO_API_KEY`。shipped headless profile 默认关闭 `credentials` 插件，并使用 `deepseek-official`；所以 B 的默认 doctor 找不到 `DEEPSEEK_API_KEY`，headless 也不能直接用这份凭据。
- 新增内容：
  - `config/providers/opencode-go.headless.patch.yml`：通过 DSH `--patch` 重新启用 credentials 插件、定义 `opencode-go` provider（`apiKeyEnv: OPENCODE_GO_API_KEY`）和 `deepseek-v4.1-flash` 模型，与 Desktop 对齐；不含密钥，不修改任何 profile。
  - `config/providers/opencode-go.json`：`init --provider opencode-go` 时写入 `dsh.extraArgs`（`--patch ...`）与 `dsh.credentialRefs: ["OPENCODE_GO_API_KEY"]`。`resolveDsh` 展开 `{kit}` 路径。
  - `lib/config.mjs`/`lib/dsh.mjs`/`orchestrator.mjs`：新增 `dsh.credentialRefs`；`credentialHints` 检查环境、工作区 `.env`、`$DSH_HOME/.env`、`$DSH_HOME/.credentials.yaml` 的 refs 键名（只判断存在，不读取/打印值）；`doctor --run <run>` 读取运行配置并检查正确的引用；`init --provider <name>` 载入预设。
  - 测试：新增「init --provider opencode-go ... doctor --run 识别 DSH 凭据存储中的 OPENCODE_GO_API_KEY」，其中断言密钥值不出现在 stdout/stderr。
- 实测证据（本机、无 `DEEPSEEK_API_KEY`）：
  - 公开版本的脱敏说明：本机用户目录记为 `$DSH_HOME`，仓库内绝对路径记为 `<repo>`；命令、退出码与输出内容其余部分保持原样。
  - `node orchestrator.mjs init --run /tmp/b-ocgo-ready --provider opencode-go` 成功；`node orchestrator.mjs doctor --json --run /tmp/b-ocgo-ready` → exit 0，`cliReady=true`、`credentialRefs=["OPENCODE_GO_API_KEY"]`、`credentialsDetected=true`、`autoReady=true`，唯一命中的凭据来源是 `$DSH_HOME/.credentials.yaml` 的 refs（`evidence/doctor-opencode-go.json`）。
  - 用与套件预设内容等价的临时 overlay（`/tmp/opencode-go-headless.patch.yml`）执行 `dsh --profile headless --patch ... --json --permission-mode workspace-write --approval-policy never -`，做了一次短提示真实 headless 调用，返回 `final.reason.kind="completed"`，无 `DEEPSEEK_API_KEY` 环境变量（事件流摘录 `evidence/opencode-go-headless-smoke.ndjson`）。套件内最终版 overlay `config/providers/opencode-go.headless.patch.yml` 已由 `doctor --run` 通过真实 DSH `--help` 加载验证（exit 0）；未再用它做第二次模型调用。
  - 完整自测：27/27 pass；`check-kit` 130/130；不需要真实模型调用。
- **未做/边界**：没有执行 `run`，没有生成游戏文件或调用完整阶段 prompt；短提示冒烟不等于阶段 00 或完整编排能在 OpenCode Go 上跑通。Overlay 未包含 Desktop 的 `dsh-opencode-go-session` 插件（用于给 OpenCode Go 网关发送稳定的 `x-opencode-session` 头），短提示成功但长对话的 prompt-cache/路由亲和未验证；该插件不是凭据可用性的前提。`doctor` 的凭据存储检测只解析 `refs` 键名，不检查 `records` 或 provider 配置的内部解析；对非 refs 形式的凭据可能误报。后续若 DSH Desktop 的 provider/model/凭据名变化，需同步更新 overlay 与 credentialRefs。

## 失败与修补记录

- 轮次 1（实现期）：全流程测试暴露并发 QA 快照会把另一 QA 的写范围误判为越权。修复：并行批次把其他同批阶段写范围从 scope 检查中排除；`selectBatch` 仍只允许同组且写范围不相交的阶段并行。重跑双向测试通过。
- 轮次 2（独立审查过程反馈）：stale 交接/最终验收证据、95 门禁路径未加引号、沙箱报告路径、check-kit 误判。均已修复；见“独立验证”第 2 节与新增测试（过期证据清理、验收标准锁定、外部工作区、init 保护）。
- 轮次 3（自查）：`init --workspace` 后续命令未使用外部工作区。修复：`loadContext` 用 `state.workspace` 覆盖 `paths.workspace`；新增「外部 --workspace」测试。
- 轮次 4（自查）：阶段 95 写范围包含 `docs/` 可能让交付说明会话篡改 `docs/VERIFICATION.md`；收紧为仅 README/DELIVERY/SHA256SUMS，并锁定 `docs/ACCEPTANCE.md`（阶段 00 之后改动则门禁 `lockedFiles` 拦截）。新增「验收标准锁定」测试。
- 轮次 5（独立审查过程反馈 A–D）：`init --force` 对非运行目录误删（已从根上拒绝）；95 验证过晚（90 增加 verify-delivery core）；凭据 `.env` 路径不一致（文档统一 + `doctor --run`）；`gate --json` 不纯、`run` 上限显示 undefined（均已修并加测试）。重跑全套测试 26/26 通过、check-kit 124/124、Foundry 结构检查通过。
- 轮次 6（独立审查低优先项）：60b 门禁新增图片规则（至少 8 张有效 PNG，宽高≥300、≥4KB），避免 QA 证据不足拖到 90 才失败且无法重开 QA；修复提示中 00 的旧报告改为读取归档路径；`--dsh-command node:/path` 可用；install-skill 复制完整套件并可在安装副本内跑通 check-kit；>2MB 文件快照改用 size+mtime 比对；`status` 显示 usage 未知步骤；`doctor.autoReady` 同时要求 CLI 与检测到凭据提示；`gate --json` 错误路径也输出纯 JSON；`evidence/` 日志补齐。全套测试、check-kit、Foundry 结构/任务检查均重跑通过。
- 轮次 7（独立审查最终轮 A–D）：移除会话内子代理放开能力（嵌套消耗无法严格记账）；披露守卫为工具事件级而非进程隔离；verify-delivery fail-closed/精确版本/PNG 规则/泄漏检查；阶段 80 增加排除 `.cache/.orchestrator/.env` 的打包卫生要求与 `.gitignore` 写权限。重跑全套测试 26/26 通过；check-kit/Foundry 校验与最终日志见下文。
- 轮次 8（独立报告收尾）：采纳报告建议补 60a 有效 PNG 证据规则（≥2 张）；门禁命令环境剥离常见模型 API key；`verify-delivery` 要求 `--run`（缺少时 exit 2）并同步帮助；L-4 复核为当前代码已限制单个待校验手动尝试（无需改文档）；REVIEW_REPORT.md 纳入 manifest/check-kit。最终复跑 26/26 tests、check-kit 125/125、Foundry 结构/任务检查 exit 0。
- 轮次 9（独立报告后增量：OpenCode Go 接入）：发现默认 headless profile 关闭 credentials 且用 `deepseek-official`，无法复用 Desktop 已存的 OpenCode Go 凭据。新增 `init --provider opencode-go`（`--patch` 覆盖层 + `dsh.credentialRefs`）、`doctor --run` 读取运行配置并识别 DSH 凭据存储的 refs 键名；补齐 provider 测试。真实 headless 短提示冒烟完成（无 `DEEPSEEK_API_KEY`）；未启动任何阶段/游戏生产。自测 27/27、check-kit 130/130、Foundry 结构/任务检查 exit 0。
- 停机原因：无。独立审查已定稿；OpenCode Go 接入已完成集成与验证，但按用户要求未启动真实生产。

## 候选与择优记录

- 选用候选 B：确定性编排器 + 每次新顶层 headless 会话 + 手动新会话回退 + 受限并行 + 事件流守卫。理由：唯一同时满足“绝不全会话”“硬成本限制”“可验证门禁”“可无凭据降级”“可移植”的方案。
- 保留候选 C 的部分：手动模式（纯人工逐阶段新会话）作为降级，不单独成主方案。
- 否决候选 A：单会话 + 大量子代理（上下文爆满、子代理无硬上限、验证不独立、违反用户要求）。会话内子代理完全没有放开开关：嵌套消耗不进父会话事件流，无法满足严格成本记账；多智能体改由独立顶层会话并行/串联实现。
- 否决候选 D：用 DSH 定时任务/session_send_message 承担调度（时间驱动、不回执/等待、Desktop 不提供，且无法构成依赖驱动 DAG）。详见 `docs/DESIGN_DECISIONS.md`。
- 美术/玩法路线候选：已固化在种子的 GDD/ART_DIRECTION/TECH_ACCEPTANCE 中；阶段 00 负责最终裁决与交付级文档，不在此处重复。

## 剩余风险与未验证项

- **默认模型路径未验证**：默认 headless/DeepSeek 路径没有可用 `DEEPSEEK_API_KEY`，未执行真实模型会话；编排自测全部使用假 DSH 运行器（OpenCode Go 预设只做了单短提示真实 headless 冒烟）。不能把 27 项自测当作真实游戏生产已成功。
- **真实游戏生产未执行**：按用户本次要求只接入、不启动；B 的下游产物（游戏源码、APK/EXE 等）不存在于本交付物；`seed/`、任务书与门禁只编码了要求。
- **OpenCode Go 接入的未验证边界**：`--provider opencode-go` 依赖 DSH 凭据存储里的 `refs.OPENCODE_GO_API_KEY` 与 Desktop profile 的 provider/model 设置；未测试长阶段 prompt 的实际表现、provider 限流/计费、Desktop 的 `dsh-opencode-go-session` 会话亲和插件（overlay 未包含，短提示成功但 prompt-cache 路由亲和未验证）、以及凭据存储中 `records` 或其他 provider 形式。该增量不修改 DSH profile；B 读取凭据文件时只判断 refs 键名，不保存/打印值。
- **独立审查的范围滞后**：`REVIEW_REPORT.md` 基于 06:10–06:12 的接入前快照（26 tests / 125 checks）；OpenCode Go 接入及其 1 个新增测试没有经过新的独立审查。正式验收若要求覆盖此增量，需要再做独立审查。
- **真实 workspace-write 沙箱路径行为未实测**：依据 DSH `dsh-fs-sandbox`/`dsh-sandbox-local` 文档与实现推断了可写范围，并用假运行器验证了协议路径；尚未在真实 headless 会话里实测 `.orchestrator/` 写入与 `.cache/` 注入。若 DSH 版本改变，需要复测。
- **provider usage 不报告时的 token 守卫**：无法精确计量，会记 `unknownUsageSteps`；此时只有工具数/时长硬限制生效（会话内子代理已禁）。
- **守卫不是进程级隔离/防恶意 worker**：自动模式只看 DSH 会话事件流；带 bash 与 DSH 凭据的 worker 理论上可绕过编排器自行另起 headless 进程，不进入 `maxSessions`/token 记账。B 面向可信用户与配合执行的模型；强隔离需要 OS/容器限制。会话内子代理被彻底禁止，正是为了避免这类无法记账的嵌套消耗。
- **真实 Windows 行为**：CLI `.cmd` 包装、沙箱 ACL、Gradle/Electron 打包在 Windows 上未由本环境验证；配置 `dsh.command` 数组/`DSH_CLI` 指引已写。
- **verify-delivery 的能力边界（独立审查 Medium-1）**：它只做结构校验（PNG 头/尺寸、归档/条目、哈希、文件/门禁命令），**精心构造的假产物仍可能通过**，不能证明 APK/EXE 在真实设备可运行或 Electron `app.asar` 内部没有 `.cache` 等内容；运行验证依赖阶段 80 的 `verify:release`、阶段 90 独立验收与 QA 的诚实记录。本次自测的包/截图是合成数据，不是真实游戏产物。
- **并行会话的全局硬上限竞态（独立审查 Info-2）**：`--jobs>1` 时若剩余名额/预算只够一个会话，两个并行会话的检查存在瞬间竞态；默认串行避免，独立 QA 小预算场景影响有限，尚未做预留锁。
- **阶段任务书质量**：27 项测试验证的是编排流程；任务书能否让真实模型一次产出优秀游戏未验证。
- **单元测试依赖**：全流程测试需要 `zip`、`unzip`、`tar` 与 Node；不同环境的工具差异属测试依赖，非 B 运行时依赖。

## 质量门（G1–G7）

- G1 需求覆盖：通过（BRIEF M1–M9 对应产物、阶段、测试与文档；用户原始要求通过种子 4 文件与 12 阶段任务书覆盖；独立审查通过，Critical 0/High 0）。
- G2 证据可信：通过（命令/退出码/日志/报告路径；区分实测、合成自测与未验证项）。
- G3 独立检查：接入前独立审查通过（Critical 0/High 0）；过程中发现的问题（stale 证据、沙箱路径、外部 workspace、锁定验收标准、子代理记账漏洞等）已修并补测试；独立报告纳入 `REVIEW_REPORT.md`。接入后的增量未重新独立审查，已在 EVAL 明确。
- G4 可执行：通过（CLI 实际运行；doctor 真实探测；27 项自测实际执行；独立审查实际运行；OpenCode Go headless 短提示冒烟实际运行）。
- G5 完整：通过（无占位文本；无游戏二进制冒充；所有 manifest 文件存在；结构检查确认）。
- G6 清晰可用：通过（SKILL/START-HERE/INDEX/README/docs；命令直观；blocked 处理与限制可查）。
- G7 边界诚实：通过（默认路径未做真实模型会话、完整真实游戏生产未执行、OpenCode Go 只做单短提示冒烟、手动模式不能硬控、沙箱未实测、旧独立审查不覆盖新增量等均已写明）。

## 证据台账

| 主张 | 来源/文件/命令 | 时间 | 状态 |
|---|---|---|---|
| 27 项自测全部通过 | `node --test --test-concurrency=1 tests/` → exit 0，27/27 pass，日志 `evidence/self-test.log` | 2026-12-15 | 已核验 |
| 本机 DSH CLI 可解析且 headless --help exit 0 | `node orchestrator.mjs doctor` → exit 0，source=desktop-env，helpExitCode=0；`evidence/doctor.log` | 2026-12-15 | 已核验 |
| headless 模式每次调用新会话，事件流格式 | `dsh-headless/README.zh.md`、`src/json-stream.ts`（安装包内，v0.2.3-alpha.4）；本机 `--profile headless --help` | 2026-12-15 | 已核验（文档+CLI） |
| 默认 headless/DeepSeek 路径没有可用凭据 | 环境变量 `DEEPSEEK_API_KEY` 未设置；默认 `doctor` 未发现 `DEEPSEEK_API_KEY`；默认路径未做真实会话 | 2026-12-15 | 已核验 |
| OpenCode Go 凭据可复用（`init --provider opencode-go`） | `doctor --run` → `autoReady=true`、`credentialRefs=["OPENCODE_GO_API_KEY"]`、命中 `~/.dsh/.credentials.yaml` refs；日志 `evidence/doctor-opencode-go.json` | 2026-12-15 | 已核验（未打印值） |
| OpenCode Go headless 短提示真实冒烟 | `dsh --profile headless --patch ... --json ... -` → exit 0，`final.reason.kind="completed"`；无 `DEEPSEEK_API_KEY`；`evidence/opencode-go-headless-smoke.ndjson` | 2026-12-15 | 已核验（单短提示，非完整阶段） |
| 自动模式默认禁止子代理 / workflow，超限即终止 | `tests/orchestrator.test.mjs` 守卫用例 exit 0；`tests/fake-dsh.mjs` 事件模拟 | 2026-12-15 | 已核验（模拟事件流） |
| QA 双会话真实并发且写范围通过 | 全流程测试日志：60a/60b 时间区间重叠；gates 中 scope 检查 PASS | 2026-12-15 | 已核验（模拟会话） |
| 报告/handoff 写入工作区并归档 | `lib/prompts.mjs`、`lib/gates.mjs`、全流程测试；`workspace/.orchestrator` 写入与 `run/reports` 归档 | 2026-12-15 | 已核验（模拟会话） |
| 验收标准锁定、旧证据清理 | `tests/orchestrator.test.mjs` 对应测试通过 | 2026-12-15 | 已核验 |
| 结构与任务检查 | `node checks/check-kit.mjs` → 130/130；`python3 checks/run_checks.py ...` → ok=true（listed_files=60）；`--run-task-checks` exit 0（27/27 tests、130/130 check-kit） | 2026-12-15 | 已核验（日志 evidence/） |
| 独立审查无 Critical/High | `REVIEW_REPORT.md` 结论：通过；Critical 0 / High 0 / Medium 1 / Low 4 / Info 4 | 2026-12-15 | 已核验 |

## 公开版本兼容性更新（2026-12-15）

- 为兼容 CI 使用的 Node 22 测试运行器，当前测试命令为 `node --test --test-concurrency=1 tests/*.test.mjs`。已在 Node 22.23.5 与 Node 26.15.0 实测通过 27/27。上方早期记录中的 `node --test --test-concurrency=1 tests/` 是旧写法，保留为历史。
- 为便于单独分发，B 快照与示例目录各自附带 MIT `LICENSE`；示例 manifest 的 `files` 增加 `LICENSE`，当前结构检查为 `listed_files=61`（上方记录中的 60 为加入 LICENSE 之前的数字）。`node checks/check-kit.mjs` 仍为 130/130。
- doctor 脱敏测试中的 3 个假密钥夹具改为明显的 `fixture-...` 形状，不再模仿真实 provider 密钥；测试断言未变，27/27 通过。
- `python3 checks/run_checks.py foundry-run/shenzhen-ai-orchestrator --run-task-checks` 在本次更新后复核通过：两项 task check 均 exit 0。
