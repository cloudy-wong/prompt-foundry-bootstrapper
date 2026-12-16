# Capability Limits: Ceiling and Floor

[简体中文](./LIMITS.zh-CN.md) · **English**

This document defines the useful range of Prompt Foundry Bootstrapper (**A**) and the Prompt Foundry (**B**) it generates: **what it can achieve at best (the ceiling)**, **what it guarantees at worst (the floor)**, and the limits no configuration removes. Its purpose is to give "verified" a checkable meaning, not to promise that outputs are inherently correct.

## How to read this document

- **Floor:** behavior A must preserve no matter how hard the task is, how weak the model is, or whether a run is interrupted. Even at the lowest point, you get a delivery whose structure is intact and whose failures are reported honestly; B may not have passed every check at that point and must not be treated as a finished system.
- **Ceiling:** the best result A and B can reach under favorable conditions: a tool-capable Harness with file and shell execution, sufficient budget, real data, and independent verification.
- **Your actual result sits between them.** How close it gets to the ceiling is decided by evidence, not by documentation wording or model confidence.

## Floor

### What A always guarantees

- It writes only to `out/` and `work/` during a run and does not modify the builder kit (`AGENTS.md`, `ROUTER.md`, `modules/`, `seed/`, `templates/`, `checks/`, `DESIGN.md`, `DESIGN.zh-CN.md`).
- It reads `ROUTER.md`, loads only the files triggered by the current stage, and writes or updates `work/STATE.md` at the start; after an interruption, the next run resumes from that file.
- It generates a complete B workspace at `{target_path}`: a thin entry, demand-loaded routing, stage modules, delivery playbooks, a reference library, templates, deterministic checker scripts and self-contained documentation.
- Mechanical items — structure, placeholders, links, manifests and T-id coverage — are decided by scripts. A script's exit code is a hard boundary; a model cannot declare it passed.
- It does not claim completion before the checks triggered by the current stage actually pass. When they cannot pass, it delivers the strongest part and lists the gaps, the real check results, and the remaining risks in the handoff.
- A specific user request is A's input, not its direct deliverable. A does not solve one-off tasks for the user; B faces concrete requests.
- External publishing, deleting or overwriting important files, spending, obtaining credentials, and changing core rules require explicit confirmation.
- It does not fabricate tool execution, check results or paper citations; without evidence, it marks claims as unverified.

### What B always guarantees (even at the floor)

- The LITE / BUILD / FOUNDRY / META routes and the four delivery playbooks (`document`, `code`, `analysis`, `prompt-system`) exist and trigger when their conditions apply; LITE can be a direct answer, and no request is forced through a heavy process.
- File-producing tasks leave `BRIEF.md`, `EVAL.md`, `manifest.json` and `STATE.md` in `foundry-run/<slug>/`; non-LITE deliveries declare at least one `task_checks` entry (with `name` and `command`, optionally `script` and `evidence`).
- `checks/run_checks.py` requires a declared route and validates structure, manifests, T-id coverage and placeholders; for non-LITE routes it requires `STATE.md` (目标/当前阶段/下一步 or English equivalents), and for META at least one `task_checks` entry with a runnable code `script`. It does not run commands inside an untrusted delivery package by default. Task-specific checks are actually executed by the process, and their real commands and exit codes are recorded in `EVAL.md`.
- `checks/foundry_run.py` manages non-LITE state and stages; `gate` actually executes declared task checks at verify/package and `verify` re-runs final checks for an external orchestrator or CI. `checks/orchestrate.py` validates ORCH plans, session results and completion. Both controllers provide `selftest` with negative/mutation fixtures. These gates catch missing or tampered artifacts and fake script declarations, but they cannot prove semantic correctness or stop an agent from fabricating state while it still controls the workspace.
- Local repair after a failure is bounded (at most 3 rounds). Without improvement, it stops honestly and keeps the evidence gathered so far.

### What the floor does not include

The floor is not a quality floor. It does not guarantee that content is correct, complete, novel or valuable; that checks cover every risk of the task; that B is usable in a Harness without file or command execution; or that the structure stays complete when checks are skipped. When checks fail, you get "the strongest part plus a statement of gaps", not a usable finished product.

## Ceiling

### What can be achieved under favorable conditions

- One run produces a portable, self-contained, reusable B. The next Harness session sets `out/prompt-foundry/` as its working directory and starts with a one-sentence request.
- B routes between clear, ambiguous and complex requests, keeps genuinely different candidates for complex tasks, falsifies them from an independent viewpoint, and leaves a reviewable record through `BRIEF.md`, acceptance items, T-ids, task checks and real evidence.
- File deliverables can contain recomputable numbers, rerunnable commands, inspectable interfaces and resumable state. These are the actual substance of "verified", not a tone of assurance.
- The included example delivery shows the level of organization the FOUNDRY route can reach: an orchestrator for a 12-stage game-production pipeline with stage gates, repair sessions, resource limits and a manual fallback.

### What reaching the ceiling requires

- A Harness that can execute file and shell tools and retain a session or workspace, plus a model with the reasoning and domain ability the task needs.
- Python 3.9+; A's and B's own checker scripts use only the standard library.
- A target path, a request (optionally with complex background), and whatever data, tools or network access the task actually needs.
- Enough time, context and token budget, with cost reserved for independent verification and real runs.
- Decidable acceptance: task-specific tests or recomputation commands exist and are run; key conclusions receive independent verification or human acceptance.
- Confirmation for high-impact actions, and human-set thresholds for important risks.

### What bounds the ceiling

- **Model capability:** A and B do not train model weights or add knowledge to the underlying model. Latent states, weight training and geometry in the papers are inspiration for process design, not text-only capabilities.
- **Verification coverage:** a passing check proves only that the checked item passed. Semantic correctness, real citations, argument quality and user satisfaction still need independent verification and your acceptance.
- **Evidence and data:** without tools or network access, it cannot pretend to search or test; inaccessible data cannot become verified fact; unverified content must be marked as unverified.
- **Budget and time:** more candidates, more independent verification and more repair rounds require real model calls. A tight budget may lower quality, but it does not cancel the floor's duty to report honestly.
- **Task type:** tasks that require real external actions, high-stakes deterministic conclusions such as legal or medical advice, or work beyond the available material cannot have their risks removed by a prompt system.
- **Model compliance:** A and B explicitly declare that they are runtime protocols, and B's controller/checker enforce declared routes, state, executable task checks and ORCH completion. A model can still imitate a file layout, skip steps or write plausible-looking state and scripts while it controls the workspace. State fields are cross-checked against the controller's append-only log, and external runners can pass `--expect-route`/`--expect-mode` from outside the workspace; without such an anchor, an agent that can edit both state and logs can still forge them. ORCH controllers validate plans/results but cannot prove that sessions were truly separate top-level sessions or nested-subagent-free; that needs external logs or human review. Scripts reduce the chance of being fooled; they do not remove the need for independent acceptance.

### What no configuration can achieve

- Replacing the progressive, modular B with one complete prompt.
- An unconditional correctness guarantee for open-ended semantic conclusions.
- Bypassing Harness permission and confirmation gates to perform external actions, spend money or obtain credentials.
- Proving the system has no errors or covers every possible failure mode.

## Operating conditions and resources

| Item | Requirement or default |
|---|---|
| A entry budget | `AGENTS.md` ≤ 2500 characters, `ROUTER.md` ≤ 3500 characters, combined ≤ 5000 characters, checked by `checks/verify_a.py` |
| Python | 3.9+; checker scripts use only the standard library |
| A write boundary | While A runs, it writes only to `out/` and `work/` |
| Human confirmation | External publishing, deleting or overwriting important files, spending, credentials, changing core rules |
| B file deliverables | `BRIEF.md`, `EVAL.md`, `manifest.json`, `STATE.md`, with `manifest.route` declared; non-LITE needs at least one `task_checks` entry; META needs at least one `task_checks` entry with a runnable code `script` |
| B runtime | `checks/foundry_run.py` (`init/candidate/status/gate/verify/stop/selftest`); ORCH additionally uses `checks/orchestrate.py` and `orchestration/` plans/results |
| Repair rounds | At most 3 rounds of local repair |
| Example orchestrator | Default global limit of 24 top-level sessions and 3,500,000 tokens; that default belongs to the example and does not bind A or B |

## How to tell which layer you are on

1. **Structure:** `python3 checks/verify_a.py` and `python3 checks/verify_b.py out/prompt-foundry` both exit `0`. This proves A's structure and B's inherited structure, not the quality of any particular task's output.
2. **Task:** the delivery declares `task_checks`, and the real commands and exit codes are recorded in `EVAL.md`; numbers can be recomputed, tests rerun, and failures reported honestly.
3. **Near the ceiling:** counter-evidence found by independent verification is handled or explicitly reported; real tool output was used; data sources, scope and unverified items are stated; you have accepted the result.

When only the structural checks pass, you may claim "structure passes" — not "quality is verified".

## When to use it

- **Fits:** prompt-production systems you will reuse; deliverables that can be split into parts with checkable acceptance; complex work that needs decisions, evidence and resumable state on record.
- **Not a fit for handing directly to A:** one-off small tasks (A deliberately does not do them; B answers them via LITE); demands for "guaranteed correct" with no tools or evidence; actions on external systems without human confirmation.
- **To raise results:** prefer task-specific checks, real data and tools, independent verifiers and explicit acceptance. Adding prompt length, candidate count or agent count by itself does not raise the ceiling.
- To verify this repository yourself, run the commands in [README.md](./README.md). To use the generated B, walk through the full example in [USAGE.md](./USAGE.md).
