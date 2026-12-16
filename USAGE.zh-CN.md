# 使用说明

[English](./USAGE.md) · 简体中文 · [返回 README](./README.zh-CN.md)

这份说明讲清楚 Prompt Foundry Bootstrapper（A）和它生成的 Prompt Foundry（B）怎么用，并以仓库中已经包含的输出 [`out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/) 作为具体示例。内容覆盖 B 的四种路由（LITE、BUILD、FOUNDRY、META），以及示例的手动与自动路径、两种 provider 预设、可选并行调度和可选技能安装。

## 1. 先分清三层是什么

```text
A  Prompt Foundry Bootstrapper（本仓库）
   └─ 运行一次 ──────────────────────────────► B  Prompt Foundry（out/prompt-foundry/）
                                                   └─ 给一句话需求 ──► C  foundry-run/<slug>/ 里的交付物
```

| 层 | 位置 | 是什么 |
|---|---|---|
| **A** | 仓库根目录 | 薄入口、渐进式加载的工作区，用来构建 B。 |
| **B** | [`out/prompt-foundry/`](./out/prompt-foundry/) | 提示词生产系统。给它一个需求，它产出真实的交付物。 |
| **C** | `out/prompt-foundry/foundry-run/<slug>/` | B 产出的交付物，含契约、成品、清单与验证证据。 |

仓库里附带的示例就是一个 **C**：

```text
out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/
```

它是在一次 FOUNDRY 路由中由 B 产出的完整 DSH 编排套件。它自己的文档把自己叫作“交付物B”，那是它所在任务里的叫法；按本仓库的 A → B → C 命名，它是一个 C 交付物，不是 Prompt Foundry 这个 B。

**Harness 说明：** A 与 B 本身是 Harness 中立的。这个示例恰好以 DeepSeek Harness（DSH）为目标：它有自己的 Node.js 命令行工具，完整自动运行需要 DSH CLI 与 headless 模型凭据。你在别的 Harness 上用 B 不需要 DSH；这个示例可以当作一份完整的输出样例，也可以直接作为一个可运行的 DSH 套件使用。

## 2. 直接使用 B

这是最常见的起点。打开一个具备文件读写与命令执行能力的 Harness 会话。

1. 克隆仓库；如果还没打开工作区，把 Harness 会话的工作目录设为 `out/prompt-foundry/`：

   ```bash
   git clone https://github.com/cloudy-wong/prompt-foundry-bootstrapper.git
   cd prompt-foundry-bootstrapper/out/prompt-foundry
   ```

2. 发送需求：

   ```text
   按 AGENTS.md 执行：<你的一句话需求>
   ```

   需求可以用任何语言写。下文第 3 节给出每种路由的示例请求。

3. B 开始一次运行：先读 `AGENTS.md` 与 `INDEX.md`，选择路由（LITE / BUILD / FOUNDRY / META）与执行模式（默认 `SOLO`；任务过大或可并行时用 `ORCH`）。BUILD/FOUNDRY/META 先运行 `python3 checks/foundry_run.py init ...` 建立 `STATE.json`/`STATE.md`，只用 `gate` 推进阶段，再加载并执行当前需要的模块、playbook、模板与检查。这是启动运行，不是要在交付物里仿写它的目录结构。

4. 会产出文件的任务会在下面位置留下一个 run 目录：

   ```text
   out/prompt-foundry/foundry-run/<slug>/
     BRIEF.md        需求、假设与验收测试（T1…）
     <交付物>        报告、代码、分析、计划或其他被要求产出的文件
     manifest.json   声明的文件、路由与任务专属检查
     EVAL.md         验收测试对应的命令、退出码与证据
     STATE.json      foundry_run.py 管理的机器状态（路由/模式/阶段/gate）
     STATE.md        进度、决策与下一步
     runtime.log.jsonl  运行时与 gate 的追加日志
     orchestration/  ORCH 计划、会话任务书、结果与启动语（仅 ORCH）
   ```

5. 在 `out/prompt-foundry/` 中运行 B 自带的确定性检查：

   ```bash
   python3 checks/run_checks.py foundry-run/<slug>
   ```

   它先要求声明 `route`，再检查文件、T-id 覆盖、占位与 task_checks 声明；对非 LITE 路由还要求 `STATE.md` 包含“目标 / 当前阶段 / 下一步”（或等价英文），对 META 路由还要求至少一条 `task_checks` 声明了存在、非空且可运行的代码 `script`（不能是 `.md`/`.txt` 文档）。它**不能证明内容正确**；任务专属检查的真实命令与结果记录在 `EVAL.md`。

   阶段门由运行控制器负责：

   ```bash
   python3 checks/foundry_run.py status --slug <slug>
   python3 checks/foundry_run.py gate --slug <slug>
   python3 checks/foundry_run.py verify --slug <slug>
   ```

   `gate` 在 verify/package 阶段实际执行任务检查，退出 0 才推进；`verify` 是不写状态的最终复核（会实际执行声明的任务检查，只对可信包使用），要求运行已完成。`python3 checks/foundry_run.py selftest` 与 `python3 checks/orchestrate.py selftest` 会在临时工作区运行负例与变异测试。

仓库里附带的示例就是一次 FOUNDRY 路由的产出。它来自一个多轮需求：为多阶段游戏项目设计一套 DSH 编排系统。一条相近的一句话需求可以写成：

```text
按 AGENTS.md 执行：设计一个 DSH 编排系统：按阶段启动全新的顶层会话，从零生产单机像素游戏《模拟城市：深圳AI之都》（Windows / Android / Linux），并限制每个会话的 token、工具调用、时长和修复次数。
```

需要时 B 会提问；默认情况下它先按最合理假设推进，并把假设写进 `BRIEF.md`。

## 3. 四种路由的示例请求

B 会自行选择路由，不需要你预先指定。在 Harness 会话中打开 [`out/prompt-foundry/`](./out/prompt-foundry/)，发送 `按 AGENTS.md 执行：<需求>`。下表只列出需求部分，以及每种路由大致会得到什么。

| 路由 | 示例需求 | 预期结果 |
|---|---|---|
| **LITE** | 把“项目已经全部做完了，应该没有什么问题”改得更专业，给客户发邮件用。 | 直接在回复里给出可用的改写；不强制生成 run 目录。 |
| **BUILD** | 把 `inputs/sales.csv` 做成 Q3 复盘，交付 `report.md` 和 3 张图；计算收入、订单数、复购率与渠道贡献，所有数字都要能复算。 | run 目录里有 `BRIEF.md`、报告与图表、任务专属检查、`manifest.json` 与 `EVAL.md`。 |
| **FOUNDRY** | 帮我准备下周的董事会材料，主题是我们要不要在海外开新市场。现在只有一些零散想法，还没统一口径。 | 面向决策的成品：假设、选项、证据、风险与建议；复杂任务会比较多条路线并做独立验证。 |
| **META** | 给我做一个提示词系统，能把客户的一句模糊需求变成可交付的提案；要能持续改进，别给我一条大提示词。 | 渐进式模块化提示词系统：薄入口、路由、检查与测试，并带实际运行过的可运行入口/检查；不是一条大提示词，也不是只有目录说明。 |

仓库里的 [`shenzhen-ai-orchestrator`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/) 示例也是一次 FOUNDRY 路由的结果。B 可能先按 BUILD 开始，发现需求模糊、价值高或约束复杂后再按 FOUNDRY 处理。对抗性需求（例如要求伪造引用或承诺 100% 成功）由 B 的边界处理，不另设路由；行为用例见 [`out/prompt-foundry/CASES.md`](./out/prompt-foundry/CASES.md)。

执行模式与路由正交。`ORCH` 是可选的，适用于有多个可独立验收工作包、上下文压力或明显并行提速的任务：`foundry_run.py init --execution-mode ORCH` 与 `modules/15-orchestrate.md` 会落到 `orchestration/plan.json`、自包含会话任务书、新的顶层会话（串联/并行/混合）、结果记录与独立 verify 会话，由 `checks/orchestrate.py` 管理。会话内子代理不能替代这些外部会话。

> [!NOTE]
> A 与 B 是运行机制，不是文档模板。即使用户说“照 AGENTS.md/INDEX.md/modules 的结构来”，这次运行也要完成真正任务：普通文件任务用它们自己的格式与检查；只有当任务确实要造提示词系统时，才走 META 路由并交付可运行机制与实际运行证据。

## 4. 试用仓库里的示例

示例位于 [`out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/)。它是一套 DSH 编排系统，用 12 个全新的顶层会话生产单机像素游戏《模拟城市：深圳AI之都》。它**不是**游戏成品，目录里没有游戏源码、APK 或 EXE。

本节使用的术语（顶层会话、阶段门、修复会话、成本守卫等）见[术语表](./GLOSSARY.zh-CN.md)。

### 入口文件

| 文件 | 用途 |
|---|---|
| [`README.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/README.md) | 概览、文件地图与设计边界 |
| [`START-HERE.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/START-HERE.md) | 面向人的逐步上手说明 |
| [`SKILL.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/SKILL.md) | DSH 技能入口 |
| [`orchestrator.mjs`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/orchestrator.mjs) | 命令行工具：init / doctor / status / next / gate / run / unblock / install-skill |
| [`BRIEF.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/BRIEF.md)、[`EVAL.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/EVAL.md)、[`REVIEW_REPORT.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/REVIEW_REPORT.md)、[`STATE.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/STATE.md) | 这次示例运行的契约、证据与审查记录 |

### 运行要求

- **Node.js ≥ 20** 与 npm，用于示例的命令行工具。套件本身没有 npm 依赖。
- **DSH**，用于自动或手动执行示例的各个阶段。
- **自动模式**还需要可解析的 DSH CLI 与 headless 模型凭据；没有这些条件时使用手动模式。
- 后续的游戏生产阶段还需要浏览器/E2E 工具、Electron 打包环境以及 JDK/Android SDK；详见示例里的 `START-HERE.md`。

### 先试这些不会启动模型的命令

这些命令用于准备与查看流程，不会发起任何模型会话：

```bash
cd out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator
node orchestrator.mjs --help
node orchestrator.mjs doctor
node orchestrator.mjs init --run runs/shenzhen-ai-capital
node orchestrator.mjs status --run runs/shenzhen-ai-capital
node orchestrator.mjs next --run runs/shenzhen-ai-capital
```

- `doctor` 检查 DSH CLI、凭据提示与打包工具。它不打印密钥值，也不调用模型。自动模式不可用时它可能以非 0 退出，这是正常提示：改用手动模式或补足环境。
- `init` 创建一个独立的运行目录，包含工作区、种子与配置；默认不覆盖已有运行。
- `next` 写出下一个阶段的任务书，并打印一段新建顶层 DSH 会话时可直接粘贴的启动语；它不执行任务。
- `runs/` 是本地运行时目录，本仓库已通过 `.gitignore` 忽略。

### 手动模式——不需要 headless 凭据

1. 按上面的命令运行 `next`。
2. 新建一个顶层 DSH 会话，工作目录设为 `next` 打印的路径。
3. 粘贴它打印的启动语，等会话完成阶段任务后回到终端。
4. 运行门禁：

   ```bash
   node orchestrator.mjs gate --run runs/shenzhen-ai-capital --stage 00-charter
   node orchestrator.mjs status --run runs/shenzhen-ai-capital
   ```

5. 再运行 `next` 进入下一阶段。如果门禁失败，`next` 会生成修复任务书。

同样的“只准备下一步、不启动模型”的做法也可以用 `node orchestrator.mjs run --run runs/shenzhen-ai-capital --manual`。

手动模式无法实时强制单会话 token 上限，也无法拦截会话内子代理。需要硬性护栏时请使用自动模式；细节见示例里的 `docs/COST_CONTROL.md`。

### 自动模式——会产生真实模型用量

只有确认已具备 DSH CLI 与 headless 凭据，并接受模型用量成本时，才运行这一步。

如果 DSH Desktop 已经配置了 OpenCode Go：

```bash
node orchestrator.mjs init --run runs/shenzhen-ai-capital --provider opencode-go
node orchestrator.mjs doctor --run runs/shenzhen-ai-capital
node orchestrator.mjs run --run runs/shenzhen-ai-capital
```

如果走通用的 headless / DeepSeek 路径，先把 `DEEPSEEK_API_KEY` 配到环境变量或 `$DSH_HOME/.env`，然后运行：

```bash
node orchestrator.mjs init --run runs/shenzhen-ai-capital
node orchestrator.mjs run --run runs/shenzhen-ai-capital
```

`run` 会为每个阶段启动新的顶层 headless 会话，独立重跑阶段门禁，并在失败时开启修复会话。默认串行；`--jobs 2` 只并行同一并行组里互不依赖的阶段。默认全局上限为 24 个顶层会话、3,500,000 token；配置见 `config/orchestrator.config.json`。会话内子代理与 `workflow` 被刻意禁用。

如果要让同一并行组中互不依赖的阶段并行（当前是 QA 的两个阶段）：

```bash
node orchestrator.mjs run --run runs/shenzhen-ai-capital --jobs 2
```

这仍然属于自动模式，仍然会产生真实模型用量。

### 安装为 DSH 技能（可选）

```bash
node orchestrator.mjs install-skill --scope project --project-root <你的项目根>
```

也可以用 `--scope user` 安装到用户级。安装后，新建 DSH 会话可用 `/shenzhen-ai-orchestrator` 或自然语言加载它。安装只会复制套件，不会修改 DSH profile，也不会调用模型。

### 查看进度与恢复

```bash
node orchestrator.mjs status --run runs/shenzhen-ai-capital
```

运行记录保存在 run 目录里的 `state.json`、`reports/`、`handoffs/`、`gates/`、`logs/` 与 `prompts/`。如果某个阶段 blocked，先看状态与门禁证据，修好环境或任务契约后再执行：

```bash
node orchestrator.mjs unblock --run runs/shenzhen-ai-capital --stage <阶段 id>
node orchestrator.mjs run --run runs/shenzhen-ai-capital --stage <阶段 id>
```

不要为了通过门禁而降低验收标准或盲目提高限额。

### 对示例做自测

```bash
node --test --test-concurrency=1 tests/*.test.mjs
node checks/check-kit.mjs
```

这些测试使用假 DSH 运行器，不调用模型。示例的 `EVAL.md` 与 `REVIEW_REPORT.md` 记录了完整证据与已知限制。仓库刻意不包含完整的游戏生产结果；运行完整流程会消耗模型用量，并把游戏项目写到运行目录的工作区中。

## 5. 验证本仓库

在仓库根目录运行：

```bash
python3 checks/verify_a.py
python3 checks/verify_b.py out/prompt-foundry
```

两个检查都应退出 0；它们需要 Python 3.9+，只用标准库。`verify_a.py` 检查造厂工作区；`verify_b.py` 检查生成的 B 的结构、渐进式披露与继承性，并用有效/无效夹具检验 B 自带的检查器。它们能证明与不能证明什么，见 [README.zh-CN.md](./README.zh-CN.md) 的验证章节。

## 6. 边界与下一步

- A 与 B 的完整上限和下限约定见 [`LIMITS.zh-CN.md`](./LIMITS.zh-CN.md)。
- 设计所依据的研究论文与工程来源：[`REFERENCES.zh-CN.md`](./REFERENCES.zh-CN.md)。
- B 不保证产出的内容天然正确。它的检查是机械检查；语义质量仍需要独立验证和你的验收。
- 仓库里的示例是一个面向 DSH 的交付物。它的完整游戏生产流程没有在本仓库里端到端执行过；已记录的是套件自身的测试与环境探测。
- 要从 A 重新构建 B，请按根目录 [README.zh-CN.md](./README.zh-CN.md) 的快速开始，在 Harness 会话中运行 A。
- B 快照与示例目录各自附带一份 MIT 许可证；单独分发时请保留对应副本，见 [`out/prompt-foundry/LICENSE`](./out/prompt-foundry/LICENSE) 与 [示例 LICENSE](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/LICENSE)。本仓库采用 MIT 许可证。
- 问题与建议：[提交 Issue](https://github.com/cloudy-wong/prompt-foundry-bootstrapper/issues)。
