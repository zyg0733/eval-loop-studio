# 第 3 课：定义 typed Agent

预计用时：35 分钟。

## 学习目标

- 读懂 `Agent[RunDeps, AttemptOutput]` 的依赖类型与输出类型；
- 区分宿主侧 typed deps 和模型实际看到的消息；
- 用 `FunctionModel` 验证消息、结构化输出和 usage，而不请求真实 LLM。

## 本课产出

- 一张“宿主 deps / 模型消息 / 结构化输出”职责对照表；
- 一次 `FunctionModel` 测试证据；
- 对空历史与每轮新 deps 的解释。

## 开始前预测

在读 `agent.py` 前先回答：如果只把任务放进 `RunDeps`，但不发送 JSON 用户消息，当前模型能否
看见 `goal`？再预测连续两次 `generate()` 会有几条历史消息。把理由写入实验记录。

## 动手实验

运行完整 Agent 单元测试：

```bash
uv run pytest -q tests/unit/test_agent.py
```

然后按下面顺序阅读 [`agent.py`](../../src/eval_loop_studio/agent.py)：

1. `GenerationContext` 只包含严格 `TaskSpec` 与有界失败反馈；
2. `RunDeps` 是 `frozen=True, slots=True` 的本轮宿主依赖；
3. `PydanticCandidateGenerator.agent` 的类型是 `Agent[RunDeps, AttemptOutput]`；
4. `Agent(...)` 显式声明 `output_type=AttemptOutput` 与 `deps_type=RunDeps`；
5. `generate()` 同时传入 `context.model_dump_json()` 和 `deps=RunDeps(context=context)`；
6. `message_history=()` 保证每个外层尝试都是新对话。

核心形状可以缩写为：

```python
agent: Agent[RunDeps, AttemptOutput] = Agent(
    model,
    output_type=AttemptOutput,
    deps_type=RunDeps,
    capabilities=[generation_guard],
)

result = await agent.run(
    context.model_dump_json(),
    deps=RunDeps(context=context),
    message_history=(),
    usage_limits=limits,
)
```

这段是阅读地图；真正可执行定义以 [`agent.py`](../../src/eval_loop_studio/agent.py)为准。重点查看
[`test_agent.py`](../../tests/unit/test_agent.py)如何让 `FunctionModel` 捕获消息后解析 JSON，
而不是锁死一整句 prompt 文案。

## 预期结果

- Agent 测试全部通过，且测试期间真实模型请求被禁止；
- `AttemptOutput` 缺少 `candidate` 时会成为 `INVALID_OUTPUT`，不会以半合法字典进入宿主；
- 两次 `generate()` 各自只有一条新用户消息；
- 第一轮 candidate 不会泄漏进第二轮历史；
- token usage 被转换成产品自己的严格 `TokenUsage` 收据类型。

typed deps 不会自动变成模型上下文。当前项目没有工具或动态 instructions 读取 deps，所以模型
之所以看见任务，是因为同一个 `GenerationContext` 被显式序列化为 JSON 用户消息。

## 完成验证

画出三栏表：`RunDeps` 保存什么、JSON 用户消息暴露什么、`AttemptOutput` 接受什么。运行
`tests/unit/test_agent.py` 后，用测试名称指出哪条证据保护空历史和单次请求。按
[课程评分标准](rubrics.md)达到等级 2。

## 常见错误

- 误以为 `deps_type` 会把依赖内容自动发给模型；它只建立宿主侧类型合同。
- 把目标拼进系统指令；目标和检查属于不可信用户数据。
- 复用上一轮 message history；这会改变预算、隐私与重放语义。
- 用真实模型写单元测试；成本、延迟和随机性都会掩盖合同错误。

## 检查点

1. `RunDeps` 和 `AttemptOutput` 分别约束哪一侧？
2. 模型在哪里真正收到 `goal` 和 `checks`？
3. 为什么 Agent 可以复用，而 `RunDeps` 必须每次新建？

完成后再核对[参考答案](reference-answers.md#第-3-课)。

下一课：[Capability 与双层预算](04-capability-and-budgets.md)。
