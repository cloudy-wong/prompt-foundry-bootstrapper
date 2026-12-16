# Usage Guide

English · [简体中文](./USAGE.zh-CN.md) · [Back to README](./README.md)

This guide shows how to use Prompt Foundry Bootstrapper (A) and the Prompt Foundry system it generates (B). The walkthrough uses the included output in [`out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/) as the concrete example. It covers B's four routes (LITE, BUILD, FOUNDRY, META) and the example's manual and automatic paths, both provider presets, optional parallel scheduling and optional skill installation.

## 1. Know which layer you are using

```text
A  Prompt Foundry Bootstrapper (this repository)
   └─ run once ──────────────────────────────► B  Prompt Foundry (out/prompt-foundry/)
                                                   └─ one request ──► C  a deliverable in foundry-run/<slug>/
```

| Layer | Where | What it is |
|---|---|---|
| **A** | Repository root | The thin, progressively loaded workspace that builds B. |
| **B** | [`out/prompt-foundry/`](./out/prompt-foundry/) | The prompt-production system. Give it a request and it produces a real deliverable. |
| **C** | `out/prompt-foundry/foundry-run/<slug>/` | The deliverable produced by B: contract, files, manifest and verification evidence. |

The included example is a **C** deliverable:

```text
out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/
```

It is a complete DSH orchestration kit produced by B in a FOUNDRY route. Its own documents call the kit "交付物B" because it was the deliverable of that particular task; in this repository's A → B → C naming, it is a C deliverable, not the Prompt Foundry B.

**Harness note:** A and B are harness-neutral. The included example happens to target DeepSeek Harness (DSH): it has its own Node.js CLI and, for full automatic runs, needs a DSH CLI and headless model credentials. You do not need DSH to use B on another harness; the example is a worked sample plus a runnable DSH kit.

## 2. Use B directly

This is the usual starting point. Open a Harness session that has file read/write and command execution.

1. Clone the repository and, if you have not already, start a Harness session whose working directory is `out/prompt-foundry/`:

   ```bash
   git clone https://github.com/cloudy-wong/prompt-foundry-bootstrapper.git
   cd prompt-foundry-bootstrapper/out/prompt-foundry
   ```

2. Send a request:

   ```text
   Execute per AGENTS.md: <your one-sentence request>
   ```

   You can ask in any language. Section 3 below gives a worked request for each route.

3. B starts a run: it reads `AGENTS.md` and `INDEX.md`, chooses a route (LITE / BUILD / FOUNDRY / META) and execution mode (`SOLO` by default, `ORCH` for large or parallelizable work). For BUILD/FOUNDRY/META it runs `python3 checks/foundry_run.py init ...` to create `STATE.json`/`STATE.md`, advances only through `gate`, and loads and executes only the modules, playbooks, templates and checks it needs. This is an instruction to run the workspace, not to imitate its directory layout in the result.

4. When the task produces files, B writes a run directory:

   ```text
   out/prompt-foundry/foundry-run/<slug>/
     BRIEF.md        requirements, assumptions and acceptance tests (T1…)
     <deliverables>  the report, code, analysis, plan or other requested files
     manifest.json   declared files, route and task checks
     EVAL.md         commands, exit codes and evidence for the acceptance tests
     STATE.json      machine state managed by foundry_run.py (route/mode/stage/gates)
     STATE.md        progress, decisions and next steps
     runtime.log.jsonl  append-only runtime and gate trace
     orchestration/  ORCH plans, session briefs, results and launches (ORCH only)
   ```

5. From inside `out/prompt-foundry/`, check the package with B's deterministic checker:

   ```bash
   python3 checks/run_checks.py foundry-run/<slug>
   ```

   The checker requires a declared `route`, then validates files, T-id coverage, placeholders and task-check declarations. For non-LITE routes it also requires `STATE.md` with `目标 / 当前阶段 / 下一步` (or English equivalents); for META it requires at least one `task_checks` entry with an existing, non-empty, runnable code `script` (not a `.md`/`.txt` document). It does **not** prove that the content is correct; `EVAL.md` records the real commands and results for task-specific checks.

   The runtime controller is the authoritative stage gate:

   ```bash
   python3 checks/foundry_run.py status --slug <slug>
   python3 checks/foundry_run.py gate --slug <slug>
   python3 checks/foundry_run.py verify --slug <slug>
   ```

   `gate` actually runs task checks at `verify`/`package` and advances only on exit `0`. `verify` is the non-mutating final check for an external orchestrator or CI: it does not write STATE, but it does execute declared task checks, so use it on trusted packages. `python3 checks/foundry_run.py selftest` and `python3 checks/orchestrate.py selftest` exercise negative and mutation fixtures in temporary workspaces.

The included example is one FOUNDRY-route result. The request that produced it was a multi-turn request for a DSH orchestration system for a multi-stage game project. A comparable one-sentence request is:

```text
Execute per AGENTS.md: Design a DSH orchestration system that starts a fresh top-level session for each stage, builds the single-player pixel game "SimCity: Shenzhen AI Capital" from scratch (Windows / Android / Linux), and limits each session's token use, tool calls, duration and repair attempts.
```

B may ask clarifying questions when needed, but it defaults to reasonable assumptions and records them in `BRIEF.md`.

## 3. Example requests for every route

B picks the route; you do not choose it explicitly. Open [`out/prompt-foundry/`](./out/prompt-foundry/) in a Harness session and send `Execute per AGENTS.md: <request>`. The table below shows the request part for each route and the kind of result to expect.

| Route | Example request | What to expect |
|---|---|---|
| **LITE** | Rewrite "The project is completely finished, so there shouldn't be any problems" in a more professional way for a client email. | A directly usable rewrite in the reply; no run directory is forced. |
| **BUILD** | Turn `inputs/sales.csv` into a Q3 review and deliver `report.md` plus 3 charts; compute revenue, orders, repeat-purchase rate and channel contribution so every number can be recomputed. | A run directory with `BRIEF.md`, the report and charts, any task-specific checks, `manifest.json` and `EVAL.md`. |
| **FOUNDRY** | Help me prepare next week's board materials on whether we should enter a new overseas market. I only have scattered ideas and no agreed framing yet. | A decision-oriented artifact with assumptions, options, evidence, risks and a recommendation; complex work may compare multiple approaches and undergo independent verification. |
| **META** | Build me a prompt system that turns a vague client request into a deliverable proposal; it should keep improving over time, not be one giant prompt. | A modular prompt-system workspace with a thin entry, routing, checks and tests — plus a runnable entry/check that was actually run; not a single long prompt and not a directory-only description. |

The included deliverable in [`out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/) is a FOUNDRY-route result. B can start a request as BUILD and later handle it as FOUNDRY if it turns out to be ambiguous, high-value or constraint-heavy. Adversarial requests (for example, asking for fabricated citations or a 100% guarantee) are governed by B's boundaries rather than by a separate route; see [`out/prompt-foundry/CASES.md`](./out/prompt-foundry/CASES.md).

Execution modes are orthogonal to routes. `ORCH` is optional and is meant for work with multiple independently verifiable packages, context pressure or a clear parallel speed-up: `foundry_run.py init --execution-mode ORCH` and `modules/15-orchestrate.md` lead to `orchestration/plan.json`, self-contained session briefs, new top-level sessions (serial/parallel/hybrid), result records and an independent verify session managed by `checks/orchestrate.py`. In-session subagents do not substitute for those external sessions.

> [!NOTE]
> A and B are runtime protocols, not documentation templates. If you ask to "follow the AGENTS.md/INDEX.md/modules structure", the run still performs the task: ordinary file tasks get their own format and checks, and only a task that genuinely builds a prompt system uses the META route with a runnable mechanism and real run evidence.

## 4. Try the included example

The example is in [`out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/). It is a DSH orchestration kit for producing *SimCity: Shenzhen AI Capital*, a single-player pixel game, across 12 new top-level sessions. It is **not** the finished game and contains no game source, APK or EXE.

Terms used here — top-level session, stage gate, repair session, cost guard and others — are defined in the [glossary](./GLOSSARY.md).

### Entry points

| File | Use it for |
|---|---|
| [`README.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/README.md) | Overview, file map and design boundaries |
| [`START-HERE.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/START-HERE.md) | Step-by-step human onboarding |
| [`SKILL.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/SKILL.md) | DSH skill entry |
| [`orchestrator.mjs`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/orchestrator.mjs) | CLI for init / doctor / status / next / gate / run / unblock / install-skill |
| [`BRIEF.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/BRIEF.md), [`EVAL.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/EVAL.md), [`REVIEW_REPORT.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/REVIEW_REPORT.md), [`STATE.md`](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/STATE.md) | The contract, evidence and review record for this example run |

### Requirements

- **Node.js ≥ 20** and npm for the example CLI. The kit itself has no npm dependencies.
- **DSH** for automatic or manual execution of the example's stages.
- **Automatic mode** additionally needs a resolvable DSH CLI and headless model credentials. Without them, use manual mode.
- Later game production needs browser/E2E tooling, Electron packaging and a JDK/Android SDK; see `START-HERE.md` for details.

### Try the safe commands first

These prepare and inspect the workflow without starting a model session:

```bash
cd out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator
node orchestrator.mjs --help
node orchestrator.mjs doctor
node orchestrator.mjs init --run runs/shenzhen-ai-capital
node orchestrator.mjs status --run runs/shenzhen-ai-capital
node orchestrator.mjs next --run runs/shenzhen-ai-capital
```

- `doctor` checks the DSH CLI, credential hints and packaging tools. It does not print secret values or call a model. It may exit non-zero when automatic mode is not available; that is expected and means you should use manual mode.
- `init` creates an independent run directory with a workspace, seeds and configuration. It does not overwrite an existing run by default.
- `next` writes the next stage's task prompt and prints a complete startup line for a new top-level DSH session. It does not execute the task.
- `runs/` is a local runtime directory and is ignored by Git in this repository.

### Manual mode — no headless credentials required

1. Run `next` as shown above.
2. Create a new top-level DSH session with the working directory printed by `next`.
3. Paste the printed startup line, let the session complete the task, and return to your terminal.
4. Run the gate:

   ```bash
   node orchestrator.mjs gate --run runs/shenzhen-ai-capital --stage 00-charter
   node orchestrator.mjs status --run runs/shenzhen-ai-capital
   ```

5. Run `next` again for the following stage. If the gate failed, `next` produces a repair prompt instead.

The same prepare-only step is available as `node orchestrator.mjs run --run runs/shenzhen-ai-capital --manual`; it also does not start a model session.

Manual mode cannot enforce per-session token limits or block in-session subagents. For hard guardrails, use automatic mode. See `docs/COST_CONTROL.md` in the example for details.

### Automatic mode — consumes real model usage

Only start this when you have DSH CLI access and headless credentials and you accept the usage cost.

If DSH Desktop already has OpenCode Go configured:

```bash
node orchestrator.mjs init --run runs/shenzhen-ai-capital --provider opencode-go
node orchestrator.mjs doctor --run runs/shenzhen-ai-capital
node orchestrator.mjs run --run runs/shenzhen-ai-capital
```

If you use the generic headless/DeepSeek path, set `DEEPSEEK_API_KEY` in the environment or `$DSH_HOME/.env`, then run:

```bash
node orchestrator.mjs init --run runs/shenzhen-ai-capital
node orchestrator.mjs run --run runs/shenzhen-ai-capital
```

`run` starts a new top-level headless session for each stage, verifies stage gates independently and opens repair sessions when a gate fails. It is serial by default; `--jobs 2` only parallelizes independent phases in the same group. The default limits are 24 top-level sessions and 3,500,000 tokens in total; see `config/orchestrator.config.json`. In-session subagents and `workflow` are deliberately blocked.

To opt into parallel scheduling for stages in the same parallel group (currently the two QA stages):

```bash
node orchestrator.mjs run --run runs/shenzhen-ai-capital --jobs 2
```

This is still automatic mode and still consumes real model usage.

### Install as a DSH skill (optional)

```bash
node orchestrator.mjs install-skill --scope project --project-root <your-project>
```

Or install it at user scope with `--scope user`. After installation, a new DSH session can load the skill through `/shenzhen-ai-orchestrator` or a natural-language request. Installation only copies the kit; it does not change DSH profiles or call a model.

### Observe and recover

```bash
node orchestrator.mjs status --run runs/shenzhen-ai-capital
```

The run record lives in the run directory: `state.json`, `reports/`, `handoffs/`, `gates/`, `logs/` and `prompts/`. If a stage is blocked, inspect the status and gate evidence, fix the environment or task contract, then:

```bash
node orchestrator.mjs unblock --run runs/shenzhen-ai-capital --stage <stage-id>
node orchestrator.mjs run --run runs/shenzhen-ai-capital --stage <stage-id>
```

Do not lower acceptance criteria or blindly raise limits to get past a block.

### Self-check the example

```bash
node --test --test-concurrency=1 tests/*.test.mjs
node checks/check-kit.mjs
```

These tests use a fake DSH runner and do not call a model. The example's `EVAL.md` and `REVIEW_REPORT.md` record the full evidence and known limits. The complete game-production run is intentionally not included; running it would consume model usage and produce the game project under the run's workspace.

## 5. Verify the repository

From the repository root:

```bash
python3 checks/verify_a.py
python3 checks/verify_b.py out/prompt-foundry
```

Both checks should exit 0; they need Python 3.9+ and use only the standard library. `verify_a.py` validates the bootstrapper workspace; `verify_b.py` validates the generated B's structure, progressive disclosure and inheritance, and exercises B's own checker on valid/invalid fixtures. See [`README.md`](./README.md) for what the checks do and do not prove.

## 6. Boundaries and next steps

- For the full ceiling and floor contract of A and B, see [`LIMITS.md`](./LIMITS.md).
- Research papers and engineering sources behind the design: [`REFERENCES.md`](./REFERENCES.md).
- B does not guarantee that any content it produces is correct; its checks are mechanical, and semantic quality still needs independent verification and your acceptance.
- The included example is one DSH-targeted deliverable. Its game-production workflow has not been run end to end in this repository; only the kit's own tests and environment probes are recorded.
- To rebuild B from A, use the root [README](./README.md) and run A in a Harness session.
- The B snapshot and the example each include a copy of the MIT License. Keep the relevant copy with them when sharing separately; see [`out/prompt-foundry/LICENSE`](./out/prompt-foundry/LICENSE) and the [example LICENSE](./out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator/LICENSE). The repository is MIT licensed.
- Questions and bug reports: [open an issue](https://github.com/cloudy-wong/prompt-foundry-bootstrapper/issues).
