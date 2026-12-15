# 安全策略

[English](./SECURITY.md) · 简体中文 · [返回 README](./README.zh-CN.md)

## 支持的版本

| 版本 | 状态 |
|---|---|
| `main` | 支持；开发分支 |
| `v1.1.1` | 支持 |
| 更早的标签 | 不支持 |

安全修复按尽力而为原则提供，不保证响应时间。

## 报告漏洞

请不要在公开 issue、discussion 或 pull request 中披露漏洞。

请使用 GitHub 的私密漏洞报告：

1. 打开仓库的 [Security 标签页](https://github.com/cloudy-wong/prompt-foundry-bootstrapper/security)。
2. 选择 **Report a vulnerability**。
3. 请提供：

   - 受影响的版本或提交；
   - 涉及的组件：A、B、随附示例、检查脚本、CI 或文档；
   - 清晰的复现步骤或最小示例；
   - 影响，以及触发它所需的条件；
   - 环境信息（操作系统、Python、Node.js、Harness/DSH 与相关 provider 预设）。

   不要包含真实凭据、token 或个人数据。

如果无法使用私密报告，请提交一个不含漏洞细节的 issue，请求建立私密沟通渠道。维护者会通过私密渠道跟进。

请在修复完成并协调披露之前，给处理留出时间。

## 范围

在范围内：

- 造厂工作区的检查与脚本（`checks/`、`templates/`）；
- 生成的 Prompt Foundry（B）文件；
- 随附的 `shenzhen-ai-orchestrator` 示例及其脚本、测试与配置；
- CI 工作流与仓库模板；
- 可能诱导智能体泄露密钥、绕过权限或越界修改文件的文档。

不在范围内：

- 模型生成内容的正确性或质量（见 [`LIMITS.zh-CN.md`](./LIMITS.zh-CN.md)）；
- 第三方模型、provider 或 Harness 实现中的漏洞；
- 需要攻击者已经拥有完整本地访问权限或已被授予凭据的问题；
- 用户主动关闭确认闸门、工作区边界或其他安全控制的情况。

## 安全模型与已知边界

- 仓库不包含真实凭据。测试值是假夹具。使用随附示例时，凭据只从用户环境、本地 `.env` 文件或用户的凭据存储读取，具体取决于 provider 路径。
- A 与 B 是提示词/软件工作区；实际权限由 Harness 设置。随附示例的自动模式会启动新的 Harness 会话并消耗模型用量。它的护栏是会话/工具事件级守卫，不是进程隔离；见示例的 `docs/COST_CONTROL.md`。
- 生成的交付物与第三方输入在审查之前都应视为不可信。B 的检查器是结构检查器，不是安全边界。
- 不要在公开 issue 或发送给第三方服务的提示中粘贴密钥、隐私数据或生产日志。
