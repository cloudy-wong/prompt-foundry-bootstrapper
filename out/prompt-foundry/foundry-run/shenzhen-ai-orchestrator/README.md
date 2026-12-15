# 交付物B · 深圳AI之都编排系统

> **这不是游戏成品。** 这是一个可交给 DSH 执行的编排包（代号 B）：DSH 运行它，就会按阶段新开顶层会话，从零生产《模拟城市：深圳AI之都》像素风单机游戏，并最终产出 Windows / Linux / Android 可运行包。
>
> 游戏需求本身来自另一条用户消息；本包把“如何让 DSH 成本可控地生产它”固化为可执行流程。

- 版本：1.0.0（2026-12-15）
- 入口：`SKILL.md`（DSH 技能）、`START-HERE.md`（人类上手）、`orchestrator.mjs`（CLI）
- 运行要求：Node ≥20；B 自身零 npm 依赖。自动模式另需 DSH CLI 与 headless 模型凭据。

## 它解决什么问题

| 直接让 DSH 做 | 交付物B 的做法 |
|---|---|
| 一个会话里越做越长，上下文爆满 | 12 个阶段，每个阶段都是**全新顶层会话**；只通过磁盘 handoff/报告交接 |
| 随手开一堆子代理，token 失控 | **会话内子代理/workflow/ralph 一律禁止**（嵌套消耗无法严格记账）；多智能体用独立顶层会话并行（如 QA 双阶段）；NDJSON 事件流实时守卫各会话 token、工具调用、时长 |
| 口口相传，做到一半丢需求 | 种子需求 + 固定阶段任务书 + 阶段门 + 独立 QA + 最终独立验收 |
| “做完了”靠模型自报 | 门禁由编排器独立重跑；报告/handoff 合同化；独立 QA/验收会话只读产品 |
| 只能串行、耗时长 | 独立且写范围不相交的同组阶段可 `--jobs 2` 并行；当前 QA 双会话即可并行 |
| 无 headless 凭据就完全不能用 | `next`/`gate` 手动模式：生成任务书与新顶层会话启动语，人工执行后自动校验 |
| 验收在最后一刻才爆炸 | 每阶段门 + 有界修复 + 最终验收失败触发一次 70→80→90 返工循环 |

## 最短使用路径

```bash
node orchestrator.mjs doctor
node orchestrator.mjs init --run runs/shenzhen-ai-capital
node orchestrator.mjs run  --run runs/shenzhen-ai-capital     # 有 headless 凭据时
# 或
node orchestrator.mjs next --run runs/shenzhen-ai-capital     # 手动新建顶层会话
node orchestrator.mjs gate --run runs/shenzhen-ai-capital --stage <id>
```

### 使用 DSH 已保存的 OpenCode Go 凭据（不需要另配 DEEPSEEK_API_KEY）

若 DSH Desktop 已经在用 OpenCode Go 并且 `~/.dsh/.credentials.yaml` 里有 `OPENCODE_GO_API_KEY`：

```bash
node orchestrator.mjs init --run runs/shenzhen-ai-capital --provider opencode-go
node orchestrator.mjs doctor --run runs/shenzhen-ai-capital   # autoReady 应为 true
# 确认后再启动（会消耗 OpenCode Go API 用量）：
node orchestrator.mjs run --run runs/shenzhen-ai-capital
```

`--provider opencode-go` 写入一个 provider 预设：自动模式通过 `dsh --patch config/providers/opencode-go.headless.patch.yml --profile headless ...` 让 headless 重新启用 DSH 凭据插件并复用 `OPENCODE_GO_API_KEY`（不修改 DSH Desktop/headless profile，也不把密钥写进配置）。`doctor --run` 只检查凭据引用是否存在，不打印值。默认（不带 `--provider`）仍是 headless + `DEEPSEEK_API_KEY` 的通用路径。

完整说明：`START-HERE.md`；工作原理与证据：`docs/`；阶段与门禁：`orchestration/`。

## 文件地图

- `SKILL.md` / `INDEX.md`：给 DSH 的渐进加载入口。
- `START-HERE.md` / `README.md`：给使用者的说明。
- `orchestrator.mjs`：CLI（init/doctor/status/next/gate/run/unblock/install-skill）。
- `lib/`：配置、阶段 DAG、prompt 构建、门禁、DSH headless 驱动/守卫、调度与手动流程。
- `config/`：默认配置与 provider 预设（`config/providers/opencode-go.*`：复用 DSH 已保存凭据的 headless 覆盖层 + 运行配置片段）。
- `orchestration/stages.json` + `prompts/`：12 阶段任务书与 DAG（门禁、写范围、预算、并行组）。
- `seed/`：游戏需求种子（产品简报、玩法规格、美术方向、技术与验收）。
- `checks/verify-delivery.mjs`：游戏最终交付校验（阶段 95 门禁调用）。
- `tests/`：假 DSH 运行器与编排器全流程/守卫/并行/手动/返工自测（不调用真实模型）。
- `docs/`：设计取舍、DSH 事实依据、成本控制、运行手册。
- `templates/`：handoff/报告示例。
- `LICENSE`：MIT 许可证；单独分发本目录时请保留该文件。

## 自测与当前验证状态（摘要）

- `node --test --test-concurrency=1 tests/*.test.mjs`：27 项测试全部通过（15 个动态编排用例 + 12 个套件自测）；使用**假 DSH 运行器**覆盖全流程、并行、修复、token/子代理/workflow/工具数/超时守卫、子代理不可放开（遗留参数无效）、手动模式、最终返工循环、验收标准锁定、过期证据清理与外部工作区；并覆盖 provider 预设与 DSH 凭据存储检测。
- `node checks/check-kit.mjs`：结构、种子覆盖、技能安装、无伪装产物检查。
- `node orchestrator.mjs doctor`：在本环境解析到 Desktop 的 DSH CLI，并实际执行 `--profile headless --help` 成功。
- **已验证的增量**：用 DSH Desktop 已存的 OpenCode Go 凭据（`init --provider opencode-go` + headless `--patch`）完成过一次真实 headless 短提示冒烟，收到 `final.reason.kind = "completed"`，没有提供 `DEEPSEEK_API_KEY`。
- **仍未验证**：默认 headless/DeepSeek 路径的真实模型会话；用 B 执行完整 12 阶段游戏生产（本次未启动；启动会消耗 OpenCode Go API 用量）。详见 `EVAL.md`。

## 设计边界（必须知道）

- B 只编排，不含游戏代码、APK 或 EXE；游戏由运行 B 的后续会话生产。
- 自动模式默认 `--approval-policy never`、`--permission-mode workspace-write`，不向用户请求在线审批；提高权限需要用户显式改配置。
- 手动模式无法实时强制子代理/token 上限，`state.json` 中手动尝试 token 未测量（0）。需要硬守卫就配置自动模式。
- 会话内子代理与 `workflow/ralph/connector_subagent` **一律禁止，没有放开开关**；多智能体通过独立顶层会话并行/串联实现，各自的消耗都在对应 attempt 的 token/工具预算内。
- 守卫是**会话工具事件级**，不是进程级隔离：拥有 bash/DSH 环境与凭据的 worker 理论上可绕过编排器自行启动进程；主要不防恶意 worker（见 docs/COST_CONTROL.md §7）。
- 阶段门会独立重跑 `npm test/simulate/build/verify:content/e2e/verify:release` 等命令；请确保阶段会话交付的脚本真实可用。
- 最终交付校验分两层：阶段 90 独立验收时运行 `verify-delivery --phase core`（产物/QA/验收结论/有效 PNG 截图；跳过 95 产出的 DELIVERY 与 SHA256SUMS），阶段 95 再运行完整 `verify-delivery`；上游问题会在 90 触发 70/80/90 返工，不会拖到 95 才静默 blocked。
- `verify-delivery` 做的是**结构校验**（真实 PNG 头/尺寸、归档条目、资源名、哈希、门禁命令）；它不能替代真机运行验证，也不是防蓄意造假的安全边界。缺少 `unzip`/`tar` 时归档检查会 fail-closed；版本/文件名固定为 1.0.0 及上述契约名。

## 许可证与声明

许可证：MIT，见本目录 [`LICENSE`](./LICENSE)；单独分发本目录时请保留该文件。

本套件全部文本/脚本为本次任务新写。DSH 的接口事实来自本机安装的 `@deepseek-ai/dsh@0.2.3-alpha.4` 文档与源码（详见 `docs/DSH_MECHANISMS.md`），未复制 DSH 源码。占位、未验证项与限制均已在各文档中标注。
