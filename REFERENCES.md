# References

English · [简体中文](./REFERENCES.zh-CN.md) · [Back to README](./README.md)

This bibliography covers the 22 research papers used by the method library and the public engineering sources that informed the workflow, context, guardrail and tracing design. It is a source list, not a claim that any paper validates this system. The research notes distinguish mechanisms borrowed from papers from design choices made in this repository; see [`seed/03-paper-synthesis.md`](./seed/03-paper-synthesis.md), [`seed/sources/`](./seed/sources/), [`seed/06-external-patterns.md`](./seed/06-external-patterns.md), [`DESIGN.md`](./DESIGN.md) and B's [`references/paper-methods.md`](./out/prompt-foundry/references/paper-methods.md).

Bibliographic metadata was checked against arXiv, Crossref and ACL/DOI records on 2026-12-15. Author lists are shortened with "et al." where they are long. Some entries are preprints and may be revised.

## Research papers (22)

### A. Prompt programming and textual feedback (6)

1. Yifan Zhang, Yang Yuan, Andrew Chi-Chih Yao. **Meta Prompting for AI Systems** (introduces Recursive Meta Prompting, RMP). [arXiv:2311.11482](https://arxiv.org/abs/2311.11482), 2023.
2. Omar Khattab, Arnav Singhvi, Paridhi Maheshwari, et al. **DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines.** [arXiv:2310.03714](https://arxiv.org/abs/2310.03714), 2023.
3. Jingzhao Hu, Wenjing Bi, Yangtao Zhou, et al. **Plang: Efficient prompt engineering language for blending natural language and control flow in large language models.** *Expert Systems with Applications* 300 (2026) 130118. [doi:10.1016/j.eswa.2025.130118](https://doi.org/10.1016/j.eswa.2025.130118).
4. Reid Pryzant, Dan Iter, Jerry Li, et al. **Automatic Prompt Optimization with "Gradient Descent" and Beam Search** (ProTeGi). In *EMNLP 2023*. [arXiv:2305.03495](https://arxiv.org/abs/2305.03495).
5. Mert Yuksekgonul, Federico Bianchi, Joseph Boen, et al. **TextGrad: Automatic "Differentiation" via Text.** [arXiv:2406.07496](https://arxiv.org/abs/2406.07496), 2024.
6. Eugenius Mario Situmorang, Adila Alfa Krisnadhi, Ari Wibisono. **TextualVerifier: Verify TextGrad Step-by-Step.** [arXiv:2511.03739](https://arxiv.org/abs/2511.03739), 2025.

### B. Evolutionary search and meta-policy (7)

7. Yongchao Zhou, Andrei Ioan Muresanu, Ziwen Han, et al. **Large Language Models Are Human-Level Prompt Engineers** (APE). In *ICLR 2023*. [arXiv:2211.01910](https://arxiv.org/abs/2211.01910).
8. Qingyan Guo, Rui Wang, Junliang Guo, et al. **EvoPrompt: Connecting LLMs with Evolutionary Algorithms Yields Powerful Prompt Optimizers.** In *ICLR 2024*. [arXiv:2309.08532](https://arxiv.org/abs/2309.08532).
9. Lakshya A. Agrawal, Shangyin Tan, Dilara Soylu, et al. **GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning.** In *ICLR 2026 (Oral)*. [arXiv:2507.19457](https://arxiv.org/abs/2507.19457).
10. Krishna Sayana, Ketan Kumar Todi, Ambarish Jash, et al. **COMPASS: Critique-guided Optimization of MetaPolicies for Agentic Systems with Reinforcement Learning.** In *Proceedings of the Second Workshop for REsearch on Agent Language Models (REALM 2026)*, pp. 1118–1143. [doi:10.18653/2026.realm-1.77](https://doi.org/10.18653/2026.realm-1.77).
11. Jinzhou Tang, Jusheng Zhang, Qinhan Lv, et al. **HiVA: Self-organized Hierarchical Variable Agent via Goal-driven Semantic-Topological Evolution.** [arXiv:2509.00189](https://arxiv.org/abs/2509.00189), 2025.
12. Noah Ziems, Dilara Soylu, Lakshya A. Agrawal, et al. **Composing Policy Gradients and Prompt Optimization for Language Model Programs** (multi-module GRPO / mmGRPO). In *ACM CAIS 2026*. [arXiv:2508.04660](https://arxiv.org/abs/2508.04660).
13. Zae Myung Kim, Chanwoo Park, Vipul Raheja, et al. **Toward Evaluative Thinking: Meta Policy Optimization with Evolving Reward Models** (MPO). [arXiv:2504.20157](https://arxiv.org/abs/2504.20157), 2025.

### C. Composition, exploration and memory (5)

14. Zhaoxin Yu, Qi Shen, Hengli Li, et al. **GradCuit: Credit-Assigned Gradient Flow Enables Robust and Interpretable Test-Time Latent Reasoning.** [arXiv:2608.02585](https://arxiv.org/abs/2608.02585), 2026.
15. Yuyan Zhou, Jiarui Yu, Hande Dong, et al. **LEPO: Latent Reasoning Policy Optimization for Large Language Models.** [arXiv:2604.17892](https://arxiv.org/abs/2604.17892), 2026.
16. Peihao Wang, Ruisi Cai, Zhen Wang, et al. **∇-Reasoner: LLM Reasoning via Test-Time Gradient Descent in Latent Space.** In *ICLR 2026*. [arXiv:2603.04948](https://arxiv.org/abs/2603.04948).
17. Rujiao Long, Yang Li, Xingyao Zhang, et al. **Reasoning Palette: Modulating Reasoning via Latent Contextualization for Controllable Exploration for (V)LMs.** [arXiv:2512.17206](https://arxiv.org/abs/2512.17206), 2025.
18. Guanbao Liang, Yuanchen Bei, Sheng Zhou, et al. **Generalizable Self-Evolving Memory for Automatic Prompt Optimization** (MemAPO). [arXiv:2603.21520](https://arxiv.org/abs/2603.21520), 2026.

### D. Process, latent geometry and iteration (4)

19. Haotian Xia, Zilin Xiao, Junbo Zou, et al. **Perception Before Reasoning: Dynamic Latent Reasoning for Video Understanding and Question Answering** (DyLaR). [arXiv:2608.04124](https://arxiv.org/abs/2608.04124), 2026.
20. Shengmin Piao, Sanghyun Park. **SpiralThinker: Latent Reasoning through an Iterative Process with Text–Latent Interleaving.** In *Findings of ACL 2026*. [arXiv:2511.08983](https://arxiv.org/abs/2511.08983).
21. Samuel Lippl, Thomas McGee, Kimberly Lopez, et al. **AlgoTrace: Algorithmic Primitives and Compositional Geometry of Reasoning in Language Models.** In *ICML 2026* (PMLR 306). [arXiv:2510.15987](https://arxiv.org/abs/2510.15987).
22. Runze Mao, Zhengyuan Zhang, Mengyao Yang, et al. **RiemannInfer: improving transformer inference through Riemannian geometry.** *Scientific Reports* 16, 6636 (2026). [doi:10.1038/s41598-026-37328-x](https://doi.org/10.1038/s41598-026-37328-x).

## Engineering and technical references

These are public engineering articles and specifications, not part of the 22-paper corpus. They informed design choices; they are not used as paper evidence.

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

## How these sources are used

- **Borrowed mechanisms** are recorded in [`seed/03-paper-synthesis.md`](./seed/03-paper-synthesis.md), with per-paper evidence in [`seed/sources/`](./seed/sources/). Each entry separates a transferable mechanism from the limits of that paper, and marks design inferences as inferences.
- **Engineering patterns** are recorded in [`seed/06-external-patterns.md`](./seed/06-external-patterns.md), including which patterns were adopted and which were deliberately not adopted as defaults.
- **B's runtime method cards** are in [`out/prompt-foundry/references/paper-methods.md`](./out/prompt-foundry/references/paper-methods.md). They describe how a mechanism is used and where not to copy it.
- **Design rationale** stays in [`DESIGN.md`](./DESIGN.md). The ceiling and floor of what A and B can guarantee are in [`LIMITS.md`](./LIMITS.md).
