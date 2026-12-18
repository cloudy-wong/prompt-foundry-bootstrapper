# 外部会话任务书 · {{session_id}}

> 这是给一个**新顶层会话**的自包含任务书。填实每一节；worker 不读主会话历史，只按本文件与列出的输入工作。
> 会话语义：`kind` = subsystem / module / content / work / integrate / verify；依赖 = {{depends_on}}；拓扑 = {{topology}}。
> 路径基准：默认相对运行目录；plan.json 中 `path_base: "root"` 的会话，输入/输出/写范围相对系统根。

## 目标

{{这个会话要交付什么、为什么、给谁用；一句话可判定目标，不写“想办法做好”}}

## 入口与技能

- 子系统/模块/内容会话的入口：{{系统注册表/入口路径；先读入口及其 INDEX，按该角色的规则执行；子系统会话必须与 registry 的 entry 一致；其他会话可写“见输入”}}
- 技能：{{只列 plan.json 中的 skills 路径（如 skills/session-mesh/SKILL.md）；不复制技能正文；没有则写“无”}}
- 主系统与每个子系统是不同顶层会话；本会话不加载其他子系统的阶段模块。

## 输入

- {{只列 worker 需要读的文件路径；来自上游时写明由哪个会话产出}}
- 只读上面列出的输入；需要更多材料时在结果 `issues` 里交回主控制器，不自行扩大范围。

## 输出

- {{要写的文件实际位置（相对系统根；结果 JSON 的 outputs 必须照抄 plan.json 的 outputs 字符串）}}

## 写范围

- 只允许写：{{write_scope 路径；与 plan.json 一致}}
- 不得写 `BRIEF.md`、`EVAL.md`、`manifest.json`、`STATE.*`、`orchestration/plan.json`、`orchestration/state.json` 或本任务书之外的目录；不修改验收项。

## 验收与证据

- 验收项：{{对应 BRIEF 的 T 编号或本会话的明确通过条件}}
- 至少运行一条确定性检查（存在/非空/复算/测试/链接/格式），把命令与真实退出码写进结果 JSON 的 `checks`；没有运行不得写通过。
- 完成后写 `orchestration/results/{{session_id}}.json`，按 `templates/SESSION_RESULT.json` 填实：`session`、`status`（done/failed/blocked）、`summary`、`outputs`、`checks`、`issues`、`next`。

## 上下文与预算

- 令牌/工具调用/时长预算：{{max_tokens}} tokens / {{max_tool_calls}} 次工具 / {{max_seconds}} 秒；尝试上限：{{max_attempts}} 次（重试是新顶层会话，不复用本会话）。
- 上下文边界：只读列出的输入，长日志写文件并给路径；不要在会话里倾倒整份日志或无关材料。
- 自动启动时本会话由 DSH 新建为顶层会话：任务书是唯一权威，不加载工作区主协议；session id、顶层会话头与工具调用会被记录并校验。
- 本会话内不得启动外部会话、不得嵌套子代理或再次编排；需要扩容或跨范围修改时写进 `issues` 交回主控制器。

## 停机

- 达到预算/时间、缺少必需输入、权限不足、关键假设不成立或连续失败时，停止并写 `status=failed` 或 `blocked`、原因、已完成部分与下一步；交付最强部分，不伪造证据。
- 不整篇重写上游产物；只在写范围内做最小必要修改/生产。
