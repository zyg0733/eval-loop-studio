# 第 10 课：Durable execution 与生产化决策

预计用时：60 分钟。

本课不安装工作流引擎，也不把本机 alpha 冒充生产系统。你会从当前硬中断窗口出发，写出一份
可以被评审的 durable execution 决策，并明确远程、多用户产品还缺哪些控制面。

## 学习目标

- 精确定位模型请求、验证、SQLite 原子提交之间的崩溃窗口；
- 区分恢复执行、重放、幂等与 exactly-once 宣称；
- 理解 durable integration 为什么会改变模型调用和工具副作用合同；
- 为远程多租户部署列出必要的安全、数据和运维门槛。

## 本课产出

- 一张四个崩溃点的故障矩阵；
- 一份逐边界填写的 durable ADR；
- 一份 API、workflow 与业务副作用幂等键对照；
- 一组恢复与事务故障测试证据。

## 开始前预测

对四个崩溃点先预测：提供商是否可能已收到请求、账本是否一定有收据、当前启动恢复会做什么、
能否安全自动重试。之后再读测试和实现，保留预测错误作为学习证据。

## 动手实验

先执行当前恢复、状态和事务测试：

```bash
uv run pytest -q tests/e2e/test_cancellation_recovery.py
uv run pytest -q tests/integration/test_store_states.py
uv run pytest -q tests/security/test_transaction_atomicity.py
```

再沿 [`orchestrator.py`](../../src/eval_loop_studio/orchestrator.py)、
[`store_attempts.py`](../../src/eval_loop_studio/store_attempts.py)和
[`app.py`](../../src/eval_loop_studio/app.py)标出四个时间点：

| 崩溃点 | 外部请求可能发生 | attempt 收据 | 当前恢复结果 |
| --- | --- | --- | --- |
| 发请求前 | 否 | 无 | 遗留运行终结为 `INTERRUPTED` |
| 请求在途 | 未知，提供商可能已接收 | 无 | `INTERRUPTED`，不自动重放 |
| 响应返回、提交前 | 是 | 可能无 | `INTERRUPTED`，结果可能丢失 |
| 原子提交后 | 是 | 有完整收据 | 已提交终态或可继续状态可读 |

把最关键的恢复与事务合同单独运行，作为受控故障注入：

```bash
uv run pytest -q \
  tests/e2e/test_cancellation_recovery.py::test_restart_interrupts_queued_and_running_without_resuming
uv run pytest -q \
  tests/security/test_transaction_atomicity.py::test_receipt_transaction_rolls_back_every_partial_write
uv run pytest -q \
  tests/integration/test_store_states.py::test_restart_interrupts_queued_and_running_work_without_resuming
```

第一条证明重启不静默续跑；第二条在每个部分写入点注入失败并要求整个 receipt 事务回滚；第三条
证明持久状态恢复合同。它们不模拟 Provider 已完成但 acknowledgement 丢失，因此 ADR 仍必须
单独处理“请求在途、结果未知”。

当前选择是保守终结，不声称 exactly-once。HTTP 命令 API 的 `Idempotency-Key` 只能防止同一
endpoint 的客户端命令重复；它不会替模型提供商创建幂等请求，也不会填补响应与 SQLite 提交
之间的窗口。

阅读官方
[Durable execution overview](https://pydantic.dev/docs/ai/integrations/durable_execution/overview/)。
官方列出的 Pydantic AI 集成包括 Temporal、DBOS、Prefect 和 Restate。选择其中任意一种都不是
“打开一个重试开关”：必须决定哪些步骤被 journal/persist、恢复时哪些结果复用、哪些动作可以
重放，以及外部副作用用什么业务幂等键去重。

在项目外的笔记中完成下面的 ADR 草稿，不要直接修改产品：

```markdown
# ADR: EvalLoop durable execution

## 要保护的不变量
- 一次逻辑 attempt 最多形成一张终态收据
- 恢复不能静默重复不可幂等副作用
- 模型请求成本与实际重放次数可审计

## 步骤边界
- 创建/领取运行：
- 模型请求：
- verifier：
- 收据提交：
- 可选工具副作用：

## 幂等键
- run_id：
- attempt_no：
- provider request key：
- tool business key：

## 恢复策略
- 请求前崩溃：
- 请求在途崩溃：
- 响应后提交前崩溃：
- 提交后确认丢失：

## 必须新增的故障注入测试
- [ ] 每个边界 kill/restart
- [ ] provider 超时但实际已完成
- [ ] 重复 workflow delivery
- [ ] 副作用执行后 acknowledgement 丢失
```

最后做生产差距审查。当前产品是绑定 `127.0.0.1` 的单用户教学 alpha；若要远程、多租户，
至少需要：身份认证与逐资源授权、TLS/反向代理、tenant-scoped 数据访问、秘密管理、输入和成本
配额、数据分类与保留/删除策略、加密备份与恢复演练、schema 迁移、审计日志、遥测脱敏、告警与
SLO、并发 worker 设计，以及 durable 重放与外部副作用合同。Capability、Hooks 或工作流引擎
本身都不会自动提供这些产品控制面。

## 预期结果

- 三组现有测试通过，并证明当前实现选择“中断终结，不自动重放”；
- 你能指出响应返回到原子提交之间仍可能没有收据的窗口；
- ADR 对每个崩溃点都给出恢复与幂等策略，而不是只写“开启重试”；
- 你能解释 workflow 恢复为什么不等于任意外部副作用 exactly-once；
- 你能判断本机教学 alpha 尚不满足远程多租户上线条件。

## 完成验证

按[课程评分标准](rubrics.md)达到等级 3。ADR 的每个崩溃点必须包含：已知事实、未知事实、恢复
选择、重复成本、稳定幂等键和人工介入条件。只写“使用 Temporal/DBOS/Prefect/Restate”不算
决策，因为引擎名称没有回答副作用合同。

## 常见错误

- 把客户端 `Idempotency-Key` 当作模型请求或工具副作用的全局去重键。
- 在重放时再次调用已完成的模型请求，却没有持久化响应或提供商请求标识。
- 只让 Python 控制流 durable，却让支付、邮件、写文件等副作用可重复执行。
- 为了“恢复运行”把未知在途请求一律重发，制造双重成本或重复动作。
- 增加认证后就宣称支持多租户，却没有行级授权、数据隔离、配额和保留策略。

## 检查点

1. 当前实现在哪个精确窗口可能“请求已发生但没有 attempt 收据”？
2. API 幂等键、workflow event ID 和工具业务幂等键分别保护什么？
3. durable runtime 要保存或 journal 哪些步骤，才能避免恢复时重复模型成本？
4. 从本机单用户到远程多租户，哪五项控制是上线阻断项？

完成后再核对[参考答案](reference-answers.md#第-10-课)。

回到[课程首页](README.md)，用核心与进阶“完成定义”复盘整套方法。
