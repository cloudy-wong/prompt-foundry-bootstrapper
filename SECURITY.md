# Security Policy

English · [简体中文](./SECURITY.zh-CN.md) · [Back to README](./README.md)

## Supported versions

| Version | Status |
|---|---|
| `main` | Supported; development branch |
| `v1.1.1` | Supported |
| Older tags | Not supported |

Security fixes are provided on a best-effort basis, without a guaranteed response time.

## Reporting a vulnerability

Please do not disclose a vulnerability in a public issue, discussion or pull request.

Use GitHub's private vulnerability reporting:

1. Open the repository's [Security tab](https://github.com/cloudy-wong/prompt-foundry-bootstrapper/security).
2. Select **Report a vulnerability**.
3. Include:

   - the affected version or commit;
   - the component: A, B, the included example, checks, CI or documentation;
   - clear reproduction steps or a minimal example;
   - the impact and the conditions required to trigger it;
   - environment details (OS, Python, Node.js, Harness/DSH and provider preset where relevant).

   Do not include real credentials, tokens or personal data.

If the private reporting option is not available, open an issue that asks for a private channel and contains no vulnerability details. The maintainer will follow up through a private channel.

Please allow time for a fix and coordinated disclosure before publishing details.

## Scope

In scope:

- the bootstrapper's checks and scripts (`checks/`, `templates/`);
- the generated Prompt Foundry (B) files;
- the included `shenzhen-ai-orchestrator` example, its scripts, tests and configuration;
- CI workflows and repository templates;
- documentation that could cause an agent to exfiltrate secrets, bypass permissions or modify files outside the stated boundary.

Out of scope:

- the correctness or quality of model-generated content (see [LIMITS.md](./LIMITS.md));
- vulnerabilities in third-party models, providers or Harness implementations;
- issues that require an attacker to already have full local access or to have been given credentials;
- a user voluntarily disabling confirmation gates, workspace boundaries or other safety controls.

## Security model and known boundaries

- The repository contains no real credentials. Test values are fake fixtures. When the included example is used, credentials are read only from the user's environment, local `.env` files or the user's credential store, depending on the provider path.
- A and B are instruction/software workspaces; their effective permissions are set by the Harness. The included example's automatic mode starts new Harness sessions and consumes model usage. Its guardrails are session/tool-event guards, not process isolation; see the example's `docs/COST_CONTROL.md`.
- Generated deliverables and third-party inputs should be treated as untrusted until reviewed. B's checker is a structural checker, not a security boundary.
- Do not paste secrets, private data or production logs into public issues or prompts sent to third-party services.
