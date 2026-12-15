---
name: Bug report / 问题反馈
about: Report a reproducible problem in A, B, the example, checks, CI or docs / 报告可复现的问题
title: "[Bug]: "
labels: bug
assignees: ""
---

<!-- Write in English or Chinese. 可用中文或英文填写。 -->
<!-- If this is a security vulnerability, do not post it here. See SECURITY.md. 如涉及安全漏洞，请勿在此公开，请按 SECURITY.md 处理。 -->
<!-- Remove secrets, credentials, private prompts and personal data from logs and examples. 请对日志与示例脱敏。 -->

## Affected area / 涉及部分

- [ ] A: bootstrapper, docs or checks
- [ ] B: `out/prompt-foundry/`
- [ ] Example: `shenzhen-ai-orchestrator`
- [ ] CI or GitHub templates

## Environment / 环境

- OS:
- Python version (for checks):
- Node.js version (for the example):
- Harness / DSH version (if relevant):
- Provider preset (if relevant; do not include secrets):
- Version or commit:

## What happened / 发生了什么

<!-- Describe the actual behavior. 描述实际行为。 -->

## What you expected / 预期结果

<!-- Describe what should have happened. 描述预期行为。 -->

## Reproduction / 复现步骤

1.
2.
3.

```text
Command or prompt (redacted)
```

## Evidence / 证据

<!-- Relevant output, exit code or screenshot. Redact secrets first. 相关输出、退出码或截图；请先脱敏。 -->

## Checks run / 已运行的检查

- [ ] `python3 checks/verify_a.py`
- [ ] `python3 checks/verify_b.py out/prompt-foundry`
- [ ] Example tests: `node --test --test-concurrency=1 tests/*.test.mjs`
- [ ] Example structure: `node checks/check-kit.mjs`
- [ ] Not run / 不适用
