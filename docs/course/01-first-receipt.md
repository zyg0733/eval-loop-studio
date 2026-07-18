# 第 1 课：跑出第一张验证收据

预计用时：20 分钟。

## 学习目标

- 通过真实 Web 表面完成一次运行；
- 区分模型候选与宿主验证结论；
- 观察默认 `FunctionModel` 如何让课程保持确定性。

## 本课产出

- 一张 `PASSED` 运行的逐条检查收据；
- 一张因为固定 candidate 不满足规则而 `EXHAUSTED` 的收据；
- 一份运行前预测与实际结果对照表。

## 开始前预测

先复制[实验记录模板](lab-notebook-template.md)，填写下面两行，不要启动运行后再修改：

| 场景 | 预测终态 | 预测 attempt 数 | 预测失败检查 |
| --- | --- | ---: | --- |
| 要求有效 JSON 且包含 `name` |  |  |  |
| 要求 candidate 包含 `Grace` |  |  |  |

## 动手实验

在项目根启动本机服务：

```bash
uv sync --locked
uv run uvicorn eval_loop_studio.app:create_app --factory --host 127.0.0.1 --port 8000
```

浏览器打开 [http://127.0.0.1:8000/](http://127.0.0.1:8000/)，输入：

- 目标：`返回一个包含 name 的 JSON 对象`
- 检查 1：`必须是有效 JSON`
- 检查 2：`JSON 必须包含键`，值为 `name`
- 外层尝试预算：`1`

选择“创建并开始”。在详情页找到候选、两条检查收据、尝试次数和终态。另开终端可检查
服务就绪信息：

```bash
curl -s http://127.0.0.1:8000/health
```

默认生成器在 [`agent.py`](../../src/eval_loop_studio/agent.py)中使用 `FunctionModel`，固定候选
是 `{"name":"Ada"}`。页面结论来自 [`verifier.py`](../../src/eval_loop_studio/verifier.py)，
不是候选里的自我声明。

## 预期结果

- 运行终态为 `PASSED`；
- 只有一次模型请求和一次尝试；
- candidate 显示 `{"name":"Ada"}`；
- `valid_json` 与 `json_has_keys` 两条收据分别显示通过；
- 健康接口报告 runtime、database 和 worker 的就绪状态。

再次创建一个要求 candidate 包含 `Grace` 的任务。固定候选不满足它，因此终态应是
`EXHAUSTED`，而不是模型自行宣布成功。

## 完成验证

在两个详情页分别记录 run id、终态、attempt 数量和每条检查的 observed 值。刷新页面后证据
仍应来自 SQLite 账本，而不是只存在于前端内存。按[课程评分标准](rubrics.md)达到等级 2。

## 常见错误

- 端口已被占用：按[排错手册](troubleshooting.md#端口已被占用)更换端口，同时修改浏览器地址。
- 页面一直停在草稿：确认点击的是“创建并开始”，并检查 worker 健康状态。
- 上一次记录仍在：SQLite 是持久账本；新建运行不会覆盖旧运行。
- 把 Demo 当能力基准：固定候选只用于演示 Pydantic AI 输出解析与宿主验证。

## 检查点

不看代码回答：

1. `PASSED` 由模型、Pydantic 解析器还是宿主 verifier 决定？
2. 为什么要求 `Grace` 时会 `EXHAUSTED`？
3. 页面里哪部分是候选，哪部分才是成功证据？

完成后再核对[参考答案](reference-answers.md#第-1-课)。

下一课：[TaskSpec 与确定性 verifier](02-task-and-verifier.md)。
