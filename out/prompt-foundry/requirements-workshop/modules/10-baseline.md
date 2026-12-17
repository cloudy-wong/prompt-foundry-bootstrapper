> Load when: RW 运行的 `stage=baseline`，需要构造完整产物 C 的基线时。
> Reads: `PRECHECK.json`、`REQUEST.md`、`baselines/<domain>.json`、`templates/C_BASELINE.template.json`。
> Produces: `C_BASELINE.json`、`CONFIRMATION-01-baseline.*`（本阶段全部关键点的用户确认记录），并通过 `gate --slug <slug>`。

## 目标

把“完整产物 C 应该包含哪些需求层次”写成可审计的结构，而不是把它留在直觉里。C = 领域骨架 + 本次请求触发的动态扩展 + 用户校正。每个骨架维度都必须有去向，不能默默漏掉。

## 步骤

1. 读取当前领域的骨架（`domain` 来自 `STATE.json`）。骨架中的 `need` 是“完整产品必须回答的问题”，`acceptance` 是可用什么证据判断它被回答。
2. **逐个维度处理**骨架：
   - 适用：放进 `layers[].dimensions`，`origin=domain_skeleton`，保留原 `id`、名称、`critical`、`need`。
   - 不适用：放进 `exclusions`，写清 `reason` 和 `basis`。关键维度只有用户明确确认（`basis=user` 且 `confirmed_by_user=true`）才能排除；非关键维度可按假设排除，但要记录影响。
   - 拿不准：默认纳入，并用假设/待确认问题在闭包阶段补齐；不要用排除来逃避。
3. **按请求动态扩展**：结合 `PRECHECK.dynamic_hints` 和原文，补齐骨架未覆盖但完整产物必需的维度。例如：
   - Steam 发行：商店页、成就、云存档、Steamworks 接入、审核与地区策略；
   - 联机/异步多人：账号、网络协议、状态同步、反作弊、断线恢复与运营；
   - 模组/创意工坊：SDK、上传/审核、版权、版本兼容与社区治理；
   - 移动端、买断/内购、战役/叙事、AI、强合规等也按同样方式处理。
   新增维度 `origin=dynamic`（用户明确要求时用 `user`），必须填写 `reason` 说明为什么它属于完整产物 C。
4. **记录校准**：`calibration` 至少一条，逐条记录 keep/add/remove/note。用户明确校正过的写 `source=user`；没有用户校正时，写明“按领域骨架与合理假设采用”，不要伪称用户确认。
5. 写 `C_BASELINE.json`，检查：
   - 每个骨架维度都在 `dimensions` 或 `exclusions` 中；
   - 维度 id 唯一、层级归属正确；关键维度没有被降级或静默排除；
   - 动态新增维度有 `reason`，校准中有 `add`；
   - 排除项有依据，校准中有 `remove`。
6. 运行 `python checks/rw_run.py gate --slug <slug>`。失败按错误逐条修复，不要放宽字段。

## 阶段关键点确认（gate 前必须）

写完 `C_BASELINE.json` 后，不能直接进入下一阶段。先向用户完整展示本阶段全部关键点，再运行 gate：

```bash
python checks/rw_confirm.py summary --stage baseline --slug <slug>
# 把 CONFIRMATION-01-baseline.md 的 C 基线、排除项与校准记录完整展示给用户
python checks/rw_confirm.py confirm --stage baseline --slug <slug> --all-key-points \
  --method conversation --evidence "用户明确确认 C 基线与范围全部关键点"
python checks/rw_confirm.py check --stage baseline --slug <slug>
```

- 必须确认该阶段全部关键点，不得只展示摘要或只确认标题。
- 用户要求修改时，修订 `C_BASELINE.json` 后重新 `summary`、重新确认；旧确认会因内容哈希变化失效。
- `check --stage baseline` 退出 0 后才能运行 `gate --slug <slug>`；未确认不得进入 audit。

## 质量提醒

- 这是 C 的边界，不是审计结论。写完基线后仍要逐个维度检查原请求是否覆盖。
- 游戏项目必须保留“UI/UX 与可玩性”层（骨架的 `experience`），并对其中的 UI 流程、可读性/无障碍、可玩性、长期品质做完整审计；不得用“程序/设计做过”替代这些维度。
- 不要把动态维度做成泛泛的“其他”类兜底；每个新增维度都要能对应一个可验收问题。
