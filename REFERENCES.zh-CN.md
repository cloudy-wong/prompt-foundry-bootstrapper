# 参考文献与技术引用

[English](./REFERENCES.md) · 简体中文 · [返回 README](./README.zh-CN.md)

这份书目覆盖方法库使用的 22 篇研究论文，以及影响工作流、上下文、护栏与追踪设计的公开工程来源。它是一份来源清单，不表示某篇论文已经证明本系统有效。研究笔记把“从论文借用的机制”和“本仓库做出的设计推断”分开记录；见 [`seed/03-paper-synthesis.md`](./seed/03-paper-synthesis.md)、[`seed/sources/`](./seed/sources/)、[`seed/06-external-patterns.md`](./seed/06-external-patterns.md)、[`DESIGN.zh-CN.md`](./DESIGN.zh-CN.md) 与 B 的 [`references/paper-methods.md`](./out/prompt-foundry/references/paper-methods.md)。

书目元数据已于 2026-12-15 对照 arXiv、Crossref 与 ACL/DOI 记录核查。作者过多时用“等”缩写；部分条目是预印本，后续可能修订。

## 研究论文（22 篇）

### A. 提示编程与文本反馈（6 篇）

1. Yifan Zhang, Yang Yuan, Andrew Chi-Chih Yao. **Meta Prompting for AI Systems**（提出 Recursive Meta Prompting，RMP）。[arXiv:2311.11482](https://arxiv.org/abs/2311.11482)，2023。
2. Omar Khattab, Arnav Singhvi, Paridhi Maheshwari, 等. **DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines.** [arXiv:2310.03714](https://arxiv.org/abs/2310.03714)，2023。
3. Jingzhao Hu, Wenjing Bi, Yangtao Zhou, 等. **Plang: Efficient prompt engineering language for blending natural language and control flow in large language models.** *Expert Systems with Applications* 300 (2026) 130118。[doi:10.1016/j.eswa.2025.130118](https://doi.org/10.1016/j.eswa.2025.130118)。
4. Reid Pryzant, Dan Iter, Jerry Li, 等. **Automatic Prompt Optimization with "Gradient Descent" and Beam Search**（ProTeGi）。In *EMNLP 2023*。[arXiv:2305.03495](https://arxiv.org/abs/2305.03495)。
5. Mert Yuksekgonul, Federico Bianchi, Joseph Boen, 等. **TextGrad: Automatic "Differentiation" via Text.** [arXiv:2406.07496](https://arxiv.org/abs/2406.07496)，2024。
6. Eugenius Mario Situmorang, Adila Alfa Krisnadhi, Ari Wibisono. **TextualVerifier: Verify TextGrad Step-by-Step.** [arXiv:2511.03739](https://arxiv.org/abs/2511.03739)，2025。

### B. 进化搜索与元策略（7 篇）

7. Yongchao Zhou, Andrei Ioan Muresanu, Ziwen Han, 等. **Large Language Models Are Human-Level Prompt Engineers**（APE）。In *ICLR 2023*。[arXiv:2211.01910](https://arxiv.org/abs/2211.01910)。
8. Qingyan Guo, Rui Wang, Junliang Guo, 等. **EvoPrompt: Connecting LLMs with Evolutionary Algorithms Yields Powerful Prompt Optimizers.** In *ICLR 2024*。[arXiv:2309.08532](https://arxiv.org/abs/2309.08532)。
9. Lakshya A. Agrawal, Shangyin Tan, Dilara Soylu, 等. **GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning.** In *ICLR 2026 (Oral)*。[arXiv:2507.19457](https://arxiv.org/abs/2507.19457)。
10. Krishna Sayana, Ketan Kumar Todi, Ambarish Jash, 等. **COMPASS: Critique-guided Optimization of MetaPolicies for Agentic Systems with Reinforcement Learning.** In *Proceedings of the Second Workshop for REsearch on Agent Language Models (REALM 2026)*，pp. 1118–1143。[doi:10.18653/2026.realm-1.77](https://doi.org/10.18653/2026.realm-1.77)。
11. Jinzhou Tang, Jusheng Zhang, Qinhan Lv, 等. **HiVA: Self-organized Hierarchical Variable Agent via Goal-driven Semantic-Topological Evolution.** [arXiv:2509.00189](https://arxiv.org/abs/2509.00189)，2025。
12. Noah Ziems, Dilara Soylu, Lakshya A. Agrawal, 等. **Composing Policy Gradients and Prompt Optimization for Language Model Programs**（multi-module GRPO / mmGRPO）。In *ACM CAIS 2026*。[arXiv:2508.04660](https://arxiv.org/abs/2508.04660)。
13. Zae Myung Kim, Chanwoo Park, Vipul Raheja, 等. **Toward Evaluative Thinking: Meta Policy Optimization with Evolving Reward Models**（MPO）。[arXiv:2504.20157](https://arxiv.org/abs/2504.20157)，2025。

### C. 组合、探索与记忆（5 篇）

14. Zhaoxin Yu, Qi Shen, Hengli Li, 等. **GradCuit: Credit-Assigned Gradient Flow Enables Robust and Interpretable Test-Time Latent Reasoning.** [arXiv:2608.02585](https://arxiv.org/abs/2608.02585)，2026。
15. Yuyan Zhou, Jiarui Yu, Hande Dong, 等. **LEPO: Latent Reasoning Policy Optimization for Large Language Models.** [arXiv:2604.17892](https://arxiv.org/abs/2604.17892)，2026。
16. Peihao Wang, Ruisi Cai, Zhen Wang, 等. **∇-Reasoner: LLM Reasoning via Test-Time Gradient Descent in Latent Space.** In *ICLR 2026*。[arXiv:2603.04948](https://arxiv.org/abs/2603.04948)。
17. Rujiao Long, Yang Li, Xingyao Zhang, 等. **Reasoning Palette: Modulating Reasoning via Latent Contextualization for Controllable Exploration for (V)LMs.** [arXiv:2512.17206](https://arxiv.org/abs/2512.17206)，2025。
18. Guanbao Liang, Yuanchen Bei, Sheng Zhou, 等. **Generalizable Self-Evolving Memory for Automatic Prompt Optimization**（MemAPO）。[arXiv:2603.21520](https://arxiv.org/abs/2603.21520)，2026。

### D. 过程、隐空间几何与迭代（4 篇）

19. Haotian Xia, Zilin Xiao, Junbo Zou, 等. **Perception Before Reasoning: Dynamic Latent Reasoning for Video Understanding and Question Answering**（DyLaR）。[arXiv:2608.04124](https://arxiv.org/abs/2608.04124)，2026。
20. Shengmin Piao, Sanghyun Park. **SpiralThinker: Latent Reasoning through an Iterative Process with Text–Latent Interleaving.** In *Findings of ACL 2026*。[arXiv:2511.08983](https://arxiv.org/abs/2511.08983)。
21. Samuel Lippl, Thomas McGee, Kimberly Lopez, 等. **AlgoTrace: Algorithmic Primitives and Compositional Geometry of Reasoning in Language Models.** In *ICML 2026*（PMLR 306）。[arXiv:2510.15987](https://arxiv.org/abs/2510.15987)。
22. Runze Mao, Zhengyuan Zhang, Mengyao Yang, 等. **RiemannInfer: improving transformer inference through Riemannian geometry.** *Scientific Reports* 16, 6636 (2026)。[doi:10.1038/s41598-026-37328-x](https://doi.org/10.1038/s41598-026-37328-x)。

## 工程与技术参考

这些是公开的工程文章与规范，不属于 22 篇论文的集合。它们用于设计判断，不作为论文证据。

- Anthropic. **Building Effective Agents.** https://www.anthropic.com/engineering/building-effective-agents
- Anthropic. **How we built our multi-agent research system.** https://www.anthropic.com/engineering/multi-agent-research-system
- Anthropic. **Effective context engineering for AI agents.** https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- Anthropic. **Equipping agents for the real world with Agent Skills.** https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills
- Agent Skills. **Agent Skills Specification.** https://agentskills.io/specification
- Cognition. **Don't Build Multi-Agents.** https://cognition.com/blog/dont-build-multi-agents
- HumanLayer. **12-Factor Agents.** https://github.com/humanlayer/12-factor-agents
- OpenAI. **OpenAI Agents SDK.** https://openai.github.io/openai-agents-python/
- Microsoft Learn. **AI agent orchestration patterns.** https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/ai-agent-design-patterns
- Manus. **Context Engineering for AI Agents: Lessons from Building Manus.** https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus

## 这些来源怎样被使用

- **借用的机制**记录在 [`seed/03-paper-synthesis.md`](./seed/03-paper-synthesis.md)，逐篇证据在 [`seed/sources/`](./seed/sources/)。每条都区分可迁移机制与该论文的局限，并把设计推断标为推断。
- **工程模式**记录在 [`seed/06-external-patterns.md`](./seed/06-external-patterns.md)，包括采纳了哪些模式、哪些刻意没有作为默认基线。
- **B 的运行时方法卡**在 [`out/prompt-foundry/references/paper-methods.md`](./out/prompt-foundry/references/paper-methods.md)。它们说明机制如何被使用，以及哪里不能照搬。
- **设计理由**仍在 [`DESIGN.zh-CN.md`](./DESIGN.zh-CN.md)。A 与 B 能保证的下限与上限见 [`LIMITS.zh-CN.md`](./LIMITS.zh-CN.md)。
