# 课程排错手册

先定位失败发生在哪一层：环境同步、服务启动、HTTP 边界、Agent 生成、宿主验证或 SQLite
提交。不要看到终态失败就直接归因于模型。

## `uv` 或 Python 版本不符合

```bash
python3 --version
uv --version
uv sync --locked
```

课程基线是 Python 3.13 与锁文件中的 `pydantic-ai==2.9.0`。`--locked` 报错意味着声明文件与
锁文件不一致；这时应先检查本地改动，而不是静默生成新锁文件。

## 端口已被占用

把课程命令中的端口改为一个空闲本机端口，例如：

```bash
uv run uvicorn eval_loop_studio.app:create_app --factory --host 127.0.0.1 --port 8010
```

随后浏览器和 curl 都改用 `http://127.0.0.1:8010`。不要为解决冲突把 host 改成
`0.0.0.0`；当前 alpha 没有公网暴露所需的认证、TLS 和用户隔离。

## 数据库路径与“记录不见了”

默认数据库路径是 `./var/eval-loop-studio.sqlite3`，相对于启动命令的当前工作目录。若从另一个
目录启动，同一个相对 `EVAL_LOOP_DB_PATH` 会指向不同文件。先确认工作目录和环境变量，不要
立即删除数据库。

SQLite 会保留旧运行，这是账本设计，不是缓存异常。课程需要隔离实验时，可以在启动前显式
设置一个新的本机路径：

```bash
export EVAL_LOOP_DB_PATH=./var/course.sqlite3
```

## 健康接口失败或页面不推进

```bash
curl -s http://127.0.0.1:8000/health
```

检查 runtime、database 和 worker。创建后仍是 `DRAFT` 通常意味着只创建、没有开始；
`QUEUED` 长时间不推进则应检查 worker。详情 API 返回的 problem JSON 比浏览器猜测更可靠。

## 收到 422、409 或 404

- `422`：Pydantic 请求边界拒绝了字段、类型、长度或未知 check kind；模型未被调用。
- `409`：常见于幂等键复用但请求指纹不同，或状态转换与当前状态冲突。
- `404`：run id 不存在，或教程文件在安装/打包时缺失。

命令 API 需要可见 ASCII `Idempotency-Key`。同一键只应重放同一 endpoint 上的同一请求。

## 默认 Demo 结果总是 `{"name":"Ada"}`

这是预期行为。默认 `FunctionModel` 是确定性教学替身，用于展示真实 Pydantic AI 消息和
结构化输出解析，不是通用生成模型。改变目标不会改变固定 candidate，但会改变宿主验证结果。

## OpenAI 模式无法启动

真实模式必须同时存在：

```bash
export EVAL_LOOP_MODE=openai
export EVAL_LOOP_OPENAI_MODEL=your-openai-responses-model
export OPENAI_API_KEY=your-server-side-key
```

缺任一项都会在绑定端口前失败。模型名没有默认回退，浏览器不能注入它。不要把真实密钥写进
README、课程、`.env.example`、任务目标或检查；也不要输入秘密、个人信息或受监管数据。

## 测试意外请求真实模型

Agent 测试应使用 `FunctionModel` 并关闭真实 model requests。如果测试要求密钥或产生外部
费用，先停下来检查 fixture 与 model 构造，不要用真实密钥“让测试通过”。

## Hook 实验的事件顺序不同

先运行第 0 课版本命令，确认 `pydantic-ai==2.9.0`。第 8 课预期只注册三个 Hook；若你在同一
`Hooks` 或 Agent 上增加了其他 Capability，事件会按组合顺序变化。`before_*` 正序、
`after_*` 反序；不要用终端输出猜测 Hook 语义，应对照锁定版本的官方文档与测试。

## `pydantic_evals` 无法导入

课程锁文件中的完整 `pydantic-ai` 安装包含 `pydantic-evals==2.9.0`。从项目根重新执行
`uv sync --locked`，不要为解决导入问题单独升级到不一致版本。第 9 课实验完全离线，不需要
Logfire token 或 OpenAI 密钥。

## 把进阶设计误当成已启用功能

第 8–10 课只做离线实验和架构决策。当前产品没有 Hooks、online evaluation、远程遥测或
durable execution，也不会自动重放 `INTERRUPTED` 运行。看到文档中的官方能力不代表 API、
数据库或 UI 已经开放它；产品真实边界始终以代码、锁文件和可执行测试为准。

## 综合作业后旧数据库打不开

新增 `starts_with` 会改变 SQLite `CHECK (kind IN (...))` 合同。只编辑 `CREATE TABLE` 不会
升级已经存在的表。恢复课程基线文件，设计 schema v2 迁移，并用旧 v1 fixture 先写迁移测试。
不要直接在唯一账本上试验迁移。

## 收据重放找不到 Capsule 或出现 Diff

- `404`：确认从详情页复制的是完整小写 UUID4，并确认服务使用创建该 run 的同一个数据库路径。
- JSON 解析失败：重新用 `curl --fail --silent --show-error ... -o` 导出，避免把终端提示混入文件。
- task hash 不一致：停止重放并保留原文件；任务内容或序列化基线可能已改变，不要手工改哈希绕过。
- `expected at least one GENERATED attempt`：该 run 可能只有生成失败收据；换一个 Demo 通过运行，
  或按失败收据路径解释 `outcome`、`message` 与可选 usage。
- `checks_equal=False`：先比较 verifier 版本、规范化规则和逐条字段。Diff 是需要解释的证据，
  不是修改旧 Capsule 的理由。

Run Capsule 可能包含原任务与 candidate。不要把真实敏感 Capsule 提交到 Git 或公开 issue。

## 安全边界提醒

六种检查只能证明候选满足声明规则，不证明事实正确性或内容安全性。当前产品也不执行代码、
Web、Git、MCP、文件或用户工具。排错时不要为了“先跑起来”临时开放这些能力；那会改变威胁
模型、成本和收据语义。

仍无法定位时，从最小层开始运行：领域/verifier 单元测试、Agent `FunctionModel` 测试、真实
临时 SQLite 集成测试、ASGI API 测试，最后才是浏览器完整流程。
