# 参与维护

[English](./CONTRIBUTING.md) · 简体中文 · [返回 README](./README.zh-CN.md)

感谢你改进 Prompt Foundry Bootstrapper。这个仓库包含造厂工作区（A）、生成的 Prompt Foundry（B）、一个完整示例，以及围绕它们的文档与检查。欢迎用中文或英文贡献。

## 开始之前

- 如果会改动 A 的行为，先读 [AGENTS.md](./AGENTS.md) 与 [ROUTER.md](./ROUTER.md)。
- 先了解设计和 B 的使用方式：[DESIGN.zh-CN.md](./DESIGN.zh-CN.md)、[LIMITS.zh-CN.md](./LIMITS.zh-CN.md) 与 [USAGE.zh-CN.md](./USAGE.zh-CN.md)。
- 先搜索已有的 issue 与 pull request，避免重复。
- 发现安全漏洞时，请按 [SECURITY.zh-CN.md](./SECURITY.zh-CN.md) 私密报告，不要公开提交 issue。

## 本地环境

- Python 3.9+，用于结构检查；检查脚本只用标准库。
- Node.js 20+，用于示例的命令行工具与测试；示例没有 npm 依赖。
- 示例测试需要 `zip`、`unzip` 与 `tar`；Linux 与 macOS 通常自带。
- 运行检查不需要网络。

## 需要运行的检查

运行覆盖你改动的检查。CI 使用同一组命令。

在仓库根目录：

```bash
python3 checks/verify_a.py
python3 checks/verify_b.py out/prompt-foundry
```

在示例目录：

```bash
cd out/prompt-foundry/foundry-run/shenzhen-ai-orchestrator
node --test --test-concurrency=1 tests/*.test.mjs
node checks/check-kit.mjs
```

GitHub Actions 会在推送到 `main` 以及 pull request 时运行同一组检查。请在 pull request 里列出运行的命令与结果。

## 改动规则

- 保持渐进式工作区：薄入口、显式路由、按需模块、脚本化检查。不要把 A 或 B 折叠成一条大提示词。
- 保持运行机制优先：入口必须是可执行协议并明确禁止仿写其目录布局；非 LITE 运行使用程序化控制器，不能只信模型自述。改动 B 的检查器、控制器、ORCH 模式或这条规则时，同步更新 `templates/B_RUN_CHECKS.py`、`templates/B_FOUNDRY_RUN.py`、`templates/B_ORCHESTRATE.py`、ORCH 模板、`templates/B_AGENTS.md.template`、`out/prompt-foundry/` 快照与 `verify_a.py`/`verify_b.py` 的自测/夹具。
- 执行 A 时不要修改造厂套件；维护变更应在两次运行之间进行。
- 保持 B 自包含。B 的用户文档与文件必须使用相对 B 的路径，不得引用构建方的输出路径或构建过程。
- 改动 A 的合同、生成说明或 B 的结构时，同步更新 [`out/prompt-foundry/`](./out/prompt-foundry/) 快照、清单、受影响的检查和文档。不要靠手改快照来掩盖检查失败。
- 改动路由或行为时，同步更新 [`out/prompt-foundry/CASES.md`](./out/prompt-foundry/CASES.md) 中的相关用例与 [USAGE.zh-CN.md](./USAGE.zh-CN.md) 中的示例请求。每条受影响的路由都应保留示例。
- 面向用户的文档是双语的。修改有中文对应版本的文档时，请同时更新两种语言。
- 不要把 `work/` 或 `runs/` 下的运行产物、环境文件、凭据或隐私数据提交进仓库。`.gitignore` 已覆盖常见情况；提交前检查 `git status`。
- 测试夹具必须明显是假的。不要在测试、文档或示例中放入看似真实的 provider 密钥、token 或个人数据。示例测试中的假值只用于确认日志不会打印密钥。
- 贡献按仓库的 [MIT 许可证](./LICENSE) 授权。提交 pull request 即表示你确认有权按该许可证贡献代码与文本。

## Pull Request

1. Fork 仓库并创建分支。
2. 做聚焦的改动，按需补测试与文档。
3. 运行相关检查。
4. 按 pull request 模板填写摘要与验证证据。
5. 提交 pull request。CI 必须通过，维护者可能要求修改。

小型文档修复可以直接提 pull request。较大的设计修改或 B 合同变更，请先开 issue 讨论方向。

## Issue

请使用 issue 模板，保持报告聚焦且可复现。不要包含密钥、凭据、私人提示、个人数据或未脱敏的日志。安全问题请按 [SECURITY.zh-CN.md](./SECURITY.zh-CN.md) 处理。

这是一个志愿者项目，响应时间不固定。
