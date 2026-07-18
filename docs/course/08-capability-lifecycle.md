# 第 8 课：Capability 生命周期与 Hooks

预计用时：45 分钟。

本课研究 Pydantic AI v2 的扩展机制，但不会把新能力接入 EvalLoop Studio。所有实验使用
`FunctionModel`，不请求真实模型，也不改变产品的零工具边界。

## 学习目标

- 区分始终启用与 `defer_loading=True` 的 Capability；
- 理解 Capability 实例默认跨 run 共享，以及 `AbstractCapability.for_run` 的隔离职责；
- 用 Hooks 观察一次 run 的生命周期与模型请求边界；
- 判断为什么当前产品不适合把安全守卫改成按需加载。

## 本课产出

- 一张 Hook 生命周期事件表；
- 一张 always-on / deferred Capability 对照；
- 一份 per-run 可变状态风险说明；
- 一段说明为何当前 guard 不能 deferred 的三层论证。

## 开始前预测

先预测 `before_run`、`before_model_request` 与 `after_model_request` 的顺序和 `run_step`。再判断
同一个 Capability 实例连续运行两次时，可变字段会不会自动隔离。记录后再执行实验。

## 动手实验

先确认锁定版本的真实 API，而不是凭记忆套用旧版示例：

```bash
uv run python - <<'PY'
import inspect
from pydantic_ai.capabilities import AbstractCapability, Capability, Hooks

print(inspect.signature(Capability))
print(inspect.signature(Hooks))
print(inspect.signature(AbstractCapability.for_run))
print(inspect.iscoroutinefunction(AbstractCapability.for_run))
PY
```

在 2.9.0 中，`for_run` 是异步方法。默认实现返回 `self`，所以同一个 Capability 实例会被
Agent 的多个 run 共用。只有当自定义 Capability 累积可变状态时，才需要覆盖它并返回新实例；
本项目的固定 `Capability` 没有可变运行状态。

接着运行一个离线 Hook 生命周期实验：

```bash
uv run python - <<'PY'
from pydantic_ai import (
    Agent,
    ModelRequestContext,
    ModelResponse,
    RunContext,
    TextPart,
)
from pydantic_ai.capabilities import Hooks
from pydantic_ai.models.function import FunctionModel

hooks = Hooks()
events: list[str] = []

@hooks.on.before_run
def before_run(ctx: RunContext[None]) -> None:
    events.append(f"before_run:{ctx.run_step}")

@hooks.on.before_model_request
def before_model_request(
    ctx: RunContext[None], request_context: ModelRequestContext
) -> ModelRequestContext:
    events.append(f"before_model_request:{ctx.run_step}")
    return request_context

@hooks.on.after_model_request
def after_model_request(
    ctx: RunContext[None],
    *,
    request_context: ModelRequestContext,
    response: ModelResponse,
) -> ModelResponse:
    events.append(f"after_model_request:{ctx.run_step}")
    return response

model = FunctionModel(
    lambda _messages, _info: ModelResponse(parts=[TextPart("ok")])
)
agent = Agent(model, capabilities=[hooks])
print(agent.run_sync("hello").output)
print(events)
PY
```

这个实验只观察边界。真实 Hooks 还可以修改模型请求、工具调用、输出与错误路径，因此它们是
高权限扩展点，不是“加上就更安全”的标签。多个 Hook 组合时，`before_*` 按注册/Capability
顺序执行，`after_*` 反序，`wrap_*` 像中间件一样嵌套；需要读取当前请求工具与设置时，应选择
`before_model_request` 或更晚的模型请求 Hook，而不是过早的 run Hook。

最后比较两种加载方式：

| 维度 | 始终启用 | `defer_loading=True` |
| --- | --- | --- |
| instructions | 从第一次请求起位于服务端系统提示 | 模型加载后以 `load_capability` 工具结果进入历史 |
| tools/settings/hooks | 从一开始生效 | 加载后才激活，工具与设置在下一次模型请求可见 |
| 恢复状态 | 由代码构造决定 | 已加载 ID 由消息历史恢复，定义仍必须存在于代码 |
| 适用场景 | 安全守卫、几乎每轮都需要的能力 | 多工作流中的渐进披露与大工具集 |

阅读官方 [Capabilities](https://pydantic.dev/docs/ai/core-concepts/capabilities/)与
[Hooks](https://pydantic.dev/docs/ai/core-concepts/hooks/)文档，对照
[`capabilities.py`](../../src/eval_loop_studio/capabilities.py)和
[`agent.py`](../../src/eval_loop_studio/agent.py)。当前守卫必须始终启用：若改成按需加载，
instructions 在模型主动加载前不存在；加载本身是模型工具调用，会先撞上本产品的
`tool_calls_limit=0`；即使放开这个限制，`request_limit=1` 也没有第二次请求预算来生成候选。

做一个受控变体：把 Hook 实验中的 `agent.run_sync("hello")` 连续执行两次，但不要新增工具、
重试或外部 I/O。分别记录每次 run 的事件，并回答：事件列表是全局累积，还是框架自动为你清空？
这个结果说明“Hook 闭包状态”和“Agent run 状态”不是同一个生命周期。

## 预期结果

- 运行时显示 `AbstractCapability.for_run` 是异步方法；
- Hook 实验输出 `ok`，事件顺序为 `before_run:0`、`before_model_request:1`、
  `after_model_request:1`；
- 你能解释“Capability 定义在代码，按需加载状态在消息历史”两种状态的区别；
- 你能指出当前安全守卫必须始终启用的三层理由：安全时机、零工具与单请求预算；
- 产品代码与权限均未改变。

## 完成验证

机器证据包括真实 API 签名和两次离线 Hook 事件；解释证据必须区分 Capability 定义、per-run
实例、消息历史里的 loaded ID 和 Hook 闭包状态。按[课程评分标准](rubrics.md)达到等级 3，同时
确认产品代码、数据库和权限没有变化。

## 常见错误

- 在自定义 Capability 上保存计数器，却没有覆盖异步 `for_run()`，造成并发 run 串状态。
- 把 `defer_loading=True` 当成延迟初始化；它改变模型可见历史、工具披露与请求次数。
- 在 `before_run` 读取尚未组装完成的当前工具列表，然后把空集合误判为最终请求状态。
- 用 Hook 偷偷重试，却不把额外请求纳入 `UsageLimits`、产品预算和收据语义。
- 认为 instructions 或 Hook 能替代工具权限、宿主验证器和外部沙箱。

## 检查点

1. 自定义 Capability 何时必须覆盖 `for_run()`，为什么方法是异步的？
2. deferred instructions 为什么可能进入客户端可见的消息历史？
3. 多个 Hook 的 `before_*`、`after_*` 与 `wrap_*` 分别按什么顺序组合？
4. 当前产品若启用 deferred guard，会同时破坏哪三个合同？

完成后再核对[参考答案](reference-answers.md#第-8-课)。

下一课：[Pydantic Evals 与可观测性分层](09-evals-and-observability.md)。
