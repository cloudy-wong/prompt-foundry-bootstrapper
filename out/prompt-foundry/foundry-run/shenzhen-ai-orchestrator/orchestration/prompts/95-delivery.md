# 阶段 95 · 交付说明与最终校验

## 本阶段使命

把通过独立验收的游戏整理成玩家和开发者都能直接使用的交付物。**不修改游戏代码、美术、测试、发布包或验收报告**；只写面向用户的说明、校验和并运行最终交付校验。

## 必读输入

- `docs/VERIFICATION.md`、`docs/ACCEPTANCE.md`、`docs/PLATFORM_BUILD.md`、`docs/CONTENT_MATRIX.md`、`README.md`（现有）、`release/` 目录清单与哈希。
- `{seed}/PRODUCT_BRIEF.md`（核对用户原始需求是否在交付说明中得到诚实概括）。

## 必须交付

1. `README.md`（玩家与开发者入口）
   - 一句话定位与特色；截图（引用仓库内真实存在的图片路径，若没有则不要写失效链接）。
   - 如何游玩：Web 版（`release/web/` 或 `dist/` 本地静态服务）、Windows、Linux、Android 的安装/启动步骤。
   - 操作说明（键盘/鼠标/触屏/快捷键）、核心玩法循环与新手指引、系统列表（建造/科技/事件/NPC/任务/钓鱼/存档等）。
   - 开发与测试：Node/npm 版本、安装、`npm run dev`、`npm test`、`npm run simulate`、`npm run build`、`npm run verify:content`、`npm run e2e`、打包命令；Android 构建前置条件。
   - 已知限制与未验证项（逐条来自 `VERIFICATION.md`/`PLATFORM_BUILD.md`，不得淡化或隐瞒）。
   - 素材与许可：所有自制程序化美术/音频与第三方依赖的许可说明（如第三方依赖列表与许可证；没有使用星露谷或其他受版权素材）。不要虚构不存在的许可证文件。
2. `DELIVERY.md`（本次交付总说明）
   - 交付清单：源码、Web 构建、Windows zip、Linux tar.gz、Android APK、文档/QA/验收报告的路径与大小、SHA256。
   - 各平台“已验证/未验证”的状态表；验收 T1–T10 的最终状态与证据链接；测试与自动通关结果摘要。
   - 用户原始目标对应的实现摘要（美术、玩法、平台支持），避免营销化夸大。
   - 后续如何维护/重新打包/再跑验收。
3. `release/SHA256SUMS.txt`
   - 为三个平台发布包（及 `release/web/index.html` 如需要）计算真实 SHA256，每行 `<hash>  <相对路径>`。必须在文件生成后计算，绝不能填占位或臆造。只写允许写入的 `release/SHA256SUMS.txt`，不覆盖其他 release 文件。
4. 最终校验
   - 运行 `node {kit}/checks/verify-delivery.mjs --workspace {workspace} --run {run}`（这是门禁也会执行的命令），并确认退出码 0。
   - 如校验发现缺文件，不要伪造；记录阻塞，`status: blocked`。
   - 核对 README/DELIVERY 中提到的每个路径都真实存在；截图/哈希与文件一致。不要把未验证写成通过。

## 边界

- 仅写 `README.md`、`DELIVERY.md` 与 `release/SHA256SUMS.txt`（不要改 `docs/` 下任何已有文档，尤其是 `docs/VERIFICATION.md`、`docs/ACCEPTANCE.md`、QA/平台报告；如果你的说明需要引用这些事实，直接引用，不要改写）。不改游戏代码、测试、发布包、种子、验收结论文档或编排器。
- 不要重命名/移动/删除任何 release 产物；不要用新包覆盖旧的发布包；不要隐藏失败。
- 完成后报告四节与 handoff 必须包含：实际运行过的校验命令/退出码、README/DELIVERY/SHA 文件路径、验证结论与仍存在的限制。
