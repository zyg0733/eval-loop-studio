# 第 4 课：Capability 与双层预算

预计用时：30 分钟。

## 学习目标

- 理解 Pydantic AI v2 Capability 在本产品中的最小职责；
- 区分单次 Agent run 的内层限制和产品总尝试次数；
- 验证零工具、零隐藏输出修复和单请求边界。

## 本课产出

- 一张双层预算图；
- 一张从 `max_iterations` 推导最大模型请求数的预算表；
- 一份说明 Capability 权限边界的短答。

## 开始前预测

在运行测试前填写：`max_iterations=5`、`request_limit=1`、`tool_calls_limit=0` 时，最多产生多少
外层 attempt、模型请求和工具调用？如果结构化输出无效，框架是否会隐藏修复？

## 动手实验

先阅读 [`capabilities.py`](../../src/eval_loop_studio/capabilities.py)的固定守卫文本，再在
[`agent.py`](../../src/eval_loop_studio/agent.py)找到 `AgentRetries`、`UsageLimits`、
`ModelSettings` 和 `anyio.fail_after`。

执行 Agent 合同测试：

```bash
uv run pytest -q tests/unit/test_agent.py
uv run pytest -q tests/unit/test_agent.py -k "budget or policy or malformed"
```

把两层预算画成下面的关系：

```mermaid
flowchart TD
    H["宿主外层循环 1–5 次"] --> R["一次 Pydantic AI Agent.run"]
    R --> U["UsageLimits: request=1, tools=0, tokens 有上限"]
    R --> T["60 秒模型设置与应用超时"]
    R --> O["一个 AttemptOutput 或一个 GenerationFailure"]
    O --> V["宿主 verifier 与收据"]
    V -->|"未通过且仍有预算"| H
```

本项目的 Capability 只组合固定 instructions 和稳定 ID，不添加 tools、hooks、MCP、WebSearch
或动态 model settings。官方 v2 文章展示的丰富能力是框架可能性，不是本产品默认权限。

## 预期结果

- `function_tools` 与 native tools 都为空；
- `request_limit=1`，`tool_calls_limit=0`；
- `AgentRetries(tools=0, output=0)` 不进行隐藏工具或输出修复重试；
- usage 超限或结构化输出错误在第一次响应后形成类型化失败；
- 外层 `max_iterations` 不会改变一次 Agent run 的请求上限。

## 完成验证

分别为“单次 run”和“完整产品 run”写出请求上限公式，并用测试输出验证。再列出 Capability
明确不负责的五项宿主职责。按[课程评分标准](rubrics.md)达到等级 2。

## 常见错误

- 把 `request_limit=1` 当作整个产品只能尝试一次；它只约束内层 run。
- 认为 Capability 是安全沙箱；它是组合机制，权限仍取决于实际工具和宿主边界。
- 同时开启框架 retry 与宿主 retry；这会让一次“尝试”对应多次隐藏请求。
- 只依赖 SDK timeout；应用还需要自己的取消范围和持久状态语义。

## 检查点

1. 一项 `max_iterations=5` 的任务最多有几次外层尝试？每次最多几次模型请求？
2. Capability 在本项目中明确没有负责哪些事情？
3. 为什么“框架支持 WebSearch”不等于教学产品应该默认开启它？

完成后再核对[参考答案](reference-answers.md#第-4-课)。

下一课：[外层循环与 SQLite 账本](05-outer-loop-and-ledger.md)。
