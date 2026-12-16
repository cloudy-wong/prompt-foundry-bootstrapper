# 设计说明

[English](./DESIGN.md) · **简体中文**

本文件解释“为什么是这些文件、为什么不是一条大提示词”。执行 A 时不必先读它；设计 B、验收或继续演化时再按需读。外部来源的逐项核对见 `seed/06-external-patterns.md`。

## 1. 问题的本质

把一个系统压进一条提示词会同时遇到四个问题：

1. **上下文是有限资源**：上下文变长后，注意力与中段信息利用率下降（“context rot”）。把所有流程、模板、参考和检查都塞进入口，会降低信噪比。
2. **可维护性差**：任何小改动都要整篇重写，容易引入回归，也没有可局部验证的单元。
3. **机械检查被模型化**：本可确定判定的结构、路径、数字、占位、链接都被交给模型“看一眼”，结果不可重复。
4. **演进困难**：没有模块边界，就无法只改一个阶段，也无法把成功/失败经验写回特定位置。

所以 A 以“**渐进式 Agent 工作区**”为基线：薄入口、路由、按需模块、交付类型 playbook、确定性脚本、文件状态。B 不是 A 的内容复制品，而是**继承这些设计特性**的新工作区。

## 2. 九个设计决定

### 2.1 Workflow first：先最小复杂度
不是所有请求都需要多代理或长循环。B 把任务分成 LITE / BUILD / FOUNDRY / META：简单任务走直接路径；只有清晰但复杂、模糊高价值或系统构建任务才增加候选、独立验证或 playbook。这与 Anthropic 的 workflow-first 建议和 Azure 的“从最低复杂度开始”一致。

### 2.2 显式控制流 + 文件状态
入口不负责记住所有决策；`INDEX.md`（A 是 `ROUTER.md`）描述“现在该加载什么”，状态文件描述“已经做了什么”。控制流是显式的，状态可以重建、检查点可以恢复，符合 12-Factor Agents 的 own control flow / stateless reducer 思路。

这也缓解了一个常见误导：渐进式工作区容易被当成“怎样组织文档”的参考，而不是要执行的运行机制。因此入口先写运行协议（路由 → 写状态 → 加载 → 产出 → 检查 → 交接），并明确禁止仿写目录布局。交付物本身是提示词系统时，合同要求可运行机制与真实运行证据，B 的检查器会强制 `STATE.md` 与 META 的可运行 `task_checks` 脚本。目录结构只是承载，不是交付物。

可执行控制更进一步：非 LITE 运行由 `checks/foundry_run.py` 承载阶段状态机，gate 会实际执行声明的任务检查，不写状态的 `verify` 为外部编排器或 CI 重新执行最终检查（包括声明的任务检查）。`ORCH` 是另一种执行模式，由 `checks/orchestrate.py` 实现：它记录计划、自包含的任务书与结果，支持在新的顶层会话中串联/并行/混合执行，并要求独立 verify 会话。这提高了伪完成的成本，但仍不能替代语义验收与独立验收。

### 2.3 渐进式披露
常驻信息只有入口与索引；模块正文、参考、模板和脚本按触发加载。Agent Skills 的三层披露（metadata → SKILL.md 正文 → references/scripts）正是这一模式的标准化形态；A/B 的模块头与 INDEX 是它的 Harness 中立实现。可选的薄 `SKILL.md` 只做适配器，不复制正文。

### 2.4 确定性交给脚本，语义交给模型
文件存在、清单、占位、链接、T-id 覆盖、数据复算、代码测试等由脚本判定；模型负责需求解读、写作、候选比较与风险判断。这样脚本的退出码是硬边界，模型不能靠“我觉得没问题”越过。B 的 `checks/run_checks.py` 是这一原则的运行时载体；`verify_b.py` 会用有效/无效 fixture 以及 route、STATE、META 运行机制的正反用例测试它。

### 2.5 契约先于生成，独立验证先于交付
用 `BRIEF.md` 把功能要求、非目标、假设和验收测试（T1…）固定下来；生成者与验证者分离，验证失败必须能落到具体的验收项。对高价值任务用 2–3 条真正不同的路线，以 Pareto/择优处理多目标，而不是一个模糊总分。

### 2.6 局部修补与 maker–checker
失败转成短反馈，只改失败指向的最小位置，重跑受影响检查；设 2 轮无改善/3 轮修补/预算等停机条件。这与 Anthropic 的 evaluator–optimizer、Azure 的 maker–checker、ProTeGi/GEPA 的局部反馈一致。默认不做无界多代理辩论；成本高、冲突难收敛，而且缺少清晰验收。

### 2.7 单写者 + 有限子代理
Anthropic 的多代理研究系统在“广度优先、可并行的检索/调查”上有效，但 Cognition 提醒：多个子代理如果各自做隐含决定，最终会合并出互相矛盾的产物。因此 B 默认一个主线程拥有最终写入与综合；子代理只做独立调研、只读审查、独立验证或互不依赖的子产物，并把结果压缩为摘要/文件返回。并行写入只在主线程合并并重新验收时使用。

ORCH 不是会话内子代理扇出。它是一种执行模式：使用新的顶层会话、明确预算、互不重叠的写范围、每会话任务书/结果与独立的 verify 会话；worker 不得再嵌套编排。主线程仍是集成者与最终写者，验证会话则刻意保持独立。

### 2.8 上下文压缩、结构化笔记和复述
Anthropic 的 context engineering 建议用 compaction、structured note-taking 和子代理隔离长时程上下文；Agent Skills 也强调按需读取。B 的阶段开始重读“目标/当前阶段/下一步”，阶段结束更新状态；旧工具输出压成结论/路径，**决策、约束、未决问题、失败原因必须保留**。这让长任务可续跑，同时降低漂移和上下文污染。

### 2.9 Guardrails、HITL、可观测性和工具接口
开工先做轻量预检（不可行、权限、明显安全风险）；发布、覆盖重要文件、花费、凭据与核心规则变更走确认闸门。状态/记录最少保留路由、加载、命令、验收、失败和修补轨迹。脚本有 `--help`、确定退出码和简短错误；避免大量含糊、重叠的工具。这分别来自 OpenAI Agents SDK 的 guardrails/HITL/tracing 与 Anthropic 的 ACI（agent-computer interface）建议。

## 3. 没有作为基线的模式

- **常驻 group chat / 多代理辩论**：高成本、上下文难共享、容易产生无界对话；仅在高风险且需要独立视角时用 maker–checker 或独立审查。
- **默认 magentic / 动态管理网络**：对大多数一句话需求过重；B 的动态规划由阶段模块承担。
- **隐状态、权重训练、几何计算作为核心**：论文提供了启发，但纯文本、黑盒 Harness 无法访问这些内部量。B 只借用可观察过程：证据锚定、有限迭代、候选比较、路径成本。
- **自动把每次对话写入长期记忆**：容易污染；B 只写经核验的模式卡，有来源、日期、边界、容量与回滚，核心规则修改要确认。
- **把 B 打包成一条完整提示词**：与渐进披露、局部修补、脚本化检查冲突；即使交付物是提示词系统，也必须生成模块化工作区。
- **把 A/B 当成文档组织模板**：只仿写目录布局或模块清单不是交付，也没有执行证据；运行机制、可运行检查与真实结果才是。

## 4. A 与 B 的映射

| A 的资产 | 作用 | B 继承方式 |
|---|---|---|
| `AGENTS.md` + `ROUTER.md` | 薄入口 + 阶段路由 | `AGENTS.md` + `INDEX.md`，只常驻这两份 |
| `modules/` | 造厂阶段说明 | B 的阶段模块（意图、契约、计划、生产、验证、修补、打包、记忆） |
| `seed/` | 目标合同、论文综合、外部模式、验收与用例 | B 的合同、引用库、验收、CASES |
| `templates/B_RUN_CHECKS.py` | 对交付包的确定性检查 | B 的 `checks/run_checks.py` + 任务专属脚本 |
| `seed/06-external-patterns.md` | 外部模式核实与取舍 | 落到 B 的单写者、压缩、护栏、重试、轨迹和行为约束 |
| `DESIGN.zh-CN.md`（本文件；英文版为 `DESIGN.md`） | 人类可读的设计解释 | 可按需写进 B 的 README/设计说明，但不复制进入口 |

A 还带一份 `manifest.json` 作为机器可读伴随清单（入口、路由器、模块、种子、模板、检查、默认目标目录、继承特性）。它不替代 `AGENTS.md`，也不承载完整提示词，只让 Harness 适配器、校验器和安装器有稳定字段可读。A 与 B 的相对路径都以各自入口文件所在目录为基准；B 的文档不能引用 A 的构建路径、构建方或构建验收过程，这样 B 才能整体搬走。

## 5. 外部来源

- Anthropic：[Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents)、[Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)、[Equipping agents with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)、[How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)。
- Agent Skills 开放标准：[Specification](https://agentskills.io/specification)。
- Cognition：[Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents)。
- HumanLayer：[12-Factor Agents](https://github.com/humanlayer/12-factor-agents)。
- OpenAI：[Agents SDK](https://openai.github.io/openai-agents-python/)。
- Microsoft Learn：[AI agent orchestration patterns](https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/ai-agent-design-patterns)。
- Manus：[Context Engineering for AI Agents](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus)（仅用于稳定前缀/缓存线索）。

这些是工程实践/设计来源，不是 22 篇论文；B 的论文引用库只对论文集合负责，二者不混写。

22 篇论文与工程来源的完整书目、链接与核对日期见 [`REFERENCES.md`](REFERENCES.md)（中文：[`REFERENCES.zh-CN.md`](REFERENCES.zh-CN.md)）。
