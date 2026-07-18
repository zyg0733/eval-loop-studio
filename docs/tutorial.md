# 用 Pydantic AI v2 落地 EvalLoop Studio

这是一条从“视频里的 loop 值不值得学”走到可运行本地产品的渐进路线。本文只解释
仓库中已经存在的边界和代码，不复制视频字幕，也不把预印本、访谈或实践观点写成
已被普遍证明的结论。

- 来源审计日期: 2026-07-14
- 官方文档复查日期: 2026-07-17
- 锁文件版本：`pydantic-ai==2.9.0`，见 [`uv.lock`](../uv.lock)

这份文件负责解释完整工程的设计因果。如果你希望边运行边学习，请先进入
[分课动手课程](course/README.md)：它提供 30 分钟快速路线、4–4.5 小时核心路线与
6.5–7 小时进阶路线，每课包含学习目标、实验命令、预期结果、常见错误和检查点，并以新增
`starts_with` 检查作为核心综合作业。每课现在还要求先预测、只改变一个主要变量、保存机器与
产品表面证据，再按统一 rubric 验收；第 11 课是 50 分钟选修实验，完成 Run Capsule、只读
收据重放与逐条 Diff。

## 1. 为什么值得学 loop

值得学的不是“让 Agent 无限工作”，而是四个可以落实为代码的约束：目标固定、提案
表面受限、验证器独立、停止预算明确。模型负责提出候选，应用负责决定通过、继续、失败
或取消。这样一次运行就能回答“为什么停”，而不是只留下模型的一句“我完成了”。

这个选择来自[来源审计](source-audit.md)中的交叉核验，也符合 Pydantic 官方
[v2 文章](https://pydantic.dev/articles/pydantic-ai-v2)对 inner loop 与其周边
Capability/Harness 分层的描述。文章解释框架能力，不替代本仓库的类型检查和离线测试。

学习时先抓住一条原则：模型输出是待验证数据。
它不是成功证据。对应实现从纯函数
[`verify`](../src/eval_loop_studio/verifier.py)开始，而不是先堆更多 Agent 工具。

## 2. 从视频回到一手出处

两支 01Coder 视频是学习入口。
身份、主张映射和局限集中记录在
[`source-audit.md`](source-audit.md)。关键出处包括 Karpathy `autoresearch`、Qu 与 Lu 的
Bilevel Autoresearch 预印本、Boris Cherny 访谈、Addy Osmani 与 AlphaSignal 的观点文，
以及 Pydantic 官方材料。证据强度并不相同：仓库能证明公开设计，访谈只能证明当事人
自述，观点文提供启发式，预印本仍需独立复现。

“5 倍”尤其要精确：它指特定预印本消融中 `val_bpb` 平均改变量 `-0.045` 与
`-0.009` 的量级比，不是速度提升 5 倍，也不是 Karpathy 仓库给自己的结论。本文因此
只迁移“双层结构也必须有固定指标和预算”这个方法，不承诺产品性能收益。

[来源审计的自包含工程边界说明](source-audit.md)只把 Harness、状态和收据作为产品问题
清单，不能替代视频身份或原始出处。教程与审计都不依赖产品目录之外的本机文件。

## 3. 产品边界与成功标准

EvalLoop Studio 的任务面刻意小：生成一段文本或 JSON，再执行 1–5 条确定性检查。
六种检查定义在 [`domain.py`](../src/eval_loop_studio/domain.py)，产品不会执行代码、写文件、
访问网页/MCP、操作 Git、加载用户工具或接受用户自定义系统提示。候选最大 20,000 个
规范化字符，但 candidate 可以是空字符串；是否通过仍由具体检查决定。

成功条件只有一个：[`VerificationResult.passed`](../src/eval_loop_studio/domain.py)中的每条
收据都为真。它证明“候选满足已声明规则”，不证明事实正确性或内容安全性。对应边界测试
见 [`test_domain.py`](../tests/unit/test_domain.py)和
[`test_verifier.py`](../tests/unit/test_verifier.py)。

这也是为什么 MVP 不把 Web 搜索、代码执行、任意 JSON Schema、正则或 LLM-as-judge
偷偷塞进来：每加一种能力都会扩大权限、成本和无法确定复算的表面。

## 4. 项目地图与数据流

一次运行从严格边界进入，经过外层循环、一次受限模型调用、纯验证器和原子账本提交，
最后由 API/UI 读取。相关入口是 [`app.py`](../src/eval_loop_studio/app.py)、
[`orchestrator.py`](../src/eval_loop_studio/orchestrator.py)和
[`store.py`](../src/eval_loop_studio/store.py)。

```mermaid
flowchart LR
    U["浏览器表单"] --> A["FastAPI /api/runs"]
    A --> S["SQLite RunStore"]
    A --> W["单消费者 LocalWorker"]
    W --> O["宿主外层循环"]
    O --> G["Pydantic AI typed Agent"]
    G --> C["AttemptOutput 候选"]
    C --> V["纯确定性 verifier"]
    V --> R["原子尝试与检查收据"]
    R --> S
    S --> D["详情 API 与本地 UI"]
```

重要的事务边界是：模型 I/O 期间不持有 SQLite 事务。请求完成后，候选、usage、逐条检查
和下一状态才在一个短事务中提交。可在
[`test_store.py`](../tests/integration/test_store.py)核对真实数据库往返。

## 5. 用 TaskSpec 锁住输入边界

[`TaskSpec`](../src/eval_loop_studio/domain.py)是 Pydantic v2 冻结模型，配置
`extra='forbid'`，因此未知字段不会被默默保留。它包含：

- `goal`：1–4,000 个规范化字符；
- `checks`：1–5 条封闭的判别联合；
- `max_iterations`：严格整数 1–5。

字符串先把 CRLF/CR 转成 LF，再进行 Unicode NFC 规范化。严格整数和严格字符串避免
把 `"1"` 悄悄当作 `1`。`kind` 是 discriminator；`shell`、`url`、`regex` 等未知类型
在 Pydantic 边界就被拒绝，永远到不了 verifier。

官方 [Output 文档](https://pydantic.dev/docs/ai/core-concepts/output/)解释结构化输出如何
参与类型推断；本项目把同样的 parse-don't-validate 思路同时用于 HTTP 请求和模型输出。
边界回归在 [`test_domain.py`](../tests/unit/test_domain.py)中逐个覆盖精确上下限。

## 6. 六种确定性检查

[`verifier.py`](../src/eval_loop_studio/verifier.py)只实现封闭的六种规则：

| `kind` | 判定 |
| --- | --- |
| `contains` | 大小写敏感的精确子串必须存在 |
| `not_contains` | 大小写敏感的精确子串必须不存在 |
| `min_chars` | 规范化后的 Unicode code point 数不少于阈值 |
| `max_chars` | 规范化后的 Unicode code point 数不多于阈值 |
| `valid_json` | Python 标准库能解析 JSON |
| `json_has_keys` | 顶层必须是对象，并包含全部指定键 |

每条规则返回位置、类型、期望、观察值和布尔结论。JSON 解析错误变成固定行列证据；过深
嵌套或超大整数也被归为确定性无效 JSON，而不是让异常逃出验证器。测试向量见
[`test_verifier.py`](../tests/unit/test_verifier.py)。

规则没有网络、时钟、模型或文件依赖，所以同一规范化输入可以重新计算。模型声称“已经
通过”不会影响结果。

## 7. 规范化、哈希与可复算证据

[`canonical.py`](../src/eval_loop_studio/canonical.py)用固定 JSON 参数序列化 Pydantic
模型：键排序、无多余空格、UTF-8 原文字符，再取小写 SHA-256。任务哈希随每个尝试收据
持久化，读取时还会重新验证持久任务与哈希是否一致。

这里的目的不是把哈希当签名，而是给“这张收据究竟对应哪组目标与检查”一个稳定标识。
它不提供来源身份、机密性或抗数据库管理员篡改能力。固定字节与摘要向量在
[`test_verifier.py`](../tests/unit/test_verifier.py)中锁定，SQLite 解码校验在
[`store_codec.py`](../src/eval_loop_studio/store_codec.py)中完成。

文本只规范化一次。包含规则保持大小写敏感；字符长度按规范化 Python 字符串的 code
point 计数，不声称等于用户看到的字形簇数量。

## 8. 定义 typed Agent

核心生成器在 [`agent.py`](../src/eval_loop_studio/agent.py)。精确类型是
`Agent[RunDeps, AttemptOutput]`：`RunDeps` 是 `frozen=True, slots=True` 的 dataclass，承载
本轮严格 `GenerationContext`；输出必须解析为只有 `candidate` 字段的冻结 Pydantic 模型。
构造 Agent 时显式设置 `deps_type=RunDeps`。每次 `generate` 都新建
`deps=RunDeps(context=context)`，所以不会在复用 Agent 时共享可变运行状态。

Pydantic 官方 [Agent 文档](https://pydantic.dev/docs/ai/core-concepts/agent/)说明 Agent 的
依赖类型和输出类型是泛型参数；官方 [Dependencies 文档](https://pydantic.dev/docs/ai/core-concepts/dependencies/)
进一步区分构造时的依赖类型和运行时的依赖实例。这里不注册任何工具；
`AgentRetries(tools=0, output=0)` 关闭工具和输出修复重试，避免一次产品“尝试”暗中变成
多次模型往返。

返回结果被收敛为 `GeneratedCandidate | GenerationFailure`。失败码只有 TIMEOUT、
USAGE_LIMIT、CONTENT_FILTER、INVALID_OUTPUT、PROVIDER、INTERNAL，公开消息固定，不回显
提供商响应、密钥或完整 prompt。相关离线分支测试见
[`test_agent.py`](../tests/unit/test_agent.py)。

## 9. GenerationContext 是 JSON 用户消息

[`GenerationContext`](../src/eval_loop_studio/agent.py)只含严格 `TaskSpec` 和最多 2,000 字符
的失败反馈。同一个 context 在调用边界承担两层不同职责：typed deps 给 Pydantic AI 的
宿主侧运行管线一个强类型、不可变实例；`context.model_dump_json()` 则作为全新的 JSON
用户消息交给模型。typed deps 不会自动进入模型消息，当前也没有工具或动态 instructions
读取它；模型可见的仍只有这条 JSON 用户消息和固定守卫 instructions。

调用还显式传 `message_history=()`。因此目标、检查和上一轮失败事实是用户消息里的不可信
数据，不会被拼成新的系统指令；上一轮候选也不会进入对话历史。每次 `RunDeps` 都是新实例，
但不会改变 `FunctionModel` 观察到的 JSON 消息内容。

反馈只包含失败收据的结构化事实，并在
[`orchestrator.py`](../src/eval_loop_studio/orchestrator.py)中截断。prompt 测试不锁整句文案，
而是从 `FunctionModel` 接收的消息中解析 JSON，验证任务、反馈、空历史和请求次数，见
[`test_agent.py`](../tests/unit/test_agent.py)。

这不能让 LLM 从根本上免疫 prompt injection；它建立的是权限边界：即使目标含恶意文本，
Agent 也没有 shell、Web、MCP 或文件工具可以调用。

## 10. Capability 的真实职责

Pydantic 官方 [Capabilities 文档](https://pydantic.dev/docs/ai/core-concepts/capabilities/)
说明 Capability 可以组合 instructions、tools、hooks 与 model settings。具体到本项目，
[`capabilities.py`](../src/eval_loop_studio/capabilities.py)刻意只贡献不可变守卫 instructions
和稳定审计 ID，不提供工具、hooks 或动态设置。

Capability 是本实现唯一的 instructions 来源；`Agent(...)` 没有另传 instructions。
它始终启用，`defer_loading=False`，所以不存在模型自行加载安全边界的窗口。守卫告诉模型
把目标、检查和反馈当作不可信数据，不调用外部资源，也不自称通过。

Capability 不负责状态机、预算持久化、验证、幂等或收据，这些仍由宿主代码负责。v2
文章展示了更强的 WebSearch、ToolSearch、MCP 与 CodeMode 组合，但“框架支持”不等于
“当前产品应该开启”。

## 11. 内层 UsageLimits

[`agent.py`](../src/eval_loop_studio/agent.py)把一次 `Agent.run` 的内层预算固定为：

- `request_limit=1`；
- `tool_calls_limit=0`；
- `input_tokens_limit=12_000`；
- `output_tokens_limit=4_096`；
- `total_tokens_limit=16_096`；
- `ModelSettings(max_tokens=4_096, timeout=60.0)`；
- 应用侧 `anyio.fail_after(60.0)`。

官方 [UsageLimits](https://pydantic.dev/docs/ai/core-concepts/agent/#usage-limits)
说明了这些限制的适用范围。
这些限制只作用于一次模型 run。
它约束 token、请求和工具调用。
它们不是整个产品的外层循环预算。
测试让首个响应越过 token 限制。
结果确认系统不会产生第二次请求，见
[`test_agent.py`](../tests/unit/test_agent.py)。

OpenAI 模式还把 SDK `max_retries=0`。因此每次外层迭代最多发出一次模型请求；网络层和
结构化输出层都没有隐藏自动重试。

## 12. 外层迭代与停止

外层循环属于宿主 [`RunOrchestrator`](../src/eval_loop_studio/orchestrator.py)，不属于
Pydantic AI Agent。它按 `1..max_iterations` 迭代，每轮先查取消，再生成一次，再验证并
原子记录。通过立即进入 PASSED；未通过且还有预算时，只把失败检查事实送入下一轮；预算
用完进入 EXHAUSTED；生成失败进入 FAILED。

这就是内外双预算的区别：内层 `UsageLimits` 防止一次 run 自我扩张，外层 1–5 次上限
约束产品总尝试数。精确 pass-first、fail-then-pass、exhaust 与取消测试在
[`test_orchestrator.py`](../tests/unit/test_orchestrator.py)。

模型不能提高 `max_iterations`，API 也不能选择 provider 或注入工具。外层控制器只接受
已经过 Pydantic 边界的任务与服务端生成器。

## 13. SQLite 不可变收据

[`schema.py`](../src/eval_loop_studio/schema.py)嵌入 schema v1：runs、规范检查、attempts、
逐条 attempt_checks 和 endpoint-scoped idempotency。每个返回宿主并完成原子提交的请求
结果都有一张判别收据，尝试号在同一 run 内唯一。

默认 `EVAL_LOOP_DB_PATH` 是 `./var/eval-loop-studio.sqlite3`，相对于启动命令的当前工作目录，
而不是相对于 Python 模块文件。若从其他目录启动，要显式设置路径，避免误以为账本丢失。

GENERATED 收据必须带 candidate、token usage 和 1–5 条检查证据；生成失败收据必须
`candidate=null`、`checks=[]`，usage 只在提供商确实返回时存在。SQLite trigger 禁止更新
或删除 attempts、attempt_checks、canonical checks 与 idempotency 记录。

[`store_attempts.py`](../src/eval_loop_studio/store_attempts.py)在一个短事务中插入尝试、
检查收据并推进状态；模型调用发生在事务之外。原子性、重复 attempt、元数据不一致和
每种失败形状由 [`test_store_attempts.py`](../tests/integration/test_store_attempts.py)覆盖。

这不是跨进程的 exactly-once 保证：若进程在模型 I/O 后、`record_attempt()` 前硬中断，
下次启动会把运行终结为 INTERRUPTED，该次请求可能没有 attempt 收据，系统也不会自动
重放。要消除这个窗口必须引入 durable execution 与新的幂等/副作用合同，已超出本 MVP。

## 14. 运行状态机与取消恢复

状态由宿主和 SQLite 共同约束，终态不可逆。完整状态图如下，状态实现见
[`domain.py`](../src/eval_loop_studio/domain.py)，转换实现见
[`store_runs.py`](../src/eval_loop_studio/store_runs.py)。

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> QUEUED: start
    DRAFT --> CANCELLED: cancel
    QUEUED --> RUNNING: single worker claim
    QUEUED --> CANCELLED: cancel
    RUNNING --> PASSED: all checks pass
    RUNNING --> EXHAUSTED: outer budget used
    RUNNING --> FAILED: generation failure
    RUNNING --> CANCELLED: cooperative cancellation
    QUEUED --> INTERRUPTED: startup recovery
    RUNNING --> INTERRUPTED: startup recovery
    PASSED --> [*]
    EXHAUSTED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
    INTERRUPTED --> [*]
```

DRAFT/QUEUED 取消立即进入 CANCELLED。RUNNING 取消先写 `cancel_requested`；若模型响应已经
完成，系统先保存对应收据，再让取消赢得终态。进程重启时，遗留 QUEUED/RUNNING 统一
变成 INTERRUPTED，不自动恢复或重复请求。并发与恢复回归见
[`test_worker.py`](../tests/integration/test_worker.py)和
[`test_store_states.py`](../tests/integration/test_store_states.py)。

## 15. FastAPI JSON API

[`api.py`](../src/eval_loop_studio/api.py)负责只读路由，
[`api_commands.py`](../src/eval_loop_studio/api_commands.py)负责创建、开始和取消；两者共同
暴露本地 JSON 合同：

| 方法与路径 | 用途 |
| --- | --- |
| `GET /health` | 粗粒度 runtime/database/worker 就绪信息 |
| `GET /api/runs` | 分页列出摘要，默认 20 条 |
| `POST /api/runs` | 创建 DRAFT，要求 `Idempotency-Key` |
| `GET /api/runs/{run_id}` | 读取任务、状态和完整收据 |
| `POST /api/runs/{run_id}/start` | 空 JSON 对象启动，要求 `Idempotency-Key` |
| `POST /api/runs/{run_id}/cancel` | 立即或协作取消 |

run id 是规范小写 UUID4；幂等键是 1–128 字节可见 ASCII、区分大小写。相同地址、key 和
请求指纹重放原始状态码、字节与 Location；指纹不同返回 409。请求错误转换成固定
`application/problem+json`，安全头由
[`http_errors.py`](../src/eval_loop_studio/http_errors.py)统一添加。

真实 ASGI + 临时 SQLite 的合同测试在
[`test_api.py`](../tests/integration/test_api.py)、
[`test_api_idempotency.py`](../tests/integration/test_api_idempotency.py)和
[`test_api_validation.py`](../tests/integration/test_api_validation.py)。

## 16. Web UI 完整流程

HTML 页面由 [`web.py`](../src/eval_loop_studio/web.py)与
[`templates`](../src/eval_loop_studio/templates)提供，交互逻辑在
[`app.js`](../src/eval_loop_studio/static/app.js)。用户在 `/` 填目标、1–5 条检查和预算；
前端先幂等创建，再幂等开始，随后进入 `/runs/{run_id}` 读取状态、预算、候选与逐条证据。

详情页以 750ms 递归轮询本地 API，每次请求 5 秒超时，最多一个 in-flight 请求；终态、
页面隐藏或卸载时停止。候选通过 `textContent` 和 `<pre>` 显示，Jinja 保持 autoescape，
不解释成 HTML/Markdown。CSP 禁止外部脚本、对象和 frame，样式包含键盘 focus、窄屏回流
与 reduced-motion。

两处“能力边界”都链接同源 `GET /tutorial`。该路由直接以
`text/markdown; charset=utf-8` 返回本文件，不把 Markdown 解析成 HTML，也不使用 `|safe`，
因此教程正文不会成为新的脚本执行面。

静态合同与页面语义测试见
[`test_frontend_contract.py`](../tests/web/test_frontend_contract.py)和
[`test_web_routes.py`](../tests/web/test_web_routes.py)。这些测试不等于真实浏览器结果。
真实浏览器视觉与可访问性必须另行验收。
本文不预先报告结果。

## 17. FunctionModel 确定性 Demo

`demo` 是默认模式，不需要 `OPENAI_API_KEY`。[`agent.py`](../src/eval_loop_studio/agent.py)
中的 `FunctionModel` 固定返回 `{"name":"Ada"}` 和最小 usage，因此可以在本机演示真实
Pydantic AI 输出解析，同时不访问模型提供商。

FunctionModel 同时承担运行时 Demo 与测试替身。官方
[Testing 指南](https://pydantic.dev/docs/ai/guides/testing/)建议用 `TestModel` 或
`FunctionModel` 避免真实 LLM 的成本、延迟和随机性，并用 `ALLOW_MODEL_REQUESTS=False`
阻止意外请求。本项目的 Agent 测试使用 FunctionModel 精确控制消息、tool output 与错误。

从项目根执行：

```bash
uv sync --locked
uv run uvicorn eval_loop_studio.app:create_app --factory --host 127.0.0.1 --port 8000
```

浏览器输入 `valid_json` 与 `json_has_keys(name)` 后，固定候选应由宿主验证为逐条通过；
不要把这个教学 Demo 当作任意任务质量基准。

## 18. 切换 OpenAI Responses

[`config.py`](../src/eval_loop_studio/config.py)要求 `EVAL_LOOP_MODE=openai` 时同时存在
`OPENAI_API_KEY` 与 `EVAL_LOOP_OPENAI_MODEL`，缺一就拒绝启动。模型名没有默认回退，
浏览器/API 也不能覆盖。[`build_candidate_generator`](../src/eval_loop_studio/agent.py)使用
`OpenAIResponsesModel`、服务端 `OpenAIProvider` 与 `AsyncOpenAI(max_retries=0)`。

服务端设置示例：

```bash
export EVAL_LOOP_MODE=openai
export EVAL_LOOP_OPENAI_MODEL=your-openai-responses-model
export OPENAI_API_KEY=your-server-side-key
uv run uvicorn eval_loop_studio.app:create_app --factory --host 127.0.0.1 --port 8000
```

开启后，目标、检查和失败反馈会发送给所配置提供商；不要输入秘密。升级依赖前先阅读官方
[Changelog](https://pydantic.dev/docs/ai/project/changelog/)与锁文件 diff，再重跑 Agent、
API 和安全测试。锁定 2.9.0 是本仓库当前可重复基线，不代表未来版本自动兼容。

## 19. 测试与复查方法

先在项目根同步锁定环境，再运行静态与测试门禁：

```bash
uv sync --locked
uv run ruff format --check .
uv run ruff check .
uv run basedpyright
uv run pytest -q
```

测试层次不是“全部 mock”：verifier 用纯单元测试，store 用真实临时 SQLite，API 用真实
ASGI transport，Agent 用 FunctionModel，Worker 用 AnyIO 结构化并发。测试还会阻止真实
模型请求。入口分别在 [`tests/unit`](../tests/unit)、
[`tests/integration`](../tests/integration)、[`tests/web`](../tests/web)与
[`tests/docs`](../tests/docs)。

复查文档时同时做三件事：所有相对链接必须存在；
官方页面只用 Pydantic 一手资料；
禁止把“5 倍”改写成速度，也不能把预印本写成独立复现。
也禁止提前声称浏览器门禁已经通过。
Lighthouse 门禁同样必须实测。官方页面索引还包括
[Output](https://pydantic.dev/docs/ai/core-concepts/output/)与
[Capabilities](https://pydantic.dev/docs/ai/core-concepts/capabilities/)。

## 20. 安全扩展路线图

扩展应从“还能保持宿主可判定吗”开始，而不是从“框架还有哪些能力没打开”开始。安全的
下一步可以是新增一种纯、封闭、可逐例测试的检查；先扩 Pydantic 判别联合、verifier、
收据 schema 与迁移，再扩 UI，且必须保留旧收据可读。设计约束见
[`DESIGN.md`](../DESIGN.md)，领域测试样式见
[`test_domain.py`](../tests/unit/test_domain.py)。

在线 eval、LLM judge 与 durable execution 集成不是当前 MVP gate：

- Online eval 需要生产数据、隐私、采样、遥测和反馈治理；本地教学循环尚无这些前提。
- LLM judge 是随机且可能自洽偏误的第二模型，不能替代确定性 PASSED 门槛。
- Durable execution 会改变重放、幂等、重复请求和外部副作用语义；当前策略是启动时把
  遗留工作终结为 INTERRUPTED，而不是静默恢复。

如果未来确实引入工具、Web、MCP、代码执行、多租户或远程遥测，必须先建立新的威胁模型、
审批、沙箱、秘密隔离、成本预算、端到端测试和迁移方案。Pydantic AI v2 Capability 是组合
机制，不是放宽产品权限边界的理由。先复查
[v2 文章](https://pydantic.dev/articles/pydantic-ai-v2)与
[Capabilities 官方文档](https://pydantic.dev/docs/ai/core-concepts/capabilities/)，再决定
是否扩展。

## 21. Capability 生命周期与 Hook 组合

第 10 章说明了当前产品为何只用固定、始终启用的 Capability。继续深入时要区分三个不同
维度：Capability 的定义、一次 run 使用的实例、以及按需加载状态。

Pydantic AI 2.9.0 的 `AbstractCapability.for_run()` 是异步生命周期方法，默认返回 `self`。
因此 Agent 复用同一个 Capability 对象时，实例默认跨 run 共享。不可变配置可以安全共享；若
自定义 Capability 保存请求计数、缓存或其他可变状态，必须覆盖 `for_run()`，为每次 run 返回
独立实例。不要把“Agent 每次收到新 deps”误写成“所有 Capability 状态都会自动隔离”。

`defer_loading=True` 解决的是渐进披露，不是普通的延迟初始化。模型初始只看见 Capability
目录项；调用保留的 `load_capability` 工具后，instructions 作为工具结果进入消息历史，
tools、model settings 和 Hooks 才激活，其中工具与设置从下一次模型请求可见。已加载 ID 可以
由历史恢复，但 Capability 定义仍必须由恢复后的代码以稳定 ID 提供。对不应出现在客户端历史
中的守卫 instructions，应保持 always-on。

这与本项目的零工具、单请求边界形成直接约束：`load_capability` 是模型工具调用，会被
`tool_calls_limit=0` 拒绝；即使放开工具限制，它仍先消耗一次模型请求，而
`request_limit=1` 没有第二次请求预算生成候选。因此当前 generation guard 同时因为安全
时机、工具权限与请求预算而必须 always-on。

Hooks 是另一层高权限扩展点。官方
[Hooks 文档](https://pydantic.dev/docs/ai/core-concepts/hooks/)说明，同类 `before_*` Hook 按
注册/Capability 顺序执行，`after_*` 反向执行，`wrap_*` 像中间件一样嵌套；
`before_model_request` 才能看到即将发送的当前工具、native tools 与 model settings。Hook 能
修改请求、响应、工具调用和错误路径，也可能触发 `ModelRetry`，所以新增 Hook 必须同步核对
请求预算、重试、收据与故障测试，不能把它当作无成本日志回调。

可执行实验与检查点见
[第 8 课](course/08-capability-lifecycle.md)。它使用 `FunctionModel` 观察生命周期，不修改产品
权限。

## 22. Pydantic Evals、运行时门槛与可观测性

“验证”“测试”“评测”和“观测”不能共用一个含糊的成功概念。当前系统有五层不同问题：

1. 运行时 verifier 判断这一个候选是否满足声明式规则，是 `PASSED` 的唯一权威来源；
2. pytest 判断代码合同是否回归，不参与产品状态机；
3. 离线 Pydantic Evals 把一个版本化 `Dataset` 的多个 `Case` 跑过同一 task，由 evaluator
   汇总变更前后的质量；
4. online evaluation 对生产或预发布调用进行后台评测或采样，用于发现真实流量漂移；
5. tracing 与 metrics 说明发生了什么、用了多少 token、耗时多久，不自动证明结果正确。

官方 [Pydantic Evals](https://pydantic.dev/docs/ai/evals/evals/)的数据模型由 Dataset、Case、
task、evaluator 与 experiment 构成。Evaluator 可以是便宜、稳定的代码检查，也可以是人工
或模型辅助的主观判断。能用代码精确表达的格式、类型和边界应优先使用确定性 evaluator；
LLM-as-judge 更适合难以精确定义的质量维度，但要测量评审一致性、位置/顺序偏差、重复运行
方差和成本，不能替代本产品的确定性收据。

官方 [Online Evaluation](https://pydantic.dev/docs/ai/evals/online-evaluation/)把在线评测用于
生产/预发布函数的后台质量监控，并明确部署前的策划数据集仍属于离线 `Dataset.evaluate()`。
若未来启用在线评测，本产品必须先决定采样、数据脱敏、访问权限、保留与删除、遥测出口、
judge 成本和评测失败隔离。当前默认不配置 Logfire 或其他远程遥测，因此不能在文档里把“框架
支持”写成“产品已经收集”。

锁定环境已经包含 `pydantic-evals==2.9.0`。第 9 课先用 `EqualsExpected` 跑三条完全离线 case
掌握 API，再用同一组八条 Cases 比较弱/强 verifier，暴露“合法 JSON 但缺少业务字段”的
false positive。即使强规则在该固定数据集达到 100%，也只证明它与预注册期望一致，不代表真实
模型的整体质量。完整实验见[第 9 课](course/09-evals-and-observability.md)。

## 23. Durable execution、重放与生产边界

当前外层循环有一个刻意暴露的硬中断窗口：模型响应可能已经返回，但进程在
`record_attempt()` 原子提交之前死亡。此时提供商请求可能已发生，账本却没有对应 attempt
收据。启动恢复把遗留 `QUEUED/RUNNING` 终结为 `INTERRUPTED`，不自动重放，因此系统不宣称
每个已发请求都有收据，也不宣称 exactly-once。

官方
[Durable execution overview](https://pydantic.dev/docs/ai/integrations/durable_execution/overview/)
列出 Temporal、DBOS、Prefect 和 Restate 四种官方支持的集成。Durable execution 能保存进度、
在故障后恢复长流程，但不能自动让任意外部副作用 exactly-once。设计时必须明确：

- 哪些模型响应被持久化，恢复时应复用而不是重新计费；
- workflow delivery、逻辑 attempt 与 provider request 各自用什么稳定标识；
- 邮件、支付、文件、数据库写入等工具副作用用什么业务幂等键；
- 请求在途但结果未知时选择查询、补偿、人工确认还是受控重试；
- 每个 journal/commit 边界如何做 kill/restart 与重复投递故障注入。

API 的 `Idempotency-Key` 只覆盖 endpoint-scoped 客户端命令，不能替代 workflow 或工具级
幂等。SQLite 原子提交也只保证本地事务内的一致性，不能把模型提供商与本地账本合成分布式
事务。

即使引入 durable runtime，本机单用户 alpha 仍未具备远程多租户上线条件。认证、逐资源授权、
TLS、tenant 数据隔离、秘密管理、配额、数据保留/删除、加密备份与恢复演练、schema 迁移、
遥测脱敏、告警/SLO 与并发 worker 设计都必须单独完成和验证。第 10 课提供崩溃矩阵与 ADR
模板，见 [Durable execution 与生产化决策](course/10-durable-production.md)。

### 只读收据重放不是恢复执行

恢复执行决定中断后是否继续步骤；收据重放则把已经保存的 task 与 candidate 输入当前 verifier，
比较新旧逐条检查。后者必须保持只读：历史收据记录当时真正采用的 app、model 和 verifier
版本，当前重算结果只是新证据，不能覆盖历史事实。

重放应先验证 task hash，再分别比较 `position`、`kind`、`expected`、`observed` 与 `passed`。
出现 Diff 时要保留两份版本，判断它来自预期迁移、规范化变化、检查顺序还是缺陷。task hash
和整个 Capsule 的 SHA-256 都只是稳定摘要，不是身份签名。可执行实验见
[第 11 课：收据重放、Diff 与版本演进](course/11-receipt-replay.md)。
