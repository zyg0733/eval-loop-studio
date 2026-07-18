# 第 5 课：外层循环与 SQLite 账本

预计用时：35 分钟。

## 学习目标

- 追踪一次运行如何在 `RUNNING`、`PASSED`、`EXHAUSTED` 等状态间转换；
- 理解失败检查如何成为下一轮有界反馈；
- 区分原子 attempt 收据与无法消除的硬中断窗口。

## 本课产出

- 一条“失败一次、第二次通过”的两轮收敛时间线；
- 一张状态、反馈、收据和事务边界表；
- 一份硬中断窗口说明。

## 开始前预测

阅读测试名称但不要读断言，预测下面场景会产生几张收据、第二轮收到什么反馈、最终进入什么
状态：第一轮 candidate 是 `Grace`，第二轮是 `Ada`，检查要求包含 `Ada`，外层预算为 2。

## 动手实验

先运行宿主循环与真实临时 SQLite 测试：

```bash
uv run pytest -q tests/unit/test_orchestrator.py
uv run pytest -q tests/integration/test_store.py
```

在 [`orchestrator.py`](../../src/eval_loop_studio/orchestrator.py)沿 `execute()` 阅读：

1. 每轮请求前检查取消或已有终态；
2. 用当前任务和上一轮失败事实创建新 `GenerationContext`；
3. 生成一个候选或类型化失败；
4. 宿主调用 verifier，构造 attempt receipt；
5. [`store_attempts.py`](../../src/eval_loop_studio/store_attempts.py)原子写入收据并推进状态；
6. 只有 `RUNNING` 才继续下一轮。

再运行三个有针对性的场景：

```bash
uv run pytest -q tests/unit/test_orchestrator.py -k "pass or exhaust or cancel"
uv run pytest -q tests/integration/test_store_attempts.py
uv run pytest -q tests/integration/test_store_states.py
```

把两轮收敛场景单独跑一遍，测试名本身就是本课的行为合同：

```bash
uv run pytest -q \
  tests/unit/test_orchestrator.py::test_run_retries_failed_checks_then_passes_with_two_receipts
```

读完断言后填写时间线，不要只写最终状态：

| 时点 | candidate | 检查结果 | 下一状态 | 下一轮可见反馈 |
| --- | --- | --- | --- | --- |
| attempt 1 提交后 | `Grace` |  |  |  |
| attempt 2 提交后 | `Ada` |  |  | 不再继续 |

对照 [`schema.py`](../../src/eval_loop_studio/schema.py)查看 runs、attempts、attempt_checks 和
idempotency 表。注意模型 I/O 发生在事务外，返回后的候选、usage、检查和下一状态才在短事务
中提交。

## 预期结果

- 首轮全通过会立即进入 `PASSED`；
- 未通过且还有预算时状态保持 `RUNNING`，失败检查成为下一轮反馈；
- 最后一次仍未通过进入 `EXHAUSTED`；
- 生成失败进入 `FAILED` 并写入对应失败形状；
- attempt 与 attempt_checks 不允许更新或删除；
- 重启时遗留 `QUEUED/RUNNING` 会变成 `INTERRUPTED`，不会自动重放。

硬中断仍有明确窗口：如果进程在模型响应返回后、`record_attempt()` 提交前死亡，该次请求可能
没有收据。当前产品不声称 exactly-once；解决它需要 durable execution 与新的副作用合同。

## 完成验证

两轮时间线必须与测试中的 receipt 数量、candidate 顺序和第二轮 feedback 断言一致。再画出模型
I/O、verifier 和 `record_attempt()` 三个位置，圈出“响应已返回但收据未提交”的窗口。按
[课程评分标准](rubrics.md)达到等级 2。

## 常见错误

- 在模型 I/O 期间持有 SQLite 事务，导致长锁与取消语义混乱。
- 把上一轮完整 candidate 放回 prompt；这里只反馈失败检查事实。
- 启动时自动重跑 `RUNNING`；外部请求可能已经发生，静默重放会制造重复副作用。
- 把 SHA-256 任务哈希当签名；它只提供稳定对应关系，不提供身份或抗管理员篡改。

## 检查点

1. verifier 在事务前还是事务内执行？模型 I/O 呢？
2. 哪些状态可以继续循环，哪些状态必须终止？
3. 为什么当前收据合同不能宣称“每个已发请求必有一张收据”？

完成后再核对[参考答案](reference-answers.md#第-5-课)。

下一课：[API 与 Web UI](06-api-and-ui.md)。
