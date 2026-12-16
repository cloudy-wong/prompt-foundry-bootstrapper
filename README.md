<a name="readme-top"></a>

<div align="center">
  <h1>Prompt Foundry Bootstrapper</h1>
  <p><strong>A bootstrapper that turns a progressive workspace into a verified prompt-production system.</strong></p>
  <p>用一个渐进式工作区，造出可验证的提示词生产系统。</p>
  <p>
    <a href="./README.zh-CN.md">简体中文</a> · <strong>English</strong>
  </p>
  <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.9+">
  <a href="./DESIGN.md"><img src="https://img.shields.io/badge/Architecture-progressive%20disclosure-6f42c1?style=for-the-badge" alt="Progressive disclosure"></a>
  <a href="./checks/verify_b.py"><img src="https://img.shields.io/badge/Checks-deterministic-brightgreen?style=for-the-badge" alt="Deterministic checks"></a>
  <a href="./out/prompt-foundry/"><img src="https://img.shields.io/badge/Output-verified%20deliverables-blue?style=for-the-badge" alt="Verified deliverables"></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge" alt="MIT License"></a>
  <a href="https://github.com/cloudy-wong/prompt-foundry-bootstrapper/releases"><img src="https://img.shields.io/badge/Release-v1.1.1-blue?style=for-the-badge" alt="Release v1.1.1"></a>
  <a href="https://github.com/cloudy-wong/prompt-foundry-bootstrapper/actions/workflows/ci.yml"><img src="https://github.com/cloudy-wong/prompt-foundry-bootstrapper/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <hr>
</div>

Prompt Foundry Bootstrapper (**A**) is a self-contained, progressively loaded workspace for an AI Harness. Run it once and it builds **Prompt Foundry (B)** in [`out/prompt-foundry/`](./out/prompt-foundry/). B is a reusable prompt-production system: give it a sentence, a clear request, or a complex brief, and it routes the work, loads only the modules it needs, produces a real deliverable, and verifies it with deterministic checks.

```text
You brief the Harness
        │   A: route → build → verify → hand off
        ▼
B: Prompt Foundry  (out/prompt-foundry/)
        │   one sentence, a clear request, or a complex brief
        ▼
C: report / code / analysis / plan / prompt system / …
```

A does not solve your one-off task itself, and it is not a single prompt. Its success criterion is concrete: **after one run, `out/prompt-foundry/` contains a B that the next Harness session can use directly.**

What A and B guarantee at minimum and can achieve at best is documented in [`LIMITS.md`](./LIMITS.md).

Definitions for terms used here and in the included example — progressive disclosure, T-ids, stage gates, cost guard and more — are in [`GLOSSARY.md`](./GLOSSARY.md).

> [!IMPORTANT]
> A is deliberately thin. `AGENTS.md` is the entry point, `ROUTER.md` is the loading map, and everything else is loaded only when the current stage needs it. During execution, A writes only to `out/` and `work/`; the builder kit (`AGENTS.md`, `ROUTER.md`, `modules/`, `seed/`, `templates/`, `checks/`, `DESIGN.md`, `DESIGN.zh-CN.md`) is read-only.

> [!WARNING]
> A and B are **runtime protocols, not documentation templates**. Their files say what the Harness must execute now (route, write state, produce, check, hand off); they are not a layout to copy into other deliverables. Reorganizing these files into a similar directory structure is not a run. B's checker rejects deliveries without a declared route, non-LITE deliveries without `STATE.md`, and META deliveries without a runnable code `task_checks` script.

## ⚡ Quick Start

### Get the code

```bash
git clone https://github.com/cloudy-wong/prompt-foundry-bootstrapper.git
cd prompt-foundry-bootstrapper
```

### Use the generated B

1. Open [`out/prompt-foundry/`](./out/prompt-foundry/) as the working directory of a Harness session.
2. Send:

   ```text
   Execute per AGENTS.md: <your one-sentence request>
   ```

   Replace `<your one-sentence request>` with your request. Requests can be written in any language.
3. B starts a run: it reads `AGENTS.md` and `INDEX.md`, chooses a route and execution mode, and for `BUILD/FOUNDRY/META` runs `python checks/foundry_run.py init ...` to create `foundry-run/<slug>/STATE.json` and `STATE.md`. It advances stages only through `gate` and then loads and executes only the modules, playbook, templates, and checks needed for your request.

No manual file picking is required, and you do not have to pre-load the modules.

For a full walkthrough using the included example deliverable, see [`USAGE.md`](./USAGE.md).

### Rebuild B from A

1. Open the repository root as the working directory of a Harness session.
2. Send:

   ```text
   Execute per AGENTS.md: build Prompt Foundry.
   ```

3. A reads `ROUTER.md` and works through its stages. It writes B to `out/prompt-foundry/` and records state and verification evidence under `work/`.
4. Verify the result:

   ```bash
   python3 checks/verify_a.py
   python3 checks/verify_b.py out/prompt-foundry
   ```

   Both checks exit `0` when they pass. Do not treat B as handed off until the checks triggered by the current stage actually pass.

### Requirements

| Requirement | Details |
|---|---|
| Harness | File read/write and command execution. The current implementation uses DSH. |
| Python | 3.9+ for the deterministic checks; standard library only, no `pip install` needed. |
| Network | Not required for the checks. |

### Inputs

| Input | Default | Purpose |
|---|---|---|
| `{target_path}` | `out/prompt-foundry/` | Where B is generated. |
| `{extra_brief}` | Seed contract | Optional owner requirements. It can tune B, but must not weaken the B contract. |

## 🧭 How A Works

A runs as an explicit stage pipeline. The router decides what to load from the current stage; the state file records what has already happened.

| Stage | Trigger | Loads | Produces |
|---|---|---|---|
| Bootstrap | Start of a run | `modules/00-builder-contract.md`, `seed/00-nested-goal.md` | `work/STATE.md`, confirmed boundaries |
| Design B | Ready to generate the workspace | `modules/10-build-b.md`, `seed/01-b-contract.md`, `seed/02-architecture.md` | Blueprint and a B skeleton |
| Build | Writing modules, playbooks, references, checks | The triggered modules, seeds and `templates/` | `out/prompt-foundry/` |
| Verify & repair | B files are in place | `modules/20-verify-repair.md`, `checks/verify_b.py` | `work/verify.json`, `work/SMOKE.md`; minimal fixes when needed |
| Hand off | Checks pass or a stop condition is reached | `modules/30-handoff.md` | File tree, check results, one-line start command, remaining risks |

If a run is interrupted, the next session resumes from `work/STATE.md` instead of starting over. The full routing table is in [`ROUTER.md`](./ROUTER.md).

## 🧱 What B Inherits

B is not a bundled copy of A's prose. It is a new, portable workspace that inherits the same operating principles:

- **Thin entry + explicit routing.** `AGENTS.md` holds identity, boundaries and completion criteria; `INDEX.md` maps triggers to modules.
- **Runtime protocol before directory shape.** The entry first drives routing and state capture, then execution, checks and hand-off. It explicitly forbids imitating its file layout; when the deliverable is a prompt system, a runnable mechanism and real run evidence are required.
- **Programmatic runtime and external verification.** Non-LITE runs carry a stage machine in `checks/foundry_run.py`; `verify`/`package` gates actually execute `run_checks.py --run-task-checks` and the declared task checks. A non-mutating `verify` command (it does not write STATE, but it does execute declared task checks) gives an external orchestrator or CI a final re-check. Heavy or parallelizable work can use the `ORCH` execution mode, where `checks/orchestrate.py` manages new top-level sessions, explicit plans, session briefs/results and an independent verify session.
- **Progressive disclosure.** Only the current route, playbook and references are loaded. The 22-paper library is read on demand.
- **Contract before generation.** File-producing tasks start with `BRIEF.md` and acceptance tests (`T1…`). Complex tasks keep genuinely different candidates and select against acceptance items.
- **Deterministic checks.** `checks/run_checks.py` validates package structure, manifest entries, T-id coverage and placeholders. Task-specific calculations and tests are declared and recorded, not left to the model's opinion.
- **Independent verification and bounded repair.** A verifier that is not the author looks for counter-evidence. Failures produce small feedback, one local fix at a time, with a stop rule after a limited number of rounds.
- **Single writer, limited subagents.** The main thread owns final writes and synthesis; subagents are used for independent research, read-only review or verification.
- **File-based state.** Progress, decisions, failures and next steps live in `foundry-run/<slug>/STATE.md`, so runs can resume.
- **Guardrails and human checkpoints.** Destructive actions, overwriting important files, spending, credentials and core-rule changes require explicit confirmation.

B's own documentation is self-contained: it uses only paths under B's directory and can be moved without editing.

## 📦 Working with B

B does not force every request through the same heavy process. It routes work by clarity, risk and value:

| Route | When it fits | Typical output |
|---|---|---|
| **LITE** | Clear, low-risk, single-step | Direct answer, rewrite, small edit |
| **BUILD** | Clear request with a structured deliverable | Report, code change, analysis, plan |
| **FOUNDRY** | Ambiguous, high-value, multi-constraint | Strategy, research-backed decision, complex artifact with candidates and verification |
| **META** | Building or improving a prompt system | A modular workspace, not one giant prompt |

The delivery playbooks cover `document`, `code`, `analysis` and `prompt-system`. Tasks that produce files get a run directory with `BRIEF.md`, deliverables, `manifest.json`, `EVAL.md` and `STATE.md`.

Worked requests for all four routes are in the [usage guide](./USAGE.md).

If the target Harness supports the Agent Skills open standard, B can be wrapped with an extremely thin `SKILL.md` that points to `INDEX.md`. It is an optional adaptor, not a replacement for `AGENTS.md`.

## 🚀 Usage Example

A complete walkthrough — including worked requests for all four routes and the example's manual and automatic paths — is in [`USAGE.md`](./USAGE.md). It uses the deliverable included at [`out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/) as the reference output.

The short path:

1. Open [`out/prompt-foundry/`](./out/prompt-foundry/) in a Harness session and send a one-sentence request. B writes the result to `foundry-run/<slug>/` with `BRIEF.md`, `EVAL.md`, `manifest.json` and `STATE.md`.
2. Inspect the included result. It is a DSH orchestration kit for a 12-stage game-production pipeline, not the finished game.
3. Try its safe commands and prepare a run without calling a model:

   ```bash
   cd out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator
   node orchestrator.mjs --help
   node orchestrator.mjs doctor
   node orchestrator.mjs init --run runs/shenzhen-ai-capital
   node orchestrator.mjs next --run runs/shenzhen-ai-capital
   ```

`next` prints the task prompt and a startup line for a new top-level DSH session. `run` executes those sessions automatically but spends real model usage; without headless credentials, stay in manual mode (`next` → new session → `gate`). A and B are harness-neutral; the included example is DSH-specific. `doctor` may exit non-zero when automatic mode is unavailable; that is information, not a failed installation.

## 🗂 Repository Layout

```text
.
├── AGENTS.md                  Thin entry: role, inputs, procedure, checks
├── ROUTER.md                  Stage → files to load; no eager loading
├── README.md                  English README (this file)
├── README.zh-CN.md            简体中文 README
├── USAGE.md                   Step-by-step usage with the included example
├── USAGE.zh-CN.md             使用说明（中文）
├── REFERENCES.md              Academic bibliography and engineering sources
├── REFERENCES.zh-CN.md        参考文献与技术引用（中文）
├── LICENSE                    MIT License
├── .gitignore                 Ignores local runtime state, Python caches and secrets
├── CONTRIBUTING.md            Contribution workflow and local checks
├── CONTRIBUTING.zh-CN.md      参与维护说明（中文）
├── SECURITY.md                Vulnerability reporting and security scope
├── SECURITY.zh-CN.md          安全策略（中文）
├── .github/                   CI workflow, issue templates and PR template
├── DESIGN.md                  Design rationale, trade-offs and sources
├── DESIGN.zh-CN.md            设计说明（中文）
├── manifest.json              Machine-readable companion manifest for A
├── modules/                   Builder stages (contract, build, verify, handoff, recovery)
├── seed/                      B contract, architecture, acceptance, tests, paper synthesis
│   └── sources/               Detailed notes for four groups of papers
├── templates/                 B skeletons and the reference deterministic checker
├── checks/
│   ├── papers.json            22-paper coverage list
│   ├── verify_a.py            Validates A's own structure and budgets
│   └── verify_b.py            Validates B's structure and inherited behavior
├── out/prompt-foundry/        Generated B (shipped snapshot) and one example run
└── work/                      Local runtime state (gitignored, not shipped)
```

`out/` holds the generated B and the included example run; `work/` is local runtime state produced by A and excluded from version control. The kit does not depend on them being present beforehand.

## ✅ Verification

Run the checks from the repository root:

```bash
python3 checks/verify_a.py
python3 checks/verify_b.py out/prompt-foundry
```

- [`checks/verify_a.py`](./checks/verify_a.py) checks A's required files, entry budgets, module headers, seed routing, paper count, placeholder residue, manifest and fixture behavior.
- [`checks/verify_b.py`](./checks/verify_b.py) checks B's structure, progressive-disclosure constraints, required behaviors, paper coverage, self-containment and its own checker on valid/invalid fixtures.

Both scripts also accept `--json` for machine-readable output.

GitHub Actions runs these checks, the example's Node test suite and `checks/check-kit.mjs` on pushes to `main` and on pull requests; see [`.github/workflows/ci.yml`](./.github/workflows/ci.yml). They cover structure and fixtures, not end-to-end model behavior for B's four routes.

B ships its own checker:

```bash
cd out/prompt-foundry
python3 checks/run_checks.py --help
python3 checks/run_checks.py foundry-run/<slug>
```

The checker requires a declared `route` and verifies the package's files, T-id coverage, placeholders and task-check declarations. Non-LITE routes also require `STATE.md` with `目标 / 当前阶段 / 下一步` (or English equivalents); META requires at least one `task_checks` entry whose `script` exists, is non-empty and is runnable code (for example `.py`/`.sh`/`.mjs`, not `.md`/`.txt`). It does **not** prove that the content is correct; semantic quality still depends on the run's independent verification, actual tool evidence and your acceptance. `EVAL.md` records the real commands and exit codes for task-specific checks.

B also ships its run controllers:

```bash
cd out/prompt-foundry
python3 checks/foundry_run.py --help
python3 checks/foundry_run.py selftest
python3 checks/orchestrate.py --help
python3 checks/orchestrate.py selftest
```

`foundry_run.py` manages state and stage gates and runs negative/mutation self-tests; `orchestrate.py` validates ORCH plans and session results. An external orchestrator or CI can require `python3 checks/foundry_run.py verify --slug <slug>` to exit `0`; this re-runs final checks instead of trusting `EVAL.md`.

## 📖 Documentation

| Read | Why |
|---|---|
| [`AGENTS.md`](./AGENTS.md) | The entry point and hard boundaries for running A |
| [`ROUTER.md`](./ROUTER.md) | Which files to load at each stage |
| [`DESIGN.md`](./DESIGN.md) | Why the kit is structured this way, and which engineering patterns it accepts or rejects |
| [`LIMITS.md`](./LIMITS.md) | What A and B guarantee at minimum, what they can achieve at best, and what no configuration removes |
| [`seed/INDEX.md`](./seed/INDEX.md) | The seed loading map and the 22-paper corpus layout |
| [`out/prompt-foundry/README.md`](./out/prompt-foundry/README.md) | How to start B from a user's perspective |
| [`USAGE.md`](./USAGE.md) | A full walkthrough using the included example deliverable |
| [`REFERENCES.md`](./REFERENCES.md) | Full bibliography: the 22 papers and the engineering sources |
| [`GLOSSARY.md`](./GLOSSARY.md) | Definitions of the terms used across A, B and the included example |
| [`CONTRIBUTING.md`](./CONTRIBUTING.md) | How to contribute, run checks and open a pull request |
| [`SECURITY.md`](./SECURITY.md) | Supported versions, security scope and private vulnerability reporting |
| [`out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/README.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/README.md) | A complete FOUNDRY-route example produced by B |
| [`LICENSE`](./LICENSE) | MIT license terms |
| [`manifest.json`](./manifest.json) | The machine-readable companion manifest for A |

## 🧠 Design Notes

The detailed reasoning is in [`DESIGN.md`](./DESIGN.md). The short version:

1. **Workflow first.** Start from the lowest complexity that can satisfy the request; add candidates, independent verification or more agents only when the route justifies the cost.
2. **Explicit control flow.** The router and state file make the current stage and next action inspectable.
3. **Progressive disclosure.** Keep the resident context small; move procedures, references and templates behind triggers.
4. **Determinism belongs to scripts.** File presence, manifests, placeholders, links, ids and reproducible numbers are checked by code, not by a model's confidence.
5. **Contract before generation.** Acceptance tests and non-goals are written before the artifact where the route requires it.
6. **Maker–checker separation.** The author is not the only verifier.
7. **Bounded repair.** Small feedback, one local fix at a time, finite retries, an honest stop.
8. **Single writer, shared context.** Default to one main thread for final synthesis; subagents do independent work that can be merged.
9. **Guardrails and observability.** Preflight checks, confirmation gates, compressed errors and a minimal trace.

A deliberately rejects always-on group chat, unbounded multi-agent debate, automatic long-term memory writes, and one-giant-prompt packaging as baselines.

## 🤝 Contributing

This repository is public. Bug reports, questions and focused improvements are welcome through [issues](https://github.com/cloudy-wong/prompt-foundry-bootstrapper/issues) and pull requests. See [CONTRIBUTING.md](./CONTRIBUTING.md) for the full workflow and [SECURITY.md](./SECURITY.md) for private vulnerability reporting. The same operating rules apply to changes:

1. Read `AGENTS.md`, `ROUTER.md` and the relevant module before editing.
2. Preserve progressive disclosure. Do not fold modules, references or checks into the entry point or into a single prompt.
3. If you change B's contract or structure, update `manifest.json`, the affected checks and the relevant documentation together.
4. Run the checks that cover your change, and record actual results rather than expectations.
5. Keep B's documentation self-contained: no references to `out/prompt-foundry/` or to the building process.
6. Commit with a clear message. External contributions should use a fork and pull request; maintainers can push directly to `origin/main`.

The read-only boundary applies during a run of A; maintainer changes to the kit happen between runs. For design changes, update `DESIGN.md` and keep its Chinese translation `DESIGN.zh-CN.md` in sync, or explain the decision in the commit message. For runtime testing, add real inputs and record both the command and its exit code.

## 📈 Project Status

- A is a thin, routed workspace with deterministic checks for its own structure and for B's inheritance.
- A generated B and one example run are available in [`out/prompt-foundry/`](./out/prompt-foundry/); B is designed to be moved and used independently.
- Runtime state and verification evidence are written to `work/` and excluded from version control. Behavior cases such as LITE/BUILD/FOUNDRY/META remain a mix of completed logic walkthroughs and checks that still need end-to-end runs on real requests.
- Next work: exercise B on more real tasks, tighten routing where evidence supports it, and keep paper references verified against their sources.

## 📜 License

Distributed under the [MIT License](./LICENSE). Copyright © 2026 cloudy-wong. The generated B snapshot and the included example each include a copy of this license for standalone distribution.

## 📚 References

The full bibliography is in [`REFERENCES.md`](./REFERENCES.md): 22 research papers on prompt programming, evolutionary prompt optimization, agent composition and memory, and latent reasoning, plus public engineering sources from Anthropic, Agent Skills, Cognition, HumanLayer, OpenAI, Microsoft and Manus.

Selected citations:

- Khattab et al., *[DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines](https://arxiv.org/abs/2310.03714)* (arXiv:2310.03714, 2023).
- Pryzant et al., *[Automatic Prompt Optimization with "Gradient Descent" and Beam Search](https://arxiv.org/abs/2305.03495)* (EMNLP 2023).
- Agrawal et al., *[GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning](https://arxiv.org/abs/2507.19457)* (ICLR 2026).
- Anthropic, *[Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents)*.
- Anthropic, *[Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)*.

The notes on borrowed mechanisms and their limits are in [`seed/03-paper-synthesis.md`](./seed/03-paper-synthesis.md), [`seed/sources/`](./seed/sources/), [`seed/06-external-patterns.md`](./seed/06-external-patterns.md), [`DESIGN.md`](./DESIGN.md) and B's [`references/paper-methods.md`](./out/prompt-foundry/references/paper-methods.md).

## 🙏 Acknowledgements

- The design draws on public engineering work by Anthropic, Cognition, HumanLayer, OpenAI, Microsoft and Manus; the full list is in [`DESIGN.md`](./DESIGN.md).
- The method library is built from 22 papers; see [`seed/03-paper-synthesis.md`](./seed/03-paper-synthesis.md), [`seed/sources/`](./seed/sources/) and [`out/prompt-foundry/references/paper-methods.md`](./out/prompt-foundry/references/paper-methods.md).
- Thanks to everyone whose public work made the patterns in this kit testable.
