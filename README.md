# EvalLoop Studio

当前版本是 **0.1.0（alpha）**。

EvalLoop Studio 是一个本机单用户教学产品：模型只提出文本或 JSON 候选，宿主用六种
确定性规则复算结果，并把返回宿主且完成原子提交的请求结果写入 SQLite 收据。默认 Demo
不需要模型密钥；真实 OpenAI Responses 模式必须由服务端显式开启。

这个 alpha 版本没有认证、用户隔离或 TLS，仅供本机单用户学习。服务必须绑定
`127.0.0.1`，禁止直接暴露到公网；需要共享或远程访问时，应先在产品外增加成熟的认证、
授权、TLS 与网络边界。

它不是事实核验器或安全认证器，也不会执行代码、修改文件、访问网页、Git、MCP 或
任意工具。当前 Pydantic AI Agent 是零工具、零隐藏输出修复、零 SDK 自动重试边界，
应用也不启用 Logfire 或其他远程能力，因此默认运行无远程遥测。

## 快速开始

需要 Python 3.13、[Git](https://git-scm.com/) 与 [uv](https://docs.astral.sh/uv/)：

```bash
git clone https://github.com/zyg0733/eval-loop-studio.git
cd eval-loop-studio
uv sync --locked
uv run uvicorn eval_loop_studio.app:create_app --factory --host 127.0.0.1 --port 8000
```

浏览器打开 [http://127.0.0.1:8000/](http://127.0.0.1:8000/)。默认 `demo` 模式会用
Pydantic AI `FunctionModel` 返回固定候选 `{"name":"Ada"}`。以下是确定性 Demo，
新建运行时可输入：

- 目标：`返回一个包含 name 的 JSON 对象`
- 检查 1：`valid_json`
- 检查 2：`json_has_keys`，键为 `name`
- 外层尝试预算：`1`

创建并开始后，详情页应显示宿主逐条复算的收据，而不是模型的自我评分。默认数据库
`./var/eval-loop-studio.sqlite3` 会落盘保留运行、状态与尝试；该相对路径以启动命令的
当前工作目录为基准。停止服务不会自动删除它。

### 显式使用 `.env`

仓库提供不含密钥的 [`.env.example`](.env.example)。应用不会自动读取 `.env`；如需文件
形式配置，应先复制示例，再由 `uv` 在启动命令中显式加载：

```bash
cp .env.example .env
uv run --env-file .env uvicorn eval_loop_studio.app:create_app --factory --host 127.0.0.1 --port 8000
```

不要把真实密钥写回 `.env.example`，也不要提交本机 `.env`。

## 运行配置

所有运行配置都只从服务端环境读取，浏览器和 JSON API 不能提交模型、提供商、密钥、
工具或系统指令。

| 环境变量 | 默认值 | 作用 |
| --- | --- | --- |
| `EVAL_LOOP_MODE` | `demo` | 只接受 `demo` 或 `openai` |
| `EVAL_LOOP_DB_PATH` | `./var/eval-loop-studio.sqlite3` | SQLite 账本路径，相对于启动目录 |
| `OPENAI_API_KEY` | 无 | `openai` 模式必填，不写入任务或收据 |
| `EVAL_LOOP_OPENAI_MODEL` | 无 | `openai` 模式必填，无模型名回退 |

真实提供商模式需要同时设置三个值；下面的占位值必须替换成你自己的服务端配置：

```bash
export EVAL_LOOP_MODE=openai
export EVAL_LOOP_OPENAI_MODEL=your-openai-responses-model
export OPENAI_API_KEY=your-server-side-key
uv run uvicorn eval_loop_studio.app:create_app --factory --host 127.0.0.1 --port 8000
```

缺少密钥或模型名时，设置解析会在服务绑定端口之前失败。OpenAI 客户端固定
`max_retries=0`；每次外层迭代最多调用模型一次，外层总预算由任务的 1–5 次限制决定。
选择 OpenAI 模式后，每次请求会把目标、确定性检查和上一轮未通过检查的反馈事实发送给 OpenAI；
不要在这些字段中放入秘密、个人信息或受监管数据。应用不发送完整对话历史，
但这不改变真实提供商会接收上述任务数据的事实。

## 本地验证

以下命令不会请求真实模型：

```bash
uv run ruff format --check .
uv run ruff check .
uv run basedpyright
uv run pytest -q
```

测试使用 `FunctionModel` 或受控替身，并阻止非测试模型请求。这些命令只报告当次实际
结果；本文不预先宣称浏览器、可访问性或 clean-room 门禁已经通过。

## 学习路径

1. 想先动手时，从[分课动手课程](docs/course/README.md)开始；它提供 30 分钟快速路线、
   4–4.5 小时核心路线、6.5–7 小时进阶路线和 50 分钟收据重放选修实验。课程包含运行前预测、
   控制变量、逐课验收、参考答案、排错和综合作业。
2. 再读[来源审计](docs/source-audit.md)，区分仓库、官方文档、访谈、观点和预印本。
3. 用[原理教程](docs/tutorial.md)串起固定验证器、typed Agent、Capability、双层预算、
   API、UI、测试、Capability/Hooks 生命周期、Evals 分层和 durable production 决策。
4. 对照真实实现入口：[领域模型](src/eval_loop_studio/domain.py)、
   [Agent](src/eval_loop_studio/agent.py)、[外层循环](src/eval_loop_studio/orchestrator.py)、
   [SQLite Store](src/eval_loop_studio/store.py) 与 [App Factory](src/eval_loop_studio/app.py)。

课程学习证据使用[实验记录模板](docs/course/lab-notebook-template.md)整理，并按
[课程评分标准](docs/course/rubrics.md)验收。独立完成检查点后可核对
[参考答案](docs/course/reference-answers.md)；重放实验见
[第 11 课](docs/course/11-receipt-replay.md)。

服务运行时也可打开 [http://127.0.0.1:8000/tutorial](http://127.0.0.1:8000/tutorial)；
它以纯 `text/markdown` 返回同一教程，不执行其中 HTML 或脚本。教程会同时打包进 wheel，
因此源码运行和本地构建安装具有相同的 `/tutorial` 行为。

Pydantic 官方学习入口：

- [Pydantic AI v2 文章](https://pydantic.dev/articles/pydantic-ai-v2)
- [Agent](https://pydantic.dev/docs/ai/core-concepts/agent/)
- [Output](https://pydantic.dev/docs/ai/core-concepts/output/)
- [Capabilities](https://pydantic.dev/docs/ai/core-concepts/capabilities/)
- [Hooks](https://pydantic.dev/docs/ai/core-concepts/hooks/)
- [Testing](https://pydantic.dev/docs/ai/guides/testing/)
- [Pydantic Evals](https://pydantic.dev/docs/ai/evals/evals/)
- [Online Evaluation](https://pydantic.dev/docs/ai/evals/online-evaluation/)
- [Durable execution](https://pydantic.dev/docs/ai/integrations/durable_execution/overview/)
- [Changelog](https://pydantic.dev/docs/ai/project/changelog/)

## 保留、隐私与限制

- SQLite 是本地持久账本，不提供自动清理、加密、多租户隔离或云备份。
- 候选、目标、检查和验证证据会写入数据库；不要输入秘密或受监管数据。
- 进程在模型请求期间硬中断时，运行会在下次启动变成 `INTERRUPTED`，该次请求可能没有
  attempt 收据；产品不会自动重放它。
- 产品无远程遥测；选择 `openai` 后，任务数据会按请求发送给所配置的提供商。
- 六种检查只能证明候选满足声明式规则，不能证明事实正确性或内容安全性。
- 产品保持零工具边界，不执行候选，不支持正则、任意 JSON Schema 或 LLM-as-judge。

## 开源与参与

项目按 [Apache License 2.0](LICENSE) 开源。Copyright 2026 zyg0733。
行为准则中改编内容的归属见[第三方声明](THIRD_PARTY_NOTICES.md)。

- 提交代码或文档前请阅读[贡献指南](CONTRIBUTING.md)；
- 未公开漏洞请按[安全策略](SECURITY.md)私密报告，不要创建公开 Issue；
- 普通使用问题见[支持说明](SUPPORT.md)；
- 版本变化见[变更记录](CHANGELOG.md)；
- 所有参与者都应遵守[社区行为准则](CODE_OF_CONDUCT.md)。

这是没有服务等级协议的个人 alpha 项目。公开贡献不会改变 README 开头声明的本机单用户
边界，也不会自动把项目升级为可公网部署的生产服务。

如需清空本机账本，先停止服务，再确认记录不再需要后删除主数据库及 SQLite 可能留下的
WAL/SHM 文件：

```bash
rm -f var/eval-loop-studio.sqlite3 \
  var/eval-loop-studio.sqlite3-wal \
  var/eval-loop-studio.sqlite3-shm
```

删除不可撤销；服务仍在运行时不要执行该命令。重新启动后会创建新的空账本。
