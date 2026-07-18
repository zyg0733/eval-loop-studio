# EvalLoop Studio 动手课程

这套课程把[原理教程](../tutorial.md)改造成可以逐课执行的学习路径。你会先在默认、离线的
`FunctionModel` 模式中观察一次完整运行，再沿着 Pydantic v2 输入边界、Pydantic AI typed
Agent、Capability、双层预算、确定性验证器和 SQLite 收据读到产品表面。课程使用仓库里已经
验证过的真实代码，不另造一套与产品脱节的玩具实现。进阶路线再进入 Capability 生命周期、
Hooks、Pydantic Evals、durable execution 与生产化决策，但不会擅自扩大产品权限。选修实验
继续完成收据导出、只读重放与 Diff，把审计和版本演进落到可复现证据。

每课统一采用“先预测、再实验、看证据、只改一个变量、解释边界、完成验收”的节奏。使用
[实验记录模板](lab-notebook-template.md)保存预测与证据，按[课程评分标准](rubrics.md)验收；
独立回答检查点后，再查看[参考答案](reference-answers.md)。

## 前置条件

- Python 3.13；
- [uv](https://docs.astral.sh/uv/)；
- 能阅读基础 Python 类型标注；
- 知道 JSON、HTTP 请求和 SQLite 的基本概念；
- 一个终端和浏览器。

默认路线无需 `OPENAI_API_KEY`，也不会请求真实模型。只有你主动完成第 6 课的可选 OpenAI
步骤时，任务数据才会发送给提供商。无论使用哪种模式，都不要输入秘密、个人信息或受监管数据。

## 30 分钟快速路线

适合先确认这套方法是否值得继续学：

1. 用 [第 0 课](00-prepare.md)准备锁定环境，约 5 分钟；
2. 用 [第 1 课](01-first-receipt.md)跑出第一张验证收据，约 15 分钟；
3. 阅读 [第 4 课](04-capability-and-budgets.md)的内外预算图和检查点，约 10 分钟。

完成后，你应该能解释一句话：模型只提出候选，宿主验证器决定是否通过，预算决定何时停止。

## 4–4.5 小时核心路线

按顺序完成第 0–7 课，课时相加为 235–265 分钟。每课都有学习目标、动手实验、预期结果、
常见错误和检查点。遇到阻塞先查[排错手册](troubleshooting.md)，术语不熟时查
[术语表](glossary.md)。

## 6.5–7 小时进阶路线

先完成核心路线，再学习第 8–10 课；总计 385–415 分钟。进阶课不是把 Web、MCP 或代码执行
接入产品，而是通过离线实验和架构决策掌握三个容易被混淆的边界：Capability 的生命周期与
Hook 组合、运行时 verifier 与 Evals/可观测性的分层、durable 恢复与外部副作用幂等。

## 7.25–7.75 小时完整实验路线

完成核心和进阶路线后，再学习[第 11 课](11-receipt-replay.md)，总计 435–465 分钟。你会导出
一个 Run Capsule，验证 task hash，用当前 verifier 重放原 candidate，并解释为什么重放结果
不能覆盖历史收据。

## 课程地图

| 课次 | 产出 | 预计用时 |
| --- | --- | ---: |
| [00 准备环境](00-prepare.md) | 可重复的锁定环境与文档基线 | 10 分钟 |
| [01 第一张收据](01-first-receipt.md) | 浏览器中可观察的 `PASSED` 运行 | 20 分钟 |
| [02 TaskSpec 与 verifier](02-task-and-verifier.md) | 可复算的确定性检查结果 | 30 分钟 |
| [03 typed Agent](03-typed-agent.md) | 理解 deps、JSON 消息和结构化输出 | 35 分钟 |
| [04 Capability 与双层预算](04-capability-and-budgets.md) | 一次请求与总迭代的独立边界 | 30 分钟 |
| [05 外层循环与账本](05-outer-loop-and-ledger.md) | 状态转换与 SQLite 尝试收据 | 35 分钟 |
| [06 API 与 UI](06-api-and-ui.md) | 从 HTTP 到页面的完整产品路径 | 30 分钟 |
| [07 综合作业](07-capstone.md) | 安全设计第七种确定性检查 | 45–75 分钟 |
| [08 Capability 生命周期](08-capability-lifecycle.md) | Hooks、按需加载与 per-run 隔离 | 45 分钟 |
| [09 Evals 与可观测性](09-evals-and-observability.md) | 离线数据集、在线评测与门槛分层 | 45 分钟 |
| [10 Durable 与生产化](10-durable-production.md) | 崩溃窗口、重放、幂等与上线阻断项 | 60 分钟 |
| [11 收据重放与 Diff](11-receipt-replay.md) | Run Capsule、只读重放与版本差异 | 50 分钟 |

原始视频主张与出处不在课程里重复展开，统一以[来源审计](../source-audit.md)为准。Pydantic AI
v2 的框架背景以[官方文章](https://pydantic.dev/articles/pydantic-ai-v2)以及官方
[Capabilities](https://pydantic.dev/docs/ai/core-concepts/capabilities/)、
[Hooks](https://pydantic.dev/docs/ai/core-concepts/hooks/)、
[Pydantic Evals](https://pydantic.dev/docs/ai/evals/evals/)和
[Durable execution](https://pydantic.dev/docs/ai/integrations/durable_execution/overview/)文档
为准；仓库当前锁定 `pydantic-ai==2.9.0`，示例只承诺与这个锁文件基线一致。

## 课程覆盖边界

这是一套“用 Pydantic AI 构建有界评测循环”的纵向课程，不是 Pydantic AI 全量 API 目录。
它会深入当前架构及其相邻的扩展决策，但不会假装已经实现 streaming/event graph、Toolsets、
审批、Web/MCP、multi-agent、Harness 文件系统/Code Mode、在线遥测或某一种 durable runtime。
这些能力会改变消息、权限、成本或恢复合同，应在明确产品需求后以独立功能和威胁模型学习。
这里的进阶标准是：能解释机制、运行受控实验、识别失败模式并写出可测试的扩展决策，而不是
简单打开最多的框架功能。

## 学习产出与反馈

每课应留下三种证据：

1. **机器证据**：命令退出码、API 响应或不可变收据；
2. **产品证据**：浏览器中真实观察到的状态、候选和逐条检查；
3. **解释证据**：判决权在哪里、状态为什么改变、当前结论不能证明什么。

课程不会用“测试全绿”替代产品表面观察，也不会用截图替代可复现命令。遇到中断时，从实验
记录中的版本、唯一变量和最后一条成功命令继续，不需要依赖记忆重建上下文。

## 完成定义

完整学习不是“把页面打开”就结束。你应当能够：

- 从 `TaskSpec` 追到 `AttemptOutput`、verifier、attempt receipt 和终态；
- 解释 `Agent[RunDeps, AttemptOutput]` 中两个类型参数的职责；
- 区分 typed deps 与模型可见的 JSON 用户消息；
- 区分 Pydantic AI 内层 `UsageLimits` 与宿主外层 `max_iterations`；
- 用默认 Demo 复现一张逐条检查收据；
- 说明硬中断窗口、零工具边界和“通过不等于事实正确”的限制；
- 为第七种检查先写失败测试，再列出领域、存储、API 和 UI 的全部改动面。

完成进阶路线后，你还应当能够：

- 解释 always-on 与 deferred Capability 的消息、请求和恢复语义；
- 判断自定义 Capability 何时需要覆盖异步 `for_run()`；
- 画出 verifier、pytest、offline eval、online evaluation 与 tracing 的责任边界；
- 为请求在途、响应后提交前和提交后崩溃分别设计恢复与幂等策略；
- 列出本机单用户 alpha 走向远程多租户之前的上线阻断项。

完成选修重放实验后，你还应当能够：

- 验证 Run Capsule 中的 task hash；
- 用当前 verifier 对历史 candidate 做只读重放并产生逐条 Diff；
- 区分历史收据、重放结果和反事实实验；
- 解释为什么 task hash 与 Capsule SHA-256 都不是数字签名。

完成每课末尾检查点，并运行：

```bash
uv run ruff format --check .
uv run ruff check .
uv run basedpyright
uv run pytest -q
```

这些命令证明当前代码门禁，不替代你在浏览器中观察真实运行。
