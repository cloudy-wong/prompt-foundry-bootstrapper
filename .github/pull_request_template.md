<!-- English or Chinese is welcome. 可用中文或英文填写。 -->

## Summary / 摘要

<!-- What problem does this PR solve? 这个 PR 解决什么问题？ -->

## What changed / 改动内容

<!-- Key changes and the rationale. 主要改动与理由。 -->

## Verification / 验证

Commands run and actual results:

```text
python3 checks/verify_a.py
python3 checks/verify_b.py out/prompt-foundry
```

<!-- For the included example, also run: 如改动示例，也请运行：
node --test --test-concurrency=1 tests/*.test.mjs
node checks/check-kit.mjs
-->

## Checklist / 检查清单

- [ ] Read the relevant project instructions before changing A or B.
- [ ] Preserved progressive disclosure; no new single-prompt collapse.
- [ ] B's user documentation remains self-contained and portable.
- [ ] Updated the affected example requests in `USAGE.md` for all impacted routes.
- [ ] Updated user-facing documentation in both English and Chinese where applicable.
- [ ] Updated the B snapshot, manifest, checks or tests if the contract or behavior changed.
- [ ] Added or updated evidence for behavior changes; no unrun check is reported as passing.
- [ ] No secrets, credentials, private data or runtime output are included.
- [ ] Contribution is provided under the repository's MIT License.

Mark items as N/A if they do not apply. 如不适用，请注明 N/A。
