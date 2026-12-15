# 阶段 10 · 工程地基、数据契约与测试骨架

## 本阶段使命

建立一个能安装、能构建、能跑测试、能让后续阶段安全扩容的 TypeScript 工程；定义全游戏共享的数据类型与内容契约。**不实现完整玩法、不制作正式美术、不写完整 UI**，但必须交付真实可构建的骨架，不能留下未声明的空壳。

## 必读输入

- `docs/TECH_ARCHITECTURE.md`、`docs/GDD.md`（系统/内容章节）、`docs/ACCEPTANCE.md`
- `{seed}/TECH_AND_ACCEPTANCE.md`、`{seed}/GAMEPLAY_SPEC.md` 的内容清单
- 依赖阶段 handoff（若有）与失败摘要（修复时）。

## 必须交付

1. **工程与脚本**
   - `package.json`（npm，`type: module` 可选）、`package-lock.json`、`tsconfig.json`、Vite 配置、测试配置。
   - 脚本至少：`dev`、`build`、`preview`、`test`。`npm run build` 必须产出 `dist/index.html`；`npm test` 必须真实执行测试并非零退出可发现失败。
   - 技术栈遵守 `docs/TECH_ARCHITECTURE.md`：Vite + TypeScript + Canvas 2D + DOM UI。此时可安装 Vitest 与 Playwright 相关开发依赖（若网络不可用，写清并保留可在阶段 50 补齐的脚本结构，但 `npm test` 必须可用）。
   - `index.html` 与最小的 `src/main.ts`：只显示真实的应用外壳（标题、版本、装载状态）；不得引入假商店/假完成按钮。
   - `.gitignore` 排除 `node_modules/`、`dist/`、`release/` 的生成缓存（但最终 release 产物按验收保留）等。
2. **共享数据契约（关键！）**
   - `src/data/types.ts`：定义并导出 `BuildingId`、`TechId`、`DistrictId`、`EventId`、`NpcId`、`MissionId`、`WeatherId` 等 ID 联合类型，以及 `BuildingDef`（含 id/name/size/cost/upkeep/power/income/jobs/innovation/talent/compute/powerProduce/housing/happiness/unlock/requiresTech/placement 等）、`TechDef`（costs/prereqs/effects/unlocks）、`DistrictDef`（bounds/bonus/unlockLevel）、`EventDef`（choices/effects/conditions）、`NpcDef`（profile/gift/bonus）、`MissionDef`（goal/reward）、`WeatherDef`。
   - `src/data/catalog.ts`（或等价模块）：导出空壳以外的**最小一致目录**：至少 17 个建筑 ID、12 个科技 ID、6 个区县、5 个 NPC、10 个任务、≥12 个事件、天气类型的软注册表（完整数值由阶段 20 填充，但类型必须能编译且测试覆盖“ID 总数与引用完整性”）。目录内容应足以让阶段 30 看到所有建筑 ID 与风格标签；无法一次填满的数值用 `0/null` 时必须在阶段 20 明确接管，不得伪造平衡。
   - 导出 `CONTENT_MINIMUMS` 与校验函数或测试，阶段 50 的 `verify:content` 可以复用。
3. **模块目录与占位接口**
   - 建立 `src/sim/`、`src/render/`、`src/ui/`、`src/save/`、`tests/`、`scripts/` 目录。
   - `src/sim/index.ts` 导出最小契约所需的类型与一个明确会抛错/返回未实现的函数？**不允许**用“假成功”的实现占位；可以用 `throw new Error('implemented in 20-simulation')` 作为未实现标记，但不要让 `npm test` 依赖它通过。更好：只定义类型与空导出，阶段 20 再实现行为。
   - `src/render/index.ts` 等可先只放类型声明；阶段 30 接管。
4. **测试骨架与开发文档**
   - `tests/`：至少覆盖数据目录结构、ID 引用完整性、`CONTENT_MINIMUMS` 初始断言（若数量尚未达到，需要与阶段 20 计划一致的测试标记，但 `npm test` 必须通过；例如测试跳过不存在的完整目录校验只检查类型，不得伪造完成断言）。
   - `docs/DEV_SETUP.md`：安装/开发/测试/构建命令、Node 版本、浏览器依赖、常见故障与目录说明。
   - `README.md`：可先为简短工程说明，阶段 50/95 会更新。

## 边界

- 只写 `docs/`、工程配置、`src/data/`、`src/` 的最小入口、`tests/`、`scripts/`、`public/`、`.artifacts/foundation/` 范围内；不动种子与其他阶段文件。
- 不要在此阶段生成大量正式美术、音效、完整关卡或完整 UI 逻辑。
- 任何依赖都要写入 package.json 并锁定；不要提交 `node_modules/`。
- 完成后运行 `npm test` 与 `npm run build`，把真实退出码写入 handoff；`next_stage_notes` 中列出阶段 20 必须实现的导出、数据文件与 `simulate` 脚本要求。
