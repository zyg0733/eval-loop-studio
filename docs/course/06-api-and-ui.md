# 第 6 课：从 API 到 Web UI

预计用时：30 分钟。

## 学习目标

- 通过真实 ASGI 合同和浏览器表面观察同一运行；
- 理解幂等创建、开始、取消与详情读取；
- 知道何时才需要切换到真实 OpenAI Responses 模式。

## 本课产出

- 一张从浏览器动作到 HTTP endpoint、状态转换和 SQLite 结果的路径图；
- 一张 2xx、422、404 与 409 的失败分层表；
- 一次默认 Demo 的浏览器验收记录。

## 开始前预测

先判断下面四种失败是否会调用模型：未知字段导致 422、不存在的 run 导致 404、同一幂等键
配不同请求导致 409、Provider 请求超时。写下发生层次和理由，再运行测试核对。

## 动手实验

先运行真实临时 SQLite 上的 API 合同：

```bash
uv run pytest -q tests/integration/test_api.py
uv run pytest -q tests/integration/test_api_idempotency.py
uv run pytest -q tests/web/test_web_routes.py
```

启动默认服务：

```bash
uv run uvicorn eval_loop_studio.app:create_app --factory --host 127.0.0.1 --port 8000
```

浏览器再次创建第 1 课任务。在开发者工具 Network 面板观察：创建请求、开始请求、详情读取，
以及终态后停止轮询。对应服务端入口是 [`api_commands.py`](../../src/eval_loop_studio/api_commands.py)、
[`api.py`](../../src/eval_loop_studio/api.py)和 [`web.py`](../../src/eval_loop_studio/web.py)。

用 curl 查看只读表面：

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/api/runs
```

再用现有合同测试观察失败路径，不需要手写危险请求：

```bash
uv run pytest -q tests/integration/test_api_validation.py
uv run pytest -q tests/integration/test_api_errors.py
uv run pytest -q tests/integration/test_api_idempotency.py
```

填写失败分层表：

| 结果 | 典型原因 | 模型是否已调用 | 下一步看哪里 |
| --- | --- | --- | --- |
| 422 |  |  |  |
| 404 |  |  |  |
| 409 |  |  |  |
| 终态 `FAILED` |  |  |  |

可选：只有在你明确希望发送真实任务数据时，才按 [README](../../README.md#运行配置)配置
`EVAL_LOOP_MODE=openai`、`EVAL_LOOP_OPENAI_MODEL` 和 `OPENAI_API_KEY`。真实模式使用
`OpenAIResponsesModel` 与 `AsyncOpenAI(max_retries=0)`；浏览器不能覆盖模型名或密钥。

## 预期结果

- 相同 endpoint、幂等键和请求指纹会重放原始响应；同键不同指纹返回冲突；
- 页面候选以文本显示，不作为 HTML 或 Markdown 执行；
- 详情页最多一个轮询请求在途，终态后停止；
- 默认模式仍由 `FunctionModel` 产生固定候选，不需要外部网络；
- 只有显式 OpenAI 模式会把目标、检查和失败反馈发送给提供商。

## 完成验证

机器证据是 API、幂等和 Web 测试全部退出 0；产品证据是在浏览器 Network 面板看到创建、开始、
详情轮询与终态停止；解释证据是能判断四类失败是否到达模型层。按
[课程评分标准](rubrics.md)达到等级 2。

## 常见错误

- 忘记 `Idempotency-Key` 就直接调用命令 API；服务会按合同拒绝请求。
- 把服务绑定到 `0.0.0.0`；alpha 没有认证、TLS 或多用户隔离，只能绑定本机地址。
- 把 API 422 当模型失败；它发生在请求边界，模型尚未被调用。
- 把密钥放进浏览器表单；模型配置只属于服务端环境。

## 检查点

1. 为什么创建和开始是两个状态转换，而不是一个隐式动作？
2. 幂等键保护的是什么，为什么还要比较请求指纹？
3. 默认 Demo 和真实 OpenAI 模式的网络与数据边界有何不同？

完成后再核对[参考答案](reference-answers.md#第-6-课)。

下一课：[综合作业：新增 `starts_with`](07-capstone.md)。
