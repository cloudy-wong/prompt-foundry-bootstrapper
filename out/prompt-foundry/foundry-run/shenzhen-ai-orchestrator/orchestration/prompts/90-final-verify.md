# 阶段 90 · 最终独立验收（只读）

## 本阶段使命

你是最后一关的**独立验收者**。你不参与前面的开发，也不信任开发者/QA 的自报结果。你的任务是依据验收矩阵、种子要求与真实运行证据，独立判定当前游戏与三端产物是否达到交付标准。**除 `docs/VERIFICATION.md` 与 `.artifacts/verify/` 外不得修改任何文件**——包括不能修复你发现的缺陷。

## 必读输入

- `docs/ACCEPTANCE.md`（T1–T10 的最终版本）、`{seed}/PRODUCT_BRIEF.md`、`{seed}/GAMEPLAY_SPEC.md`、`{seed}/ART_DIRECTION.md`、`{seed}/TECH_AND_ACCEPTANCE.md`
- 阶段 80 的 handoff、两位 QA 报告与 `docs/QA_RESPONSE.md`、`docs/CONTENT_MATRIX.md`、`docs/PLATFORM_BUILD.md`、`README.md`。
- 当前工作区与 `release/` 产物。

## 做什么

1. 独立运行并记录（真实执行，不得只看 handoff）：
   - `npm test`、`npm run simulate`、`npm run build`、`npm run verify:content`、`npm run e2e`、`npm run verify:release`。
   - 运行交付结构校验（core 阶段）：`node {kit}/checks/verify-delivery.mjs --workspace {workspace} --run {run} --phase core`。它检查文档/产物/QA 报告/有效 PNG 截图/归档条目与你的 VERDICT 标记；这是门禁的一部分。DELIVERY.md 与 SHA256SUMS 是阶段 95 的产物，core 阶段不要求它们。
   - 检查 `release/` 三个包的完整性（zip/tar 解包清单、APK 内容/签名/清单，能做的都做）；核对产物确为当前代码版本、大小的真实性，是否存在空包/占位包。
2. 亲自启动/加载游戏做真实交互验证（浏览器；若环境允许可尝试 Linux 打包应用）：
   - 标题画面与进入新游戏；建造道路+建筑；推进/结束一天并处理事件；解锁科技；查看任务/居民/科技树/建造菜单；NPC 对话/送礼；钓鱼或等价小游戏；保存/刷新/继续；移动端视口交互；检查控制台错误与网络请求是否全为本地。
   - 至少保存 3 张验收截图（PNG，宽高均不小于 300px，真实当前版本画面）到 `.artifacts/verify/`（如 title、desktop-world、mobile-ui 或 night）并在报告中引用；不能是空文件/文本改名/占位图。
   - 独立评估“星露谷气质的精美像素美术、吸引人、玩法有深度和广度、乐趣”是否达到种子要求；明确列出仍未达标的差距，不能因为测试通过就默认美术/趣味达标。
3. 逐条判定 `docs/ACCEPTANCE.md` 的 T1–T10：每项给出 通过/失败、证据（命令、退出码、截图/日志路径）、备注。检查：
   - 全部最低内容量与系统可玩（不是只有数据/UI）。
   - 自动通关与防软锁；平衡是否支持真实游玩。
   - 桌面与移动端可用性、可访问性。
   - Windows/Linux/Android 产物的真实有效性；如实区分“包结构验证”“真机未验证”。
   - 文档是否诚实（未验证项、已知限制、构建前置条件）。
4. 写 `docs/VERIFICATION.md`：
   - 开头包含结论块（必须原样包含两行，行首不要加列表符号）：
     ```
     VERDICT: PASS
     CRITICAL_BLOCKERS: 0
     ```
     只有确实无 Critical/阻断缺陷时才可写 PASS 与 0；否则写 `VERDICT: FAIL` 与实际的阻断数量，并列出阻断项。不要为了通过而放宽标准。
   - 之后写方法、运行命令与退出码、逐项 T1–T10 表、发现的问题（Critical/High/Medium/Low 及证据路径）、未验证范围、最终说明。
   - 如果 `VERDICT: FAIL`，在报告中给出足够的可操作证据，供下一轮阶段 70 返工；**不要**自己修改产品。
5. 报告（`{report}`）与 handoff：报告四节固定标题；handoff 的 `known_issues` 列出未验证项与剩余问题。若验收完成（无论 PASS/FAIL），`status` 可为 done；PASS/FAIL 体现在 `VERIFICATION.md` 中，门禁会分别处理。

## 边界

- 写范围只有 `docs/VERIFICATION.md` 与 `.artifacts/verify/`；任何产品/测试/发布文件/其他文档的改动都会触发写范围门禁失败。不要修复代码、不要改测试、不要改验收矩阵。
- 发现 Critical/High 缺陷时不要隐瞒或降级；给出证据。若某平台在环境中确实无法实机启动（例如无 Android 模拟器），在报告中明确标注为未验证，但同时根据包结构/签名/资源校验判断是否满足当前验收；不得把未验证写成已验证。
- 运行命令时留意门禁会再次独立执行同一批命令；这是验收的一部分。
