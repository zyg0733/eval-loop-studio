# 课程术语表

## Agent

Pydantic AI 与模型交互的主要容器，可组合 model、instructions、tools、结构化输出、依赖和
Capabilities。本项目的精确类型是 `Agent[RunDeps, AttemptOutput]`，并保持零工具边界。

## typed dependencies / deps

传给一次 Agent run 的宿主侧类型化依赖。`RunDeps` 保存本轮 `GenerationContext`；它不会自动
进入模型消息。模型看到任务是因为应用另外发送了序列化 JSON 用户消息。

## structured output

模型结束一次 run 时必须满足的类型。这里是冻结的 `AttemptOutput`，只有一个有界
`candidate` 字段；解析失败会转成类型化生成失败，而不是让任意字典进入 verifier。

## Capability

Pydantic AI v2 用来组合 instructions、tools、hooks 和 model settings 的单元。本项目只使用
始终启用的固定守卫 instructions 与审计 ID，不开启 tools、Web、MCP 或动态 hooks。

## always-on / on-demand Capability

always-on Capability 从第一次模型请求起生效。on-demand Capability 设置
`defer_loading=True`，先以目录项出现，模型调用 `load_capability` 后才激活整个 bundle；
deferred instructions 会作为工具结果进入消息历史。当前产品的守卫必须 always-on。

## Hooks

Pydantic AI Capability 提供的生命周期拦截点，可观察或修改 run、模型请求、工具、输出、事件和
错误路径。`before_*` 正序、`after_*` 反序、`wrap_*` 按中间件嵌套。Hooks 是高权限扩展点，
不能替代工具权限、确定性 verifier 或沙箱。

## per-run state / `for_run()`

Capability 实例默认在同一个 Agent 的多个 run 间共享。自定义 Capability 若保存可变状态，应
覆盖异步 `AbstractCapability.for_run()`，为每次 run 返回新实例；新的 typed deps 不会自动隔离
Capability 自身状态。

## 内层循环

一次 `Agent.run` 内由框架完成的模型调用、可能的工具调用和结构化输出处理。本项目用
`UsageLimits`、零重试与超时把它限制为最多一次模型请求、零工具调用。

## 外层循环

宿主 `RunOrchestrator` 管理的 1–5 次产品尝试。每轮调用一次内层 run，然后由 verifier 判定；
未通过且还有预算时，只把失败检查事实交给下一轮。

## UsageLimits

Pydantic AI 对一次 run 的 request、tool call 与 token 使用上限。它不持久化产品状态，也不
替代外层 `max_iterations`。

## FunctionModel

由 Python 函数产生受控 `ModelResponse` 的 Pydantic AI 模型实现。项目用它提供无需
`OPENAI_API_KEY` 的默认 Demo，并在测试中精确观察消息、output tool 和 usage。

## Pydantic Evals

代码优先的 AI 系统评测框架。`Dataset` 包含多个 `Case`，experiment 用同一个 task 执行它们，
evaluator 对结果打分或断言。本项目的进阶实验只运行离线确定性 Evals，不把评测报告写成运行
状态。

## offline / online evaluation

offline eval 在部署前对策划、版本化的数据集运行；online evaluation 附着到生产或预发布调用，
通常后台采样。后者需要额外的隐私、遥测、保留、成本与反馈治理，当前产品没有启用。

## observability

通过 traces、metrics 或 logs 观察请求、延迟、token 与错误。它回答“发生了什么”，不自动回答
“输出是否正确”，也不是 `PASSED` 的来源。

## verifier

宿主拥有的纯确定性判定器。它对规范化 candidate 执行封闭检查并返回逐条 `CheckReceipt`；
没有网络、模型、文件或时钟依赖。

## 收据 / receipt

一次尝试的不可变记录，包含任务哈希、版本、candidate 或失败、usage 和逐条检查事实。只有
模型结果返回宿主并成功原子提交后才有收据；硬中断窗口内的请求可能没有收据。

## canonical hash

对规范 JSON 字节计算的小写 SHA-256，用来稳定标识收据对应的任务。它不是数字签名，不提供
身份、机密性或防数据库管理员篡改。

## idempotency

相同 endpoint、幂等键和请求指纹重放原始响应的合同。相同键配不同指纹会冲突，防止客户端
在不确定响应时重复创建不同命令。

## durable execution

把长流程的步骤和进度持久化，使应用错误或重启后可以恢复。它会改变请求重放、模型成本、工具
副作用和收据合同；引入工作流引擎本身并不自动提供 arbitrary side effect 的 exactly-once。

## 重放 / replay

恢复时再次交付事件或重新执行步骤。安全重放要求区分纯计算、已持久化结果和外部副作用，并为
副作用提供稳定业务幂等键或补偿/人工确认策略。

## Run Capsule

从详情 API 导出的只读运行快照，包含 run、任务、版本、attempt 与逐条检查证据。它用于本机
学习、重放和 Diff，不是签名归档，也不应包含或公开传播秘密与受监管数据。

## receipt replay / 收据重放

把历史 task 与已保存 candidate 输入当前 verifier，产生一份新的比较结果。它不同于恢复执行：
不会继续原 run、增加 attempt 或覆盖历史收据。失败 attempt 没有 candidate，必须单独解释。

## Diff

历史检查收据与当前重放结果的逐字段差异。合法 Diff 可能来自有意版本迁移、规范化规则或检查
顺序变化；发现差异后应保留两份证据并解释原因，不能直接修改旧收据消除差异。

## 终态

不再继续外层循环的状态：`PASSED`、`EXHAUSTED`、`FAILED`、`CANCELLED`、`INTERRUPTED`。
终态不可逆；只有 `RUNNING` 可以在保存未通过收据后继续下一轮。

## PASSED

所有已声明确定性检查都通过。它只证明候选满足这些规则，不证明事实正确性或内容安全性。

## Harness

Pydantic AI v2 文章所说的框架外层能力集合，可涵盖 memory、guardrails、context management、
文件系统或 code mode。本项目没有引入 Harness 权限，只借鉴“内层 loop 与宿主控制分层”的
设计思想。

继续学习可查阅 Pydantic 官方
[Agent](https://pydantic.dev/docs/ai/core-concepts/agent/)、
[Dependencies](https://pydantic.dev/docs/ai/core-concepts/dependencies/)、
[Output](https://pydantic.dev/docs/ai/core-concepts/output/)和
[Capabilities](https://pydantic.dev/docs/ai/core-concepts/capabilities/)、
[Hooks](https://pydantic.dev/docs/ai/core-concepts/hooks/)、
[Pydantic Evals](https://pydantic.dev/docs/ai/evals/evals/)及
[Durable execution](https://pydantic.dev/docs/ai/integrations/durable_execution/overview/)文档。
