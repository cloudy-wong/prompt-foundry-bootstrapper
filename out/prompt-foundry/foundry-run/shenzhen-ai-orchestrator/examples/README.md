# 示例与自测说明

本目录不包含真实游戏或真实模型输出。所有“示例执行”均为**合成自测**，只用于证明交付物B的编排逻辑。

## 假 DSH 全流程

`tests/fake-dsh.mjs` 模拟 DSH headless 的 NDJSON 事件与产物写入；`tests/helpers.mjs` 为 12 个阶段生成最小文件、假归档、校验和与报告，使每个阶段门都能被真实执行。测试：

```bash
node --test --test-concurrency=1 tests/*.test.mjs
```

覆盖：

- 全流程 12 阶段 + 独立 QA 并行 + 全新会话 + 写范围快照 + 最终 `verify-delivery`；
- 最终验收 FAIL → 70/80/90 一轮返工 → 再验收通过；
- 阶段门失败 → 新修复会话；连续失败到上限 → blocked；
- token / 工具调用 / 超时 / 默认子代理 / workflow 守卫；
- 会话内子代理不可放开（遗留的 `--allow-subagents` 参数无效，调用仍被终止）；多智能体由 60a/60b 并行顶层会话实现；
- 手动模式 `next` → 人工新顶层会话 → `gate` → 修复；
- 策略选择函数（串行默认、同组且不相交才并行）。

> 警告：这些文件是模拟数据，绝不能被解读为 Games 已实现或平台包已验证。真实游戏生产需运行 `orchestrator.mjs run`，由真实模型会话产出。

## 真实 CLI 探测

```bash
node orchestrator.mjs doctor
```

只执行 `--profile headless --help`，不调用模型。实际结果记录在 `EVAL.md`。
