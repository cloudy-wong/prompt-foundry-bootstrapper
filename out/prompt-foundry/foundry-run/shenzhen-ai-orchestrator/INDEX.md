# INDEX · 交付物B（深圳AI之都编排系统）

按“你现在要做什么”只加载一行对应的入口；不要预读全部。

| 你要做的事 | 打开 | 说明 |
|---|---|---|
| 让 DSH 开始使用 B | `SKILL.md` | DSH 技能正文：硬约束、立即执行命令、加载地图。 |
| 人类首次使用 / 安装技能 | `START-HERE.md` | 从零上手、环境要求、自动/手动两种模式、如何看结果。 |
| 快速了解包内容 | `README.md` | 一页式总览、文件地图、验证命令、已知限制。 |
| 运行、恢复、排障 | `docs/RUNBOOK.md` | 常用命令、状态含义、blocked 处理、凭据/权限、安全移除。 |
| 理解编排理念与候选取舍 | `docs/DESIGN_DECISIONS.md` | 单会话多代理为何被否、确定性编排器为何被选、手动回退与 DSH 证据。 |
| 核对 DSH 相关事实 | `docs/DSH_MECHANISMS.md` | headless 新会话/事件流/skill 发现等安装版事实、来源与未验证项。 |
| 弄清成本/子代理怎么被限制 | `docs/COST_CONTROL.md` | 预算、事件守卫、prompt 上限、并行规则、手动模式边界。 |
| 游戏到底要产出什么 | `seed/PRODUCT_BRIEF.md` → 按需其余种子 | 用户原始需求与最低验收契约；不是已完成的游戏。 |
| 查阶段、改任务书/门禁 | `orchestration/stages.json`、`orchestration/prompts/` | 12 阶段的 DAG、写范围、预算、门禁、输出契约。 |
| 查/改默认预算与权限 | `config/orchestrator.config.json` | token/会话/工具/时长/报告上限、权限模式、并行数。 |
| 跑自测与最终校验 | `tests/`、`checks/verify-delivery.mjs` | 假 DSH 场景自测；游戏最终交付校验脚本。 |
| 看阶段执行协议 | `orchestration/prompts/_protocol.md` | 每个阶段 worker 都读的共同规则。 |
| 看技能安装实现 | `orchestrator.mjs` 的 `install-skill` | 复制到 `.dsh/skills/shenzhen-ai-orchestrator`。 |
| 查交付证据 | `BRIEF.md`、`EVAL.md`、`STATE.md`、`manifest.json` | 本轮交付的契约、验证、状态与机械清单。 |

## 两层使用入口

1. **DSH 侧**：把本目录安装为 skill（`node orchestrator.mjs install-skill --scope project` 或复制到 `$DSH_HOME/skills/`）。DSH 目录只加载 SKILL 摘要，调用时再读 `SKILL.md`。
2. **终端/CI 侧**：直接运行 `node orchestrator.mjs <命令>`，不经过 LLM 编排会话；编排器本身确定性执行、零模型调用（只有各阶段 worker 才调用模型）。

## 最小文件地图

```
SKILL.md / INDEX.md / START-HERE.md / README.md
orchestrator.mjs              编排 CLI（init/doctor/status/next/gate/run/unblock/install-skill）
lib/                          配置、DAG、prompt、门禁、DSH 事件守卫、调度器
orchestration/stages.json     12 阶段 DAG、写范围、预算、门禁
orchestration/prompts/        _protocol.md + 12 张阶段任务书
config/orchestrator.config.json   默认限额与权限
seed/                         游戏需求种子（产品/玩法/美术/技术与验收）
checks/verify-delivery.mjs    游戏最终交付的独立校验（阶段 95 门禁）
tests/                        假 DSH 运行器、场景、自测
docs/                         设计、机制、成本、运行手册
templates/                    报告/handoff 模板
```

## 阶段顺序（详情见 orchestrator/stages.json）

`00-charter` → `10-foundation` → `20-simulation` → `30-art` → `40-gameplay-ui` → `50-integration-content` → `60a-functional-qa` ‖ `60b-visual-ux-qa` → `70-remediation` → `80-platform-package` → `90-final-verify` → `95-delivery`

- 仅 `60a/60b` 是默认可并行组（`--jobs 2`）；其余阶段串行。
- 每个阶段默认 1 个新顶层会话；门禁失败可再开最多 2 个**全新**修复会话。
- `90-final-verify` 失败且仍有返工额度时，会重置 `70/80/90` 再运行一轮；额度耗尽后 blocked。
