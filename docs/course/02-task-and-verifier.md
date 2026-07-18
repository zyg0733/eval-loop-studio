# 第 2 课：TaskSpec 与确定性 verifier

预计用时：30 分钟。

## 学习目标

- 用 Pydantic v2 在边界把 JSON 解析为封闭任务类型；
- 执行六种无网络、无模型、无文件副作用的检查；
- 理解“满足声明规则”为什么不等于事实正确。

## 动手实验

先运行领域与 verifier 的真实单元测试：

```bash
uv run pytest -q tests/unit/test_domain.py tests/unit/test_verifier.py
```

然后直接调用产品类型和 verifier：

```bash
uv run python - <<'PY'
from eval_loop_studio.domain import AttemptOutput, TaskSpec
from eval_loop_studio.verifier import verify

task = TaskSpec.model_validate({
    "goal": "返回一个含 name 的短 JSON 对象",
    "checks": [
        {"kind": "valid_json"},
        {"kind": "json_has_keys", "keys": ["name"]},
        {"kind": "max_chars", "value": 30},
    ],
    "max_iterations": 2,
})
result = verify(task, AttemptOutput(candidate='{"name":"Ada"}'))
print(result.model_dump_json(indent=2))
PY
```

在 [`domain.py`](../../src/eval_loop_studio/domain.py)找到 `TaskSpec`、六种 check model 和 `Check`
判别联合，再在 [`verifier.py`](../../src/eval_loop_studio/verifier.py)沿 `match` 分支追踪每种
检查如何生成 `CheckReceipt`。

把 candidate 改为 `{"role":"engineer"}` 再运行。JSON 仍有效，但缺少 `name`；这说明每条
收据各自陈述一个可复算事实。

## 预期结果

第一轮输出包含三条 `passed: true` 的检查收据，派生的 `VerificationResult.passed` 为真。
替换 candidate 后：

- `valid_json` 仍通过；
- `json_has_keys` 失败并观察到缺失键；
- `max_chars` 根据规范化后字符数独立判定。

尝试把 `kind` 改成 `shell` 时，`TaskSpec.model_validate` 应在边界拒绝输入，verifier 不会接触
这个未知能力。

## 常见错误

- 用模型评分代替 verifier：LLM 判断不是确定性 PASSED 门槛。
- 把 Pydantic 当“事后检查”：这里先解析为类型，内部逻辑只接收合法 `TaskSpec`。
- 把字符数当视觉字形数：实现按 Unicode NFC 后的 Python code point 计数。
- 认为 JSON 有效就代表内容可信：语法有效不证明字段事实、来源或安全性。

## 检查点

1. 为什么 `Check` 要是封闭的判别联合？
2. 同一个 candidate 的检查结果是否依赖时钟、网络或模型？
3. `VerificationResult.passed` 能证明什么，明确不能证明什么？

下一课：[定义 typed Agent](03-typed-agent.md)。
