<a name="readme-top"></a>

<div align="center">
  <h1>Prompt Foundry Bootstrapper</h1>
  <p><strong>用一个渐进式工作区，造出可验证的提示词生产系统。</strong></p>
  <p>
    <strong>简体中文</strong> · <a href="./README.md">English</a>
  </p>
  <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.9+">
  <a href="./DESIGN.zh-CN.md"><img src="https://img.shields.io/badge/Architecture-progressive%20disclosure-6f42c1?style=for-the-badge" alt="渐进式按需加载"></a>
  <a href="./checks/verify_b.py"><img src="https://img.shields.io/badge/Checks-deterministic-brightgreen?style=for-the-badge" alt="确定性检查"></a>
  <a href="./out/prompt-foundry/"><img src="https://img.shields.io/badge/Output-verified%20deliverables-blue?style=for-the-badge" alt="经校验的交付物"></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge" alt="MIT 许可证"></a>
  <a href="https://github.com/cloudy-wong/prompt-foundry-bootstrapper/releases"><img src="https://img.shields.io/badge/Release-v1.1.1-blue?style=for-the-badge" alt="v1.1.1 发布"></a>
  <a href="https://github.com/cloudy-wong/prompt-foundry-bootstrapper/actions/workflows/ci.yml"><img src="https://github.com/cloudy-wong/prompt-foundry-bootstrapper/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <hr>
</div>

Prompt Foundry Bootstrapper（下文简称 A）是一套自包含、按阶段加载的 AI Harness 工作区。运行一次，它会在 [`out/prompt-foundry/`](./out/prompt-foundry/) 中造出 Prompt Foundry（下文简称 B）。B 是一个可复用的提示词生产系统：用户给它一句话、一个清晰需求或一段复杂背景，它会自行路由、只加载需要的模块、产出真实交付物，并用确定性脚本验收。

```text
你给 Harness 一个启动指令
        │   A：路由 → 构建 → 校验 → 交接
        ▼
B：Prompt Foundry（out/prompt-foundry/）
        │   用户给 B 一句话、清晰需求或复杂背景
        ▼
C：报告 / 代码 / 分析 / 计划 / 提示词系统 / …
```

A 不替用户完成某个一次性任务，也不是一条完整提示词。它的成功标准很具体：**执行一次后，`out/prompt-foundry/` 里会有一个下一次 Harness 会话可以直接使用的 B。**

关于 A 与 B 最低保证什么、最好能达到什么，见 [`LIMITS.zh-CN.md`](./LIMITS.zh-CN.md)。

本仓库与示例中的术语（渐进式按需加载、T-id、阶段门、成本守卫等）见 [`GLOSSARY.zh-CN.md`](./GLOSSARY.zh-CN.md)。

> [!IMPORTANT]
> A 有意保持薄入口。`AGENTS.md` 是入口，`ROUTER.md` 是加载地图；其余文件只在当前阶段需要时加载。执行 A 时只写 `out/` 与 `work/`，造厂套件（`AGENTS.md`、`ROUTER.md`、`modules/`、`seed/`、`templates/`、`checks/`、`DESIGN.md`、`DESIGN.zh-CN.md`）是只读资产。

> [!WARNING]
> A 与 B 是**运行机制，不是文档模板**。它们的文件规定 Harness 现在要执行什么（路由、写状态、产出、检查、交接），不是要复制到其他交付物里的目录样式。把这些文件重新整理成相似目录并不算运行。B 的检查器会拒绝未声明 route 的交付、缺少 `STATE.md` 的非 LITE 交付，以及没有可运行代码 `task_checks` 脚本的 META 交付。

## ⚡ 快速开始

### 获取代码

```bash
git clone https://github.com/cloudy-wong/prompt-foundry-bootstrapper.git
cd prompt-foundry-bootstrapper
```

### 直接使用已经生成的 B

1. 把 Harness 会话的工作目录设为 [`out/prompt-foundry/`](./out/prompt-foundry/)。
2. 发送：

   ```text
   按 AGENTS.md 执行：<你的一句话需求>
   ```

3. B 开始一次运行：先读 `AGENTS.md` 与 `INDEX.md`，选择路由与执行模式；`BUILD/FOUNDRY/META` 先运行 `python checks/foundry_run.py init ...` 建立 `foundry-run/<slug>/STATE.json` 与 `STATE.md`，只用 `gate` 推进阶段，再加载并执行当前需要的模块、playbook、模板与检查。

不需要手工挑文件，也不用预先读完全部模块。

以仓库里的示例交付物为参考的完整步骤，见 [`USAGE.zh-CN.md`](./USAGE.zh-CN.md)。

### 从 A 重新构建 B

1. 把 Harness 会话的工作目录设为仓库根目录。
2. 发送：

   ```text
   按 AGENTS.md 执行：生产 Prompt Foundry。
   ```

3. A 读取 `ROUTER.md` 并按阶段推进，把 B 写入 `out/prompt-foundry/`，同时在 `work/` 记录状态与验证证据。
4. 验证结果：

   ```bash
   python3 checks/verify_a.py
   python3 checks/verify_b.py out/prompt-foundry
   ```

   两个检查通过时退出码为 `0`。当前阶段触发的检查真正通过之前，不要认为 B 已交接完成。

### 运行要求

| 要求 | 说明 |
|---|---|
| Harness | 具备文件读写与命令执行能力；当前实现使用 DSH。 |
| Python | 确定性检查需要 3.9+；只用标准库，不需要 `pip install`。 |
| 网络 | 运行检查不需要网络。 |

### 输入

| 输入 | 默认值 | 用途 |
|---|---|---|
| `{target_path}` | `out/prompt-foundry/` | B 的生成位置。 |
| `{extra_brief}` | seed 合同 | 可选的额外要求。它可以调整 B，但不能削弱 B 的合同。 |

## 🧭 A 怎样工作

A 按显式阶段推进：路由决定当前阶段该读什么，状态文件记录已经发生了什么。

| 阶段 | 触发 | 加载 | 产出 |
|---|---|---|---|
| 启动 | 一次运行刚开始 | `modules/00-builder-contract.md`、`seed/00-nested-goal.md` | `work/STATE.md`、确认目标与边界 |
| 设计 B | 准备生成工作区 | `modules/10-build-b.md`、`seed/01-b-contract.md`、`seed/02-architecture.md` | 蓝图与 B 的骨架 |
| 生成 | 写模块、playbook、引用库与检查 | 当前触发的 modules、seeds 与 `templates/` | `out/prompt-foundry/` |
| 校验与修补 | B 的文件已就位 | `modules/20-verify-repair.md`、`checks/verify_b.py` | `work/verify.json`、`work/SMOKE.md`；必要时做最小修补 |
| 交接 | 检查通过或到达停机条件 | `modules/30-handoff.md` | 文件树、检查结果、一句话启动方式、剩余风险 |

运行中断后，下一次会话从 `work/STATE.md` 继续，不必从头重来。完整路由表见 [`ROUTER.md`](./ROUTER.md)。

## 🧱 B 继承了什么

B 不是 A 的文字副本，而是一个新的、可整体搬走的工作区，继承同一组运行原则：

- **薄入口 + 显式路由。** `AGENTS.md` 写身份、边界与完成条件；`INDEX.md` 把触发条件映射到模块。
- **运行协议先于目录形态。** 入口先驱动路由与状态落盘，再执行、检查与交接，并明确禁止仿写其目录布局；交付物是提示词系统时，必须有可运行机制与真实运行证据。
- **程序化运行与外部复核。** 非 LITE 运行由 `checks/foundry_run.py` 承载阶段状态机；`verify`/`package` 的 gate 会实际执行 `run_checks.py --run-task-checks` 与声明的任务检查。不写状态的 `verify` 命令（会实际执行声明的任务检查）让外部编排器或 CI 做最终复核。任务过大或可并行时可用 `ORCH` 执行模式，由 `checks/orchestrate.py` 管理新的顶层会话、显式计划、任务书/结果与独立验证会话。
- **渐进式披露。** 只加载当前路由、playbook 与参考；22 篇论文的方法库按需读取。
- **契约先于生成。** 文件类任务先写 `BRIEF.md` 与验收测试（`T1…`）；复杂任务保留真正不同的候选，并按验收项择优。
- **确定性检查。** `checks/run_checks.py` 检查交付包结构、清单条目、T-id 覆盖与占位。任务专属的计算和测试要声明并记录，不靠模型的主观判断。
- **独立验证与有限修补。** 由非作者视角的验证者寻找反证；失败转成短反馈，一次只做局部修补，并在有限轮数后停机。
- **单写者 + 有限子代理。** 最终写入与综合由主线程负责；子代理只做独立调研、只读审查或独立验证。
- **文件即状态。** 进度、决策、失败与下一步写入 `foundry-run/<slug>/STATE.md`，因此可以续跑。
- **护栏与人工确认闸门。** 破坏性操作、覆盖重要文件、花费、凭据与核心规则变更都需要明确确认。

B 自己的文档是自包含的：只使用 B 目录下的路径，整体搬走也不用改文档。

## 📦 使用 B

B 不会把所有请求都塞进同一套重流程，而是按清晰度、风险与价值路由：

| 路由 | 适用情况 | 典型产出 |
|---|---|---|
| **LITE** | 清晰、低风险、一步可完成 | 直接回答、改写、小修改 |
| **BUILD** | 需求清晰，且要交付结构化成品 | 报告、代码改动、分析、计划 |
| **FOUNDRY** | 模糊、高价值、约束多 | 策略、带研究依据的决策、含候选与验证的复杂成品 |
| **META** | 构建或改进提示词系统 | 模块化工作区，而不是一条大提示词 |

交付类型 playbook 覆盖 `document`、`code`、`analysis` 与 `prompt-system`。会产出文件的任务会留下一个 run 目录，里面有 `BRIEF.md`、成品、`manifest.json`、`EVAL.md` 与 `STATE.md`。

四种路由的示例请求见[使用说明](./USAGE.zh-CN.md)。

如果目标 Harness 支持 Agent Skills 开放标准，可以用一个极薄的 `SKILL.md` 指向 `INDEX.md` 作为适配器；它是可选项，不替代 `AGENTS.md`。

## 🚀 使用示例

完整步骤见 [`USAGE.zh-CN.md`](./USAGE.zh-CN.md)：包含四种路由的示例请求，以及示例的手动与自动路径。它以仓库里附带的 [`out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/) 作为参考输出。

最短路径：

1. 在 Harness 中打开 [`out/prompt-foundry/`](./out/prompt-foundry/)，发送一句话需求。B 会把结果写到 `foundry-run/<slug>/`，里面有 `BRIEF.md`、`EVAL.md`、`manifest.json` 与 `STATE.md`。
2. 查看仓库里这个已包含的结果。它是一套用于 12 阶段游戏生产流程的 DSH 编排套件，不是游戏成品。
3. 先试不会调用模型的安全命令：

   ```bash
   cd out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator
   node orchestrator.mjs --help
   node orchestrator.mjs doctor
   node orchestrator.mjs init --run runs/shenzhen-ai-capital
   node orchestrator.mjs next --run runs/shenzhen-ai-capital
   ```

`next` 会打印任务书与一段新建顶层 DSH 会话时使用的启动语。`run` 会自动执行这些会话，但会消耗真实模型用量；没有 headless 凭据时，请走手动模式（`next` → 新会话 → `gate`）。A 与 B 本身是 Harness 中立的；这个示例面向 DSH。自动模式不可用时，`doctor` 可能以非 0 退出，这是环境提示，不代表安装失败。

## 🗂 目录结构

```text
.
├── AGENTS.md                  薄入口：身份、输入、流程、检查
├── ROUTER.md                  阶段 → 要加载的文件；禁止预读全部
├── README.md                  英文 README
├── README.zh-CN.md            简体中文 README（本文件）
├── USAGE.md                   英文使用说明
├── USAGE.zh-CN.md             使用说明（本文件）
├── REFERENCES.md              英文文献与技术引用
├── REFERENCES.zh-CN.md        参考文献与技术引用（本文件）
├── LICENSE                    MIT 许可证
├── .gitignore                 忽略本地运行状态、Python 缓存与密钥
├── CONTRIBUTING.md            英文贡献指南
├── CONTRIBUTING.zh-CN.md      参与维护说明（中文）
├── SECURITY.md                英文安全策略
├── SECURITY.zh-CN.md          安全策略（中文）
├── .github/                   CI 工作流、Issue 与 PR 模板
├── DESIGN.md                  设计取舍与来源（英文）
├── DESIGN.zh-CN.md            设计说明（本文件）
├── manifest.json              A 的机器可读伴随清单
├── modules/                   造厂阶段（契约、构建、验证、交接、恢复）
├── seed/                      B 的硬合同、架构、验收、测试、论文综合
│   └── sources/               四组论文的逐篇笔记
├── templates/                 B 骨架与参考检查器
├── checks/
│   ├── papers.json            22 篇论文覆盖清单
│   ├── verify_a.py            检查 A 自身的结构与预算
│   └── verify_b.py            检查 B 的结构与继承行为
├── out/prompt-foundry/        已生成的 B（随仓库分发）与一个示例运行
└── work/                      本地运行状态（已 gitignore，不随仓库分发）
```

`out/` 包含已生成的 B 与随仓库附带的示例运行；`work/` 是 A 产生的本地运行状态，不纳入版本控制。造厂套件本身不依赖它们预先存在。

## ✅ 验证

从仓库根目录运行：

```bash
python3 checks/verify_a.py
python3 checks/verify_b.py out/prompt-foundry
```

- [`checks/verify_a.py`](./checks/verify_a.py) 检查 A 的必需文件、入口预算、模块加载头、seed 路由、论文数量、占位残留、清单与夹具行为。
- [`checks/verify_b.py`](./checks/verify_b.py) 检查 B 的结构、渐进式披露约束、必需行为、论文覆盖、自包含性，以及 B 自己的检查器能否通过有效/无效夹具。

两个脚本都支持用 `--json` 输出机器可读结果。

GitHub Actions 会在推送到 `main` 和 pull request 时运行这些检查、示例的 Node 测试与 `checks/check-kit.mjs`；见 [`.github/workflows/ci.yml`](./.github/workflows/ci.yml)。它们覆盖结构与夹具，不执行 B 四种路由的端到端模型行为。

B 自带检查器：

```bash
cd out/prompt-foundry
python3 checks/run_checks.py --help
python3 checks/run_checks.py foundry-run/<slug>
```

它要求交付包声明 `route`，并检查声明的文件、T-id 覆盖、占位与 task_checks 声明；对非 LITE 路由还要求 `STATE.md` 包含“目标 / 当前阶段 / 下一步”（或等价英文），对 META 路由还要求至少一条 `task_checks` 声明了存在、非空且可运行的代码 `script`（如 `.py`/`.sh`/`.mjs`，不接受 `.md`/`.txt`）。它**不能证明内容正确**；语义质量仍取决于本次运行的独立验证、真实工具证据和你的验收。任务专属命令与真实退出码记录在 `EVAL.md`。

B 还自带运行控制器：

```bash
cd out/prompt-foundry
python3 checks/foundry_run.py --help
python3 checks/foundry_run.py selftest
python3 checks/orchestrate.py --help
python3 checks/orchestrate.py selftest
```

`foundry_run.py` 管理状态与阶段 gate，并运行负例/变异自测；`orchestrate.py` 校验 ORCH 计划与会话结果。外部编排器或 CI 可要求 `python3 checks/foundry_run.py verify --slug <slug>` 退出 `0`；它会重新执行最终检查，而不是相信 `EVAL.md`。

## 📖 文档导航

| 阅读 | 用途 |
|---|---|
| [`AGENTS.md`](./AGENTS.md) | 运行 A 的入口与硬边界 |
| [`ROUTER.md`](./ROUTER.md) | 每个阶段该加载哪些文件 |
| [`DESIGN.zh-CN.md`](./DESIGN.zh-CN.md) | 为什么这样组织，以及采纳或拒绝了哪些工程模式 |
| [`LIMITS.zh-CN.md`](./LIMITS.zh-CN.md) | A 与 B 最低保证什么、最好能达到什么，以及哪些限制无法消除 |
| [`seed/INDEX.md`](./seed/INDEX.md) | seed 加载地图与 22 篇论文库的结构 |
| [`out/prompt-foundry/README.md`](./out/prompt-foundry/README.md) | 从使用者角度启动 B |
| [`USAGE.zh-CN.md`](./USAGE.zh-CN.md) | 以仓库内示例交付物为参考的完整使用步骤 |
| [`REFERENCES.zh-CN.md`](./REFERENCES.zh-CN.md) | 完整书目：22 篇论文与工程来源 |
| [`GLOSSARY.zh-CN.md`](./GLOSSARY.zh-CN.md) | A、B 与随附示例中的术语解释 |
| [`CONTRIBUTING.zh-CN.md`](./CONTRIBUTING.zh-CN.md) | 贡献流程、本地检查与 Pull Request 约定 |
| [`SECURITY.zh-CN.md`](./SECURITY.zh-CN.md) | 支持的版本、安全范围与私密漏洞报告 |
| [`out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/README.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/README.md) | 由 B 产出的一个完整 FOUNDRY 示例 |
| [`LICENSE`](./LICENSE) | MIT 许可证条款 |
| [`manifest.json`](./manifest.json) | A 的机器可读伴随清单 |

## 🧠 设计要点

完整论证见 [`DESIGN.zh-CN.md`](./DESIGN.zh-CN.md)。简明版：

1. **最小复杂度优先。** 先走能满足需求的最轻路径；只有当前路由证明值得时，才增加候选、独立验证或更多代理。
2. **显式控制流。** 路由与状态文件让当前阶段和下一步都可以检查。
3. **渐进式披露。** 常驻上下文保持小；流程、参考和模板都放在触发条件之后。
4. **确定性交给脚本。** 文件是否存在、清单、占位、链接、编号和可复算数字由代码检查，不靠模型的信心。
5. **契约先于生成。** 在路由要求的任务里，先写验收测试与非目标，再产出。
6. **生成者与验证者分离。** 作者不能是唯一的验证者。
7. **有限修补。** 短反馈、一次改一处、有限重试、诚实停机。
8. **单写者、共享上下文。** 默认由主线程完成最终写入与综合；子代理只做可合并的独立工作。
9. **护栏与可观测性。** 预检、确认闸门、错误压缩与最小轨迹。

A 有意不把常驻群聊、无界多代理辩论、自动长期记忆写入与单条大提示词打包作为基线。

## 🤝 参与维护

本仓库现已公开，欢迎通过 [Issues](https://github.com/cloudy-wong/prompt-foundry-bootstrapper/issues) 与 Pull Request 提交问题、修复与建议。完整流程见 [CONTRIBUTING.zh-CN.md](./CONTRIBUTING.zh-CN.md)，漏洞请按 [SECURITY.zh-CN.md](./SECURITY.zh-CN.md) 私密报告。以下规则适用于所有改动：

1. 修改前先读 `AGENTS.md`、`ROUTER.md` 与相关模块。
2. 保持渐进式披露。不要把模块、参考或检查折叠进入口或一条提示词。
3. 改动 B 的合同或结构时，同步更新 `manifest.json`、受影响的检查与相关文档。
4. 运行覆盖本次改动的检查，并记录真实结果，而不是预期结果。
5. B 的文档必须自包含：不引用 `out/prompt-foundry/`，也不提构建过程。
6. 用清晰的提交信息提交。外部贡献请使用 fork + Pull Request；维护者可以直接 push 到 `origin/main`。

只读边界在执行 A 时生效；对造厂套件的维护修改应在两次运行之间进行。设计变更请同步更新 `DESIGN.md` 与 `DESIGN.zh-CN.md`，或在提交信息中说明理由。做运行时测试时，加入真实输入，并记录命令与退出码。

## 📈 项目状态

- A 是一个薄入口、显式路由的工作区，并有针对自身结构与 B 继承性的确定性检查。
- 已生成的 B 与一个示例运行位于 [`out/prompt-foundry/`](./out/prompt-foundry/)，B 设计上可以整体搬走、独立使用。
- 运行时状态与验证证据写入 `work/`，不纳入版本控制。LITE/BUILD/FOUNDRY/META 等行为用例仍包含逻辑推演，并需要在更多真实需求上完成端到端实测。
- 下一步：用更多真实任务检验 B，根据证据收紧路由，并持续对照原始论文核对引用。

## 📜 许可证

本项目采用 [MIT 许可证](./LICENSE) 发布。Copyright © 2026 cloudy-wong。生成的 B 快照与随附示例目录各自附带一份许可证副本，便于单独分发。

## 📚 参考文献

完整书目见 [`REFERENCES.zh-CN.md`](./REFERENCES.zh-CN.md)：22 篇关于提示编程、进化式提示优化、智能体组合与记忆、隐空间推理的研究论文，以及 Anthropic、Agent Skills、Cognition、HumanLayer、OpenAI、Microsoft 与 Manus 的公开工程来源。

选列：

- Khattab 等，*[DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines](https://arxiv.org/abs/2310.03714)*（arXiv:2310.03714，2023）。
- Pryzant 等，*[Automatic Prompt Optimization with "Gradient Descent" and Beam Search](https://arxiv.org/abs/2305.03495)*（EMNLP 2023）。
- Agrawal 等，*[GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning](https://arxiv.org/abs/2507.19457)*（ICLR 2026）。
- Anthropic，*[Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents)*。
- Anthropic，*[Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)*。

论文借用方式、边界与设计理由见 [`seed/03-paper-synthesis.md`](./seed/03-paper-synthesis.md)、[`seed/sources/`](./seed/sources/)、[`seed/06-external-patterns.md`](./seed/06-external-patterns.md)、[`DESIGN.zh-CN.md`](./DESIGN.zh-CN.md) 与 B 的 [`references/paper-methods.md`](./out/prompt-foundry/references/paper-methods.md)。

## 🙏 致谢

- 设计参考了 Anthropic、Cognition、HumanLayer、OpenAI、Microsoft 与 Manus 的公开工程实践；完整列表见 [`DESIGN.zh-CN.md`](./DESIGN.zh-CN.md)。
- 方法库综合自 22 篇论文；见 [`seed/03-paper-synthesis.md`](./seed/03-paper-synthesis.md)、[`seed/sources/`](./seed/sources/) 与 [`out/prompt-foundry/references/paper-methods.md`](./out/prompt-foundry/references/paper-methods.md)。
- 感谢所有以公开工作让这些模式可被检验的人。
