# PF 接入方式 · Requirements Workshop

RW 通过“把自身安装进目标 PF 副本”的方式接入。安装器不会修改源 RW 与目标 PF 之外的目录；只有显式执行 `--apply` 时，才按下面列出的动作修改目标 PF。安装后，PF 在每次项目开发类请求进入契约前执行 RW 预检；缺层时完整审计并把补充需求并入 PF 的契约。

## 会话边界（MESH）

安装后的 PF 使用 `MESH` 执行模式把 RW 作为独立子系统会话运行：主系统与 RW 是不同顶层会话，主会话只保存原始请求副本、创建/记录 RW 会话并读取交接文件（`requirements-pack.json`、`RW_REPORT.md`、确认记录），不加载 RW 阶段模块、不运行 RW 阶段推进/确认命令、不代签。RW 会话按本系统自己的 `AGENTS.md`/`INDEX.md` 完成预检、审计、阶段与最终确认、gate 与 verify；其输出仍在 `requirements-workshop/output/rw-<slug>/`。具体计划、任务书、结果与校验见 PF 的 `modules/05-requirements-workshop.md`、`modules/12-subsystems.md`、`mesh/PROTOCOL.md` 与 `checks/orchestrate.py`。

## 强制规则（不可跳过）

1. 所有 RW 生成的需求内容写入 `<PF>/requirements-workshop/output/rw-<slug>/`，每次 PF 运行一个独立目录；不得把 PF run 的 `requirements/` 当作 RW 输出目录。
2. PF 只从该目录的 `requirements-pack.json` 读取需求，并核对 `RW_REPORT.md`、阶段确认记录、`CONFIRMATION.md`、`CONFIRMATION.json`；原始请求只作为输入副本留在 `foundry-run/<slug>/requirements/request.md`。
3. **执行过程中的关键点确认**：完整审计时，`baseline`、`audit`、`closure` 三个阶段都必须在各自 `gate` 前完整展示本阶段全部关键点并取得用户确认；确认记录为 `CONFIRMATION-01/02/03-*`，不得只给摘要或用最终一次确认替代。
4. **最终交付确认**：进入合同/生产前，必须完整展示最终 `CONFIRMATION.md` 的全部关键点并取得用户明确确认；最终确认要求三个阶段确认全部有效且确认检查退出 0。未确认、被驳回、内容变化或确认检查非 0 时不得继续，不得伪造确认。

## 安装

从本 RW 根目录执行（先看计划，再应用）：

```bash
python integration/install_pf_hook.py --pf /path/to/prompt-foundry
python integration/install_pf_hook.py --pf /path/to/prompt-foundry --apply
```

安装动作：

1. 把本 RW 复制到 `<PF>/requirements-workshop/`（忽略 `rw-runs/`、`output/`、`pf-backup/` 与缓存，避免复制历史运行）。
2. 写入 `<PF>/modules/05-requirements-workshop.md`（PF 的项目需求前置模块）。
3. 通过带标记的幂等区块，把强制钩子写入 `<PF>/AGENTS.md`、`<PF>/INDEX.md`、`<PF>/modules/00-intent.md`。
4. 准备 `<PF>/requirements-workshop/output/`；目录已存在时保留已有运行，只在缺少时写入输出目录说明 `README.md`。

重复安装会替换标记区块，不产生重复文本，并保留已有的需求输出。目标 PF 已有一个不是本安装器创建的 `requirements-workshop/` 或 `modules/05-requirements-workshop.md` 时，默认拒绝；需要显式 `--force`。

## 运行语义

- PF 收到项目开发类请求并在 `foundry_run init --execution-mode MESH` 建好 run 后，读 `<PF>/modules/05-requirements-workshop.md` 与 `modules/12-subsystems.md`，为主系统与 RW 分别建立/使用顶层会话（RW 会话 `kind=subsystem`、`system=requirements-workshop`、`entry=requirements-workshop/AGENTS.md`）。
- 原始请求作为输入副本保存在 `<PF>/foundry-run/<slug>/requirements/request.md`；RW 通过 `--runs-root requirements-workshop/output --slug rw-<slug>` 运行，生成内容集中到 `<PF>/requirements-workshop/output/rw-<slug>/`。
- PF 从 `requirements-workshop/output/rw-<slug>/requirements-pack.json` 读取机器可读需求，从 `RW_REPORT.md` 读取报告，从 `CONFIRMATION.json` 核验用户确认；旧位置的 `requirements/rw-<slug>` 若存在，只是兼容链接。
- 预检返回 `RW_REQUIRED`（或显式强制）时，按 RW 模块依次完成 baseline、audit、closure。每个阶段都必须在 gate 前向用户完整展示该阶段全部关键点并记录确认（`CONFIRMATION-01-baseline.*`、`CONFIRMATION-02-audit.*`、`CONFIRMATION-03-closure.*`），不得跳过或合并；三个 RW gate 都必须退出 0，补充需求与假设并入 PF `BRIEF.md`。
- 预检覆盖充分时 RW 记录 `SKIPPED`；PF 必须把这个结论和覆盖证据写进 `BRIEF.md`，不得把它说成完整审计。
- 进入 PF 合同/生产前，必须完成全部阶段确认，生成最终确认稿 `CONFIRMATION.md` 并向用户完整展示全部关键点；只有用户明确确认全部关键点后才记录 `CONFIRMATION.json`，且 `python requirements-workshop/checks/rw_confirm.py check --runs-root requirements-workshop/output --slug rw-<slug>` 必须退出 0。最终 `confirm` 会拒绝绕过或过期的阶段确认；需求内容变化会使相关旧确认失效，需要重新确认。
- PF 在进入生产前还要执行 RW `verify`；非 0、无有效 pack、或未获用户确认时不得继续。

## 证据与边界

- 默认不修改当前 PF 本体；只有用户明确要求安装并授权后才执行 `--apply`。接入前先做 dry-run，发现陌生冲突默认拒绝，不使用 `--force` 绕过。
- 安装器对 PF 的强制是“可执行指令 + 可验证 pack + 用户确认记录 + 会话计划/结果”的组合，不改变 PF 核心 `foundry_run.py` 的状态机。如果宿主 PF 不读取被注入的模块或不使用 MESH 会话，自动触发就不会发生；真实 PF 运行中的自动加载与分会话仍需运行验证。
- 阶段确认与最终确认记录是流程证据，不代替语义评审；确认稿应让用户完整看到该阶段全部关键点（补充需求及验收标准、假设、问题默认路径等）。
- 该钩子不适用于纯回答或非项目任务；PF 应在 BRIEF 中写明跳过原因。
