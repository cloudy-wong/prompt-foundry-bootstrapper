# Design Notes

**English** · [简体中文](./DESIGN.zh-CN.md)

This document explains "why these files, and why not one giant prompt". You do not need to read it before running A; read it on demand when designing B, verifying, or evolving the kit. Line-by-line checks of external sources are in `seed/06-external-patterns.md`.

## 1. The nature of the problem

Packing a system into one prompt runs into four problems at once:

1. **Context is a finite resource.** As context grows, attention and the use of mid-context information degrade ("context rot"). Stuffing every procedure, template, reference and check into the entry lowers the signal-to-noise ratio.
2. **Poor maintainability.** Any small change requires rewriting the whole thing, easily introducing regressions, with no locally verifiable units.
3. **Mechanical checks get delegated to the model.** Structure, paths, numbers, placeholders and links that could be decided deterministically are handed to a model to "take a look", producing non-repeatable results.
4. **Hard to evolve.** Without module boundaries you cannot change just one stage, or write success and failure lessons back to a specific place.

So A's baseline is a "**progressive agent workspace**": a thin entry, a router, on-demand modules, delivery playbooks, deterministic scripts and file-based state. B is not a copy of A's content; it is a new workspace that **inherits these design properties**.

## 2. Nine design decisions

### 2.1 Workflow first: start from the least complexity

Not every request needs multiple agents or a long loop. B routes tasks into LITE / BUILD / FOUNDRY / META: simple tasks take the direct path; only clear-but-complex, ambiguous high-value, or system-building tasks add candidates, independent verification or a playbook. This matches Anthropic's workflow-first advice and Azure's "start from the lowest complexity".

### 2.2 Explicit control flow + file state

The entry is not responsible for remembering every decision; `INDEX.md` (in A, `ROUTER.md`) describes "what to load now", and the state file describes "what has been done". Control flow is explicit, state can be rebuilt, and checkpoints can be resumed, matching the 12-Factor Agents idea of owning control flow and stateless reducers.

This also mitigates a common misreading: a progressive workspace can look like a reference for how to organize documents rather than a runtime mechanism to execute. The entry therefore states an executable protocol first (route → write state → load → produce → check → hand off) and explicitly forbids imitating its directory layout. When the deliverable is itself a prompt system, the contract requires a runnable mechanism and real run evidence, and B's checker enforces `STATE.md` and a runnable META `task_checks` script. Directory structure is the carrier, not the deliverable.

Executable control goes further: non-LITE runs carry a stage machine in `checks/foundry_run.py`, gates actually execute declared task checks, and a non-mutating `verify` re-runs final checks (including declared task checks) for an external orchestrator or CI. `ORCH` is a separate execution mode implemented by `checks/orchestrate.py`: it records plans, self-contained session briefs and results, supports serial/parallel/hybrid execution in new top-level sessions and requires an independent verify session. This raises the cost of false completion; it does not remove the need for semantic and independent acceptance.

### 2.3 Progressive disclosure

Resident information is only the entry and index; module bodies, references, templates and scripts are loaded when triggered. Agent Skills' three-level disclosure (metadata → SKILL.md body → references/scripts) is the standardized form of this pattern; A/B's module headers and INDEX are a harness-neutral implementation. The optional thin `SKILL.md` is only an adapter and does not copy the body.

### 2.4 Determinism to scripts, semantics to the model

File existence, manifests, placeholders, links, T-id coverage, data recomputation and code tests are decided by scripts; the model handles requirement interpretation, writing, candidate comparison and risk judgement. A script's exit code is thus a hard boundary that the model cannot cross with "I think it's fine". B's `checks/run_checks.py` is the runtime carrier of this principle; `verify_b.py` exercises it with valid/invalid fixtures and route/STATE/META-runtime cases.

### 2.5 Contract before generation, independent verification before delivery

Use `BRIEF.md` to fix functional requirements, non-goals, assumptions and acceptance tests (T1…); separate maker from checker, and make verification failures land on specific acceptance items. For high-value tasks use 2–3 genuinely different routes and handle multiple objectives with Pareto selection rather than one vague score.

### 2.6 Local repair and maker–checker

Turn a failure into short feedback, change only the smallest location the failure points to, and rerun the affected checks; set stop conditions such as 2 rounds with no improvement / 3 repair rounds / budget. This matches Anthropic's evaluator–optimizer, Azure's maker–checker, and ProTeGi/GEPA's local feedback. By default there is no unbounded multi-agent debate: it is costly, hard to converge, and lacks clear acceptance.

### 2.7 Single writer + limited subagents

Anthropic's multi-agent research system is effective for "breadth-first, parallelizable retrieval/investigation", but Cognition warns that if multiple subagents make implicit decisions, their final merged products can contradict each other. B therefore gives one main thread final writes and synthesis by default; subagents only do independent research, read-only review, independent verification or independent sub-artifacts, returning results as compressed summaries or files. Parallel writes are used only when the main thread merges and re-verifies.

ORCH is not in-session subagent fan-out. It is an execution mode with new top-level sessions, explicit budgets, non-overlapping write scopes, per-session briefs/results and a separate verify session. Workers must not recursively orchestrate. The main thread remains the integrator and final writer; the verification session is deliberately independent.

### 2.8 Context compaction, structured notes and restatement

Anthropic's context engineering recommends compaction, structured note-taking and subagent isolation for long-horizon context; Agent Skills also emphasizes loading on demand. B re-reads "goal / current stage / next step" at the start of a stage and updates state at the end; old tool output is compressed into conclusions or paths, while **decisions, constraints, open questions and failure reasons must be kept**. This lets long tasks resume while reducing drift and context contamination.

### 2.9 Guardrails, HITL, observability and tool interfaces

Start with a lightweight preflight (feasibility, permissions, obvious safety risks); publishing, overwriting important files, spending, credentials and core-rule changes go through confirmation gates. State and records keep at minimum the routing, loading, commands, acceptance, failure and repair trace. Scripts have `--help`, deterministic exit codes and short errors; avoid many vague, overlapping tools. These come from OpenAI Agents SDK's guardrails/HITL/tracing and Anthropic's ACI (agent-computer interface) advice.

## 3. Patterns not used as baselines

- **Always-on group chat / multi-agent debate.** Expensive, hard to share context, prone to unbounded conversation; only use maker–checker or independent review for high-risk work that needs independent perspectives.
- **Default magentic / dynamic manager network.** Too heavy for most one-sentence requests; B's dynamic planning is handled by stage modules.
- **Hidden states, weight training and geometric computation as the core.** The papers offer inspiration, but a text-only, black-box Harness cannot access those internal quantities. B borrows only observable processes: evidence anchoring, bounded iteration, candidate comparison and path cost.
- **Automatically writing every conversation into long-term memory.** Easily pollutes; B writes only verified pattern cards with source, date, boundaries, capacity and rollback, and core-rule changes require confirmation.
- **Packaging B as one complete prompt.** Conflicts with progressive disclosure, local repair and scripted checks; even when the deliverable is a prompt system, it must generate a modular workspace.
- **Treating A/B as a documentation-organizing template.** Imitating directory layout or a module list is not a delivery and has no run evidence; the runtime mechanism, runnable checks and real results are.

## 4. Mapping between A and B

| Asset in A | Purpose | How B inherits it |
|---|---|---|
| `AGENTS.md` + `ROUTER.md` | Thin entry + stage routing | `AGENTS.md` + `INDEX.md`; only these two stay resident |
| `modules/` | Builder stage instructions | B's stage modules (intent, contract, plan, produce, verify, repair, package, memory) |
| `seed/` | Target contract, paper synthesis, external patterns, acceptance and cases | B's contract, reference library, acceptance, CASES |
| `templates/B_RUN_CHECKS.py` | Deterministic checks for delivery packages | B's `checks/run_checks.py` + task-specific scripts |
| `seed/06-external-patterns.md` | External-pattern verification and trade-offs | Lands in B as its single-writer, compaction, guardrail, retry, trace and behavior constraints |
| `DESIGN.md` (this file) | Human-readable design rationale | May be written into B's README or design notes on demand, but not copied into the entry |

A also carries a `manifest.json` as a machine-readable companion manifest (entry, router, modules, seeds, templates, checks, default target directory, inherited properties). It does not replace `AGENTS.md` and does not contain a complete prompt; it gives Harness adapters, validators and installers stable fields to read. A and B resolve relative paths against the directory of their own entry file; B's documentation must not reference A's build path, builder or build-acceptance process, so B can be moved as a whole.

## 5. External sources

- Anthropic: [Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents), [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), [Equipping agents with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills), [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system).
- Agent Skills open standard: [Specification](https://agentskills.io/specification).
- Cognition: [Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents).
- HumanLayer: [12-Factor Agents](https://github.com/humanlayer/12-factor-agents).
- OpenAI: [Agents SDK](https://openai.github.io/openai-agents-python/).
- Microsoft Learn: [AI agent orchestration patterns](https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/ai-agent-design-patterns).
- Manus: [Context Engineering for AI Agents](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus) (used only for stable-prefix/cache clues).

These are engineering practice and design sources, not the 22 papers; B's paper reference library is responsible only for the paper collection, and the two are not mixed.

The full bibliography, links and verification dates for the 22 papers and engineering sources are in [`REFERENCES.md`](REFERENCES.md) (Chinese: [`REFERENCES.zh-CN.md`](REFERENCES.zh-CN.md)).
