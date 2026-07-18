# 第 9 课：Pydantic Evals 与可观测性分层

预计用时：45 分钟。

本课不把“eval”泛化成任何测试或日志。你会运行一个离线 `Dataset`，再把运行时 verifier、
pytest、离线评测、在线评测和遥测放回各自的责任边界。

## 学习目标

- 用 `Case`、`Dataset`、task 和 `EqualsExpected` 运行离线 Pydantic Evals；
- 区分产品运行时的确定性门槛与部署前的评测实验；
- 理解在线评测的采样、隐私、成本与反馈治理前提；
- 判断何时应使用确定性 evaluator、人工标注或 LLM-as-judge。

## 本课产出

- 一份三条 case 的 API 基线报告；
- 一份预注册的弱/强 verifier A/B 实验；
- 一张按任务 slice、失败类别和样本数解释结果的比较表；
- 一条预先写好的接受或拒绝结论。

## 开始前预测

先写假设：只检查 `valid_json` 的弱 verifier，与同时检查 `valid_json` 和 `json_has_keys(name)`
的强 verifier，在“业务要求是合法 JSON 且包含 name”的固定数据集上，哪个更接近期望？不要看到
报告后再定义成功指标。

## 动手实验

先确认本仓库锁定的评测包版本：

```bash
uv run python -c "from importlib.metadata import version; print(version('pydantic-evals'))"
```

然后用三条固定 case 评测当前 verifier。这个实验完全离线，不调用 Agent 或提供商：

```bash
uv run python - <<'PY'
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import EqualsExpected

from eval_loop_studio.domain import AttemptOutput, TaskSpec
from eval_loop_studio.verifier import verify

task_spec = TaskSpec.model_validate({
    "goal": "return an object with name",
    "checks": [
        {"kind": "valid_json"},
        {"kind": "json_has_keys", "keys": ["name"]},
    ],
    "max_iterations": 1,
})

def passes(candidate: str) -> bool:
    return verify(task_spec, AttemptOutput(candidate=candidate)).passed

dataset = Dataset(
    name="verifier-regression",
    cases=[
        Case(name="has-name", inputs='{"name":"Ada"}', expected_output=True),
        Case(
            name="missing-name",
            inputs='{"role":"engineer"}',
            expected_output=False,
        ),
        Case(name="invalid-json", inputs="{", expected_output=False),
    ],
    evaluators=[EqualsExpected()],
)

report = dataset.evaluate_sync(passes)
print(report)
PY
```

这不是为了取代现有 pytest。它用熟悉的确定性函数展示 Pydantic Evals 的数据模型：一个
`Dataset` 包含多个 `Case`；一次 experiment 把同一个 task 跑过所有 case；evaluator 比较
实际输出与期望并生成报告。真正评测概率模型时，task 可以换成受控的 Agent 调用，case 则应
来自版本化、去重且与训练/调参集隔离的代表性数据。

把五个层次写入你的笔记：

| 层次 | 何时运行 | 回答的问题 | 能否决定本次产品 `PASSED` |
| --- | --- | --- | --- |
| 宿主 verifier | 每个候选返回后 | 这次候选是否满足声明规则 | 是，唯一权威门槛 |
| pytest 回归 | 开发与 CI | 代码合同是否被改坏 | 否 |
| 离线 Pydantic Evals | 部署前、模型/提示变更时 | 一组代表性 case 的质量与回归如何 | 否 |
| online evaluation | 生产或预发布采样 | 真实流量质量是否漂移 | 否，通常后台运行 |
| tracing/metrics | 运行时 | 发生了什么、成本与延迟怎样 | 否，观测不等于判定 |

官方 [Pydantic Evals](https://pydantic.dev/docs/ai/evals/evals/)明确允许确定性和非确定性
evaluator，并指出经典代码检查通常更便宜、更容易。官方
[Online Evaluation](https://pydantic.dev/docs/ai/evals/online-evaluation/)把在线评测定义为附着到
生产/预发布函数的后台评估，可对调用采样；针对部署前的策划数据集，仍应使用离线
`Dataset.evaluate()`。

若把这套产品扩展到真实生成质量评测，至少记录：dataset 版本、模型与 prompt 版本、重复次数、
失败类别、token/延迟分布和置信区间。主观质量可以采用人工标注或 LLM judge，但必须校准一致性、
顺序偏差与成本；它们只能补充当前确定性门槛，不能把随机分数伪装成可复算收据。

再写一个不运行真实模型的评测协议草稿：

1. 先写单一假设，例如“新 prompt 提升 `json_has_keys` 首轮通过率，同时不增加 P95 token”；
2. 把数据分成可见 regression、困难 challenge 与冻结 holdout，记录来源、许可、去重和版本；
3. 对概率模型预先规定每个 case 的重复次数与随机设置，不在看到结果后挑最好的一次；
4. 按任务 slice 报告通过率、失败类别、token、延迟和样本数，不只报告一个平均分；
5. 预先写出接受阈值和回滚条件，并避免反复针对 holdout 调 prompt 造成评测泄漏。

这个协议比“再加一个 judge”更重要：它让比较对象、样本、度量和决策规则在实验前固定。

### A/B 实验：同一数据集比较弱规则与强规则

下面实验仍完全离线。两个 task 接收相同 candidate，唯一变量是 verifier 的检查集合：

```bash
uv run python - <<'PY'
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import EqualsExpected

from eval_loop_studio.domain import AttemptOutput, TaskSpec
from eval_loop_studio.verifier import verify

weak_spec = TaskSpec.model_validate({
    "goal": "return valid JSON with a name",
    "checks": [{"kind": "valid_json"}],
    "max_iterations": 1,
})
strong_spec = TaskSpec.model_validate({
    "goal": "return valid JSON with a name",
    "checks": [
        {"kind": "valid_json"},
        {"kind": "json_has_keys", "keys": ["name"]},
    ],
    "max_iterations": 1,
})

cases = [
    Case(name="named-ada", inputs='{"name":"Ada"}', expected_output=True),
    Case(name="named-grace", inputs='{"name":"Grace"}', expected_output=True),
    Case(name="missing-name", inputs='{"role":"engineer"}', expected_output=False),
    Case(name="empty-object", inputs="{}", expected_output=False),
    Case(name="array", inputs="[]", expected_output=False),
    Case(name="string", inputs='"Ada"', expected_output=False),
    Case(name="broken-object", inputs="{", expected_output=False),
    Case(name="plain-text", inputs="Ada", expected_output=False),
]
dataset = Dataset(
    name="verifier-strength-ab",
    cases=cases,
    evaluators=[EqualsExpected()],
)

def passes(spec: TaskSpec, candidate: str) -> bool:
    return verify(spec, AttemptOutput(candidate=candidate)).passed

weak_report = dataset.evaluate_sync(lambda candidate: passes(weak_spec, candidate))
strong_report = dataset.evaluate_sync(
    lambda candidate: passes(strong_spec, candidate)
)
print("WEAK")
print(weak_report)
print("STRONG")
print(strong_report)
PY
```

预期强规则与八条业务期望一致，报告为 100%；弱规则为 50%，会把缺少 `name` 的对象、空对象、
数组和 JSON 字符串当作通过。不要把这个结果推广为“规则越多越好”：这里只证明新增规则更贴近
这一个预注册目标和固定数据集。下一步应按 `named object`、`valid but wrong shape`、
`invalid JSON` 三个 slice 报告样本数和错误类型。

## 预期结果

- `pydantic-evals` 显示 `2.9.0`；
- 报告包含三个 case，`EqualsExpected` 断言全部通过；
- 实验不产生模型请求、网络流量或 SQLite 产品收据；
- 你能解释为何同一条确定性规则在 pytest、offline eval 与运行时 verifier 中承担不同职责；
- 你能列出启用在线评测前必须决定的采样、脱敏、保留、访问和成本策略。
- A/B 报告显示强规则通过全部固定期望，弱规则暴露可定位的 false positive；
- 两个实验使用同一组 Cases，且没有改变数据、期望或看到结果后的接受标准。

## 完成验证

按[课程评分标准](rubrics.md)达到等级 3。报告必须写明数据集版本、唯一变量、每个 slice 的样本数、
失败类别、接受阈值与局限。若只贴一张 100% 截图而没有数据来源和比较对象，不算完成。

## 常见错误

- 用三条手选 case 宣称模型已达到生产质量；数据覆盖和独立性仍未建立。
- 只看平均分，不记录失败类别、样本数、分布或版本，导致回归不可定位。
- 把 tracing 当 correctness；完整轨迹仍可能忠实记录一个错误结果。
- 对每个生产请求运行昂贵 judge，却没有采样、预算、脱敏和失败隔离。
- 用 LLM judge 替代能用代码表达的精确检查，增加成本和随机性。

## 检查点

1. `Dataset`、`Case`、task、evaluator 和 experiment 的关系是什么？
2. 为什么本课的 100% 报告不能证明 OpenAI 模式的生成质量？
3. 离线 eval 与 online evaluation 的数据来源和运行时机有何不同？
4. 哪一层才有权把本次 EvalLoop 运行写成 `PASSED`？

完成后再核对[参考答案](reference-answers.md#第-9-课)。

下一课：[Durable execution 与生产化决策](10-durable-production.md)。
