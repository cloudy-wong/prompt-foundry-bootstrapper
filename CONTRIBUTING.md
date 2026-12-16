# Contributing

English · [简体中文](./CONTRIBUTING.zh-CN.md) · [Back to README](./README.md)

Thanks for taking the time to improve Prompt Foundry Bootstrapper. This repository contains the bootstrapper (A), the generated Prompt Foundry (B), a worked example, and the documentation and checks around them. Contributions in English or Chinese are welcome.

## Before you start

- Read [AGENTS.md](./AGENTS.md) and [ROUTER.md](./ROUTER.md) if you will change how A behaves.
- Read [DESIGN.md](./DESIGN.md), [LIMITS.md](./LIMITS.md) and [USAGE.md](./USAGE.md) to understand the design and how B is meant to be used.
- Search existing issues and pull requests to avoid duplicates.
- Found a vulnerability? Follow [SECURITY.md](./SECURITY.md) instead of opening a public issue.

## Local setup

- Python 3.9+ for the structure checks. They use only the standard library.
- Node.js 20+ for the included example's CLI and tests. The example has no npm dependencies.
- `zip`, `unzip` and `tar` are required by the example's test suite; Linux and macOS usually provide them.
- No network access is required for the checks.

## Checks to run

Run the checks that cover your change. These are the same commands CI uses.

From the repository root:

```bash
python3 checks/verify_a.py
python3 checks/verify_b.py out/prompt-foundry
```

For the included example:

```bash
cd out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator
node --test --test-concurrency=1 tests/*.test.mjs
node checks/check-kit.mjs
```

GitHub Actions runs the same checks on pushes to `main` and on pull requests. Include the commands you ran and their results in the pull request.

## Change rules

- Keep the workspace progressive: thin entry points, explicit routing, on-demand modules and checks in scripts. Do not fold A or B into one large prompt.
- Keep the runtime-first rule: entries must stay executable protocols that explicitly forbid imitating their directory layout; non-LITE runs use the programmatic controller and never trust model self-report alone. When changing B's checker, controllers, ORCH mode or this rule, sync `templates/B_RUN_CHECKS.py`, `templates/B_FOUNDRY_RUN.py`, `templates/B_ORCHESTRATE.py`, ORCH templates, `templates/B_AGENTS.md.template`, the `out/prompt-foundry/` snapshot and the selftests/fixtures in `verify_a.py`/`verify_b.py`.
- Do not modify the builder kit during a run of A. Maintainer changes happen between runs.
- Keep B self-contained. B's user docs and files must use paths relative to B and must not reference the builder's output path or build process.
- If you change A's contract, generation instructions or B's structure, update the generated [`out/prompt-foundry/`](./out/prompt-foundry/) snapshot, its manifest, the affected checks and the documentation together. Do not hand-edit the snapshot merely to hide a failing check.
- If you change routing or behavior, update the affected cases in [`out/prompt-foundry/CASES.md`](./out/prompt-foundry/CASES.md) and the worked requests in [USAGE.md](./USAGE.md). Every affected route should still have an example.
- User-facing documentation is bilingual. When you change a document that has a Chinese counterpart, update both versions together.
- Do not commit runtime output in `work/` or `runs/`, environment files, credentials or private data. `.gitignore` covers the common cases; check `git status` before committing.
- Test fixtures must be obviously fake. Do not put realistic provider keys, tokens or personal data in tests, docs or examples. The example's tests use deliberately fake values only to check that secrets are not printed.
- Contributions are licensed under the repository's [MIT License](./LICENSE). By submitting a pull request you confirm you have the right to contribute the code and text under that license.

## Pull requests

1. Fork the repository and create a branch.
2. Make a focused change, including tests and documentation where relevant.
3. Run the relevant checks.
4. Fill out the pull request template with your summary and verification evidence.
5. Open the pull request. CI must pass, and maintainers may ask for changes.

Small documentation fixes are welcome as direct pull requests. For larger design changes, or changes to B's contract, open an issue first so the approach can be agreed on.

## Issues

Use the issue templates and keep reports focused and reproducible. Do not include secrets, credentials, private prompts, personal data or unredacted logs. For security problems, use [SECURITY.md](./SECURITY.md).

This is a volunteer project; response times vary.
