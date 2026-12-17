# INDEX · 按需加载地图

常驻只有 `AGENTS.md` 与本文件。仅按当前阶段加载对应模块。

## 启动与状态

```text
python checks/rw_run.py init --slug <slug> --request-file <file> [--domain auto|game|software|general] [--force] [--runs-root <dir>]
python checks/rw_run.py status --slug <slug> [--runs-root <dir>]
python checks/rw_run.py gate --slug <slug> [--runs-root <dir>]
python checks/rw_run.py verify --slug <slug> [--runs-root <dir>]
python checks/rw_confirm.py summary --slug <slug> [--runs-root <dir>]
python checks/rw_confirm.py summary --stage baseline|audit|closure --slug <slug> [--runs-root <dir>]
python checks/rw_confirm.py confirm --slug <slug> --all-key-points --method conversation|document --evidence "<用户明确确认全部关键点的依据>"
python checks/rw_confirm.py confirm --stage baseline|audit|closure --slug <slug> --all-key-points --method conversation|document --evidence "<用户明确确认本阶段全部关键点的依据>"
python checks/rw_confirm.py reject --slug <slug> --note "<用户要求修改的内容>"
python checks/rw_confirm.py check --slug <slug> [--runs-root <dir>]
python checks/rw_confirm.py check --stage baseline|audit|closure --slug <slug> [--runs-root <dir>]
```

默认运行根目录是 RW 自己的 `output/`；在 PF 中接入时，生成内容集中到 `<PF>/requirements-workshop/output/rw-<slug>/`，PF 从那里读取 `requirements-pack.json`、`RW_REPORT.md` 和确认记录。原始请求的输入副本仍保存在 PF run 的 `foundry-run/<slug>/requirements/request.md`。

完整审计必须在 `baseline`、`audit`、`closure` 每个阶段 gate 前完成该阶段全部关键点的用户确认（`CONFIRMATION-01/02/03-*`），不能用最终一次确认代替；最终确认还要求上述阶段确认全部有效。

## 阶段模块

| 阶段 / 模块 | 何时加载 | 写入的产物（运行目录内） | gate |
|---|---|---|---|
| `precheck`（脚本） | 任何项目请求到来、决定是否要 RW 时 | `PRECHECK.json`、`PRECHECK.md` | 无需 |
| `modules/00-intake.md` | 收到请求、尚未建立运行时 | `STATE.json`、`REQUEST.md`；预检通过时直接生成跳过的 pack | init |
| `modules/10-baseline.md` | `stage=baseline` | `C_BASELINE.json` | `baseline` |
| `modules/20-audit.md` | `stage=audit` | `COVERAGE.json` | `audit` |
| `modules/30-closure.md` | `stage=closure` | `REQUIREMENTS.json`、`DECISIONS.json` | `closure` |
| `modules/40-verify.md` | `stage=done`，交接或复验时 | 读取 `RW_REPORT.md`、`requirements-pack.json`、全部审计产物与确认记录 | verify |
| `checks/rw_confirm.py --stage` | `baseline` / `audit` / `closure` 产物完成、gate 前 | `CONFIRMATION-01-baseline.*`、`CONFIRMATION-02-audit.*`、`CONFIRMATION-03-closure.*` | 阶段 `confirm` / `check` |
| `checks/rw_confirm.py` | run `done` 后、交接给 PF/下游前 | `CONFIRMATION.md`、`CONFIRMATION.json` | `confirm` / `check` |

## 基准与模板

| 文件 | 用途 |
|---|---|
| `baselines/game.json` | 游戏领域骨架（含 UI/UX 与可玩性层） |
| `baselines/software.json` | 软件/应用领域骨架 |
| `baselines/general.json` | 非游戏/软件的通用项目兜底 |
| `templates/*.json` | 四类审计 JSON 的结构示例 |

## 强制规则（核心不变量）

1. 完整产物 C 由“领域骨架 + 动态扩展 + 用户校正”组成，每一层都要有明确纳入或排除记录。
2. 覆盖矩阵必须涵盖 C 的全部维度，状态只能是 `covered` / `partial` / `missing`。
3. 所有 `partial` / `missing` 维度必须被补齐需求覆盖；否则闭包门禁失败。
4. `requirements-pack.json` 是给 PF 的机器可读交接；Markdown 是给人读的证据。
5. 运行目录结构固定；不要手改 `STATE.json`，用脚本 gate 推进。
6. 执行 RW 时，每个关键阶段都必须单独向用户完整展示并确认全部关键点；不能用最终一次简要确认替代。阶段确认记录必须在后续阶段 gate 前有效。
7. 最终结果必须经用户确认全部关键点：`CONFIRMATION.json` 的 `status=confirmed`、`confirmation_scope=all_key_points` 且 `rw_confirm.py check` 退出 0 才能交付；最终确认还要求三个阶段确认均有效。需求内容变化会使旧确认失效。

## 输出目录

```text
output/<slug>/
  REQUEST.md                 # 原请求副本
  STATE.json / STATE.md      # 运行状态
  PRECHECK.*                 # 预检
  C_BASELINE.* / COVERAGE.*  # 完整审计（如执行）
  REQUIREMENTS.* / DECISIONS.*
  RW_REPORT.md
  requirements-pack.json     # PF 的机器可读输入
  CONFIRMATION-01-baseline.* # C 基线与范围阶段确认
  CONFIRMATION-02-audit.*    # 覆盖审计阶段确认
  CONFIRMATION-03-closure.*  # 补充需求与决策阶段确认
  CONFIRMATION.md            # 最终交付的全部关键点确认稿
  CONFIRMATION.json          # 最终确认记录与来源哈希
```

PF 的读取顺序：`requirements-pack.json` → `RW_REPORT.md` → 阶段确认记录 → `CONFIRMATION.md`。未完成当前阶段或最终关键点确认时只能向用户展示，不能继续。

## PF 接入

读取 `integration/PF_HOOK.md`；安装脚本是 `integration/install_pf_hook.py`。安装后，PF 在项目类请求进入契约前调用本系统的预检和完整审计，输出到 `requirements-workshop/output/`，并在进入生产前完成用户确认。
