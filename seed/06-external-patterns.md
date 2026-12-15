# 06 · 外部模式核实：超出你已提出的模式

核对日期：2026-12-15（Asia/Shanghai）。这里核对的是公开的工程/设计文档，不是论文；它们用于补充设计判断，不能替代任务结果验证。部分页面在核对后被更新，最终以文中链接的版本为准。

## 结论先行

已核实“渐进式披露 + 脚本化确定性检查”是 **Agent Skills** 的核心设计；但你还可以安全地纳入以下模式：

- **workflow first / 最小复杂度**：能用一个有界工作流解决，就不要先上自治多代理。
- **显式路由 + 链式阶段 + 闸门**：入口只路由，阶段之间放可编程检查。
- **evaluator–optimizer / maker–checker**：生成者和独立检查者分离，先定验收再循环，设上限。
- **context engineering**：最小充分上下文、按需检索、压缩、结构化笔记与“复述/reinforcement”。
- **单写者规则**：默认一个主写者/最终集成者；子代理做只读研究或独立验证，避免并行写入互相矛盾。
- **guardrails + HITL**：输入/输出检查，重要不可逆动作走明确的确认闸门。
- **持久执行与错误压缩**：阶段检查点、可暂停/恢复、只对瞬时错误有限重试。
- **显式控制流与状态归约**：文件状态是事实源，入口/索引是控制流，不依赖隐含对话记忆。
- **可观测性**：保留路由、加载、命令、检查、失败与修补的最小轨迹。
- **工具接口质量（ACI）**：脚本有 `--help`、确定退出码、清晰错误、无隐藏依赖；工具少而清晰。
- **Agent Skills 兼容**：三层渐进披露、脚本可作为“工具”而不必读入上下文；可作为可选适配器，不强制。

## 逐项核对与取舍

| 模式 | 来源 | 在本交付物中的用法 | 决定 |
|---|---|---|---|
| Workflow first / 最低足够复杂度 | Anthropic《Building Effective Agents》；Azure 编排指南 | A 用造厂流程，B 用 LITE/BUILD/FOUNDRY/META；不为简单任务引入多代理 | 采用；已体现在路由，应明确为原则 |
| Workflow：Prompt chaining + gate | Anthropic | A 的阶段模块；B 的阶段模块与 `checks/`；阶段之间放检查 | 采用；已具备，须显式检查 |
| Workflow：Routing | Anthropic；Azure handoff | B 的 LITE/BUILD/FOUNDRY/META；交付类型 playbook；A 的 ROUTER | 采用；已具备 |
| Workflow：Parallelization（分段/投票） | Anthropic | 独立研究、独立验证、多个候选；不用于互相依赖的写入 | 采用为按需模式，不默认全开 |
| Orchestrator–workers | Anthropic 多代理研究系统 | 主代理负责综合；子代理负载压成摘要/文件；限制数量和调用预算 | 条件采用；B 不得默认启动无界子代理 |
| Evaluator–optimizer / maker–checker | Anthropic；Azure 的 maker-checker 与 group chat 讨论 | B 的 `40-verify` / `50-repair`；验收测试 + 独立检查 + 迭代上限 | 采用；取代无界“多代理辩论” |
| Context engineering / 最小充分上下文 | Anthropic《Effective context engineering》 | 薄入口 + 按需模块；大材料用路径与片段；不预读全部 | 采用；已是 A/B 主骨架 |
| JIT 检索 / 渐进式披露 | Anthropic；Agent Skills | `INDEX.md` 只列触发条件；需要时用工具读正文；先摘要后细读 | 采用 |
| 三层披露（metadata → SKILL.md 正文 → references/scripts） | Anthropic Agent Skills；Agent Skills 规范 | A/B 的模块头、INDEX、按需读的 references/templates；可作为可选 `SKILL.md` 适配器 | 采用；不改变现有入口 |
| 脚本作为工具，不必读入上下文 | Anthropic Agent Skills；Agent Skills 规范 | 校验器/计算脚本直接运行；文档只给用法和输出位置 | 采用；所有确定性判定已脚本化 |
| Compaction / 结构化笔记 / 复述（recitation） | Anthropic context engineering | 每阶段更新 `work/STATE.md`，入口读取“当前目标/下一步”；压缩旧工具输出，保留决策、失败和未决问题 | 采纳为明确要求 |
| 单线程写者与共享上下文 | Cognition《Don’t Build Multi-Agents》 | 默认一个主写者；子代理只做独立调研、只读审查或独立验证；共享 `BRIEF.md` 和结论，再合并 | 采纳为硬规则；避免并行写入冲突 |
| 输入/输出护栏 + HITL | OpenAI Agents SDK | 开工前预检；不可逆动作走确认；输出走质量门 | 采用；与现有闸门合并 |
| Durable execution / 暂停恢复 / 检查点 | Anthropic 多代理系统；12-Factor Agents | 文件状态、阶段检查点、中断恢复；不要依赖隐式会话 | 采用 |
| 错误压缩 / 有限重试 | 12-Factor Factor 9 | 失败转成“失败项 + 短原因 + 下一步”；瞬时错误有限重试；确定性检查失败不重试 | 采纳为修补/恢复规则 |
| Own control flow / stateless reducer | 12-Factor Factors 3/5/8/12 | `ROUTER.md` / `INDEX.md` 是控制流；状态文件可重建；避免把所有状态塞进上下文 | 采用 |
| Observability / tracing | OpenAI Agents SDK；Anthropic 多代理系统 | 最小轨迹：路由、加载、命令、测试、失败、修补；不导出隐藏推理 | 采用为必要日志 |
| ACI（工具/接口质量） | Anthropic《Building Effective Agents》附录 | 检查脚本有用法、明确错误、退出码；尽量少而清晰；不把复杂判断藏进工具 | 采用；加入脚本合同 |
| 小而与焦点清晰的模块/代理 | 12-Factor Factor 10；Agent Skills | 阶段模块/playbook 各自只做一件事；超过阈值拆 | 采用 |
| 稳定前缀利于缓存 | Manus 工程经验 | 入口 + 索引保持稳定短前缀；任务细节/大材料按需追加 | 作为优化建议，不作为硬保证 |
| Group chat / debate / magentic / 全自治 | Azure 编排指南 | 只在确有独立视角且高风险时考虑 maker-checker；不默认群聊、辩论或动态管理网络 | 部分考虑；不作为基线 |
| 多代理 handoff / 路由 | Azure；OpenAI Agents SDK | 用 playbook/模块路由；不引入固定专家代理常驻 | 用其思想，不增加架构复杂度 |
| 沙箱/最小权限与不可信脚本审计 | Agent Skills 安全建议；OpenAI sandbox | 写入边界内操作；不执行来源可疑的脚本；网络非必要不用 | 采用为安全边界 |

## 对 A/B 的具体增量

1. 在 B 的阶段模块中明确放入：**最小复杂度选择、单写者、共享 BRIEF、上下文压缩/复述、预检护栏、错误压缩、有限重试、最小轨迹**；这些不是可选装饰，而是行为和验收的一部分。
2. `checks/run_checks.py` 的 CLI 要有 `--help`、清晰失败原因与确定退出码；B 自身的检查、数据复算、代码测试继续用脚本，不由模型自证。
3. 对高风险任务可采用 **maker-checker**（生成/审查分离），但不得默认进行无界多代理辩论。
4. 若目标 Harness 支持 **Agent Skills 开放标准**，可增加一个极薄的 `SKILL.md` 适配器：只写 YAML `name`/`description` 与“先读 INDEX”的指针，不复制模块正文；它不替代 `AGENTS.md`，也不作为必需项。A 的标准文件仍以当前结构为准。
5. 不要把外部实践文档当作论文来引用；B 的 `references/paper-methods.md` 仍只覆盖 22 篇论文。外部来源仅用于本构建件的设计判断。

## 来源

- Anthropic, [Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents)；[How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)；[Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)。
- Anthropic, [Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)；[Agent Skills specification](https://agentskills.io/specification)。
- Cognition, [Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents)。
- HumanLayer, [12-Factor Agents](https://github.com/humanlayer/12-factor-agents)。
- OpenAI, [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/)。
- Microsoft Learn, [AI agent orchestration patterns](https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/ai-agent-design-patterns)。
- Manus, [Context Engineering for AI Agents: Lessons from Building Manus](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus)（仅用于稳定前缀/缓存这一条优化线索）。
