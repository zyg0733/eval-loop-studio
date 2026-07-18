# 第 11 课：收据重放、Diff 与版本演进

预计用时：50 分钟。

本课是选修实验，不计入 6.5–7 小时进阶路线。它只读取 API 导出的本机运行快照，不修改
SQLite 账本，不调用模型，也不会把重放结果伪装成原始收据。

## 学习目标

- 导出包含任务、版本、attempt 和检查证据的最小 Run Capsule；
- 先验证 task hash，再用当前 verifier 对原 candidate 做只读重放；
- 区分“历史收据”和“当前实现重算结果”；
- 用逐条 Diff 判断 verifier 或规范化语义是否发生变化。

## 本课产出

- `var/course-run-capsule.json`；
- 一份包含 task hash、原 verifier 版本、重放结果和 Diff 的实验记录；
- 对“为什么不能覆盖原始收据”的书面解释。

开始前复制[实验记录模板](lab-notebook-template.md)，记录当前 Git commit、锁定版本和运行模式。

## 开始前预测

1. 同一任务、同一 candidate 和同一 verifier 语义重放时，逐条检查是否应完全相等？
2. 如果只把 candidate 从 `{"name":"Ada"}` 改成 `{"role":"engineer"}`，哪条检查会改变？
3. task hash 相等能否证明文件没有被有权限的本机用户篡改？

## 动手实验

先启动默认服务并按第 1 课创建一个 `PASSED` 运行：

```bash
uv run uvicorn eval_loop_studio.app:create_app --factory --host 127.0.0.1 --port 8000
```

从详情页 URL 复制真实 run id，替换下面的占位符。导出命令只读取公开详情 API：

```bash
mkdir -p var
curl --fail --silent --show-error \
  http://127.0.0.1:8000/api/runs/REPLACE_WITH_RUN_ID \
  -o var/course-run-capsule.json
```

先检查 Capsule 顶层形状，不打印或传播真实敏感输入：

```bash
uv run python - <<'PY'
import json
from pathlib import Path

capsule = json.loads(
    Path("var/course-run-capsule.json").read_text(encoding="utf-8")
)
print(sorted(capsule))
print(capsule["run"]["run_id"])
print(capsule["run"]["state"])
print(len(capsule["attempts"]))
PY
```

再执行只读重放。脚本先用当前 canonical 规则核对任务哈希，然后只重放 `GENERATED` attempt。
原文件和 SQLite 都不会被写入：

```bash
uv run python - <<'PY'
import difflib
import hashlib
import json
from pathlib import Path

from eval_loop_studio.canonical import canonical_sha256
from eval_loop_studio.domain import AttemptOutput, TaskSpec
from eval_loop_studio.verifier import verify

path = Path("var/course-run-capsule.json")
raw = path.read_bytes()
capsule = json.loads(raw)
task = TaskSpec.model_validate(capsule["run"]["task"])

assert canonical_sha256(task) == capsule["run"]["task_hash"]
print(f"capsule_sha256={hashlib.sha256(raw).hexdigest()}")
print(f"original_verifier={capsule['run']['verifier_version']}")

generated = 0
for attempt in capsule["attempts"]:
    if attempt["outcome"] != "GENERATED":
        print(f"attempt={attempt['attempt_no']} skipped={attempt['outcome']}")
        continue

    generated += 1
    replay = verify(task, AttemptOutput(candidate=attempt["candidate"]))
    original_checks = attempt["checks"]
    current_checks = [
        check.model_dump(mode="json") for check in replay.checks
    ]
    equal = original_checks == current_checks
    print(f"attempt={attempt['attempt_no']} checks_equal={equal}")

    if not equal:
        before = json.dumps(
            original_checks, ensure_ascii=False, indent=2, sort_keys=True
        ).splitlines()
        after = json.dumps(
            current_checks, ensure_ascii=False, indent=2, sort_keys=True
        ).splitlines()
        diff = difflib.unified_diff(
            before,
            after,
            fromfile="persisted-receipt",
            tofile="current-replay",
            lineterm="",
        )
        print("\n".join(diff))

assert generated > 0, "expected at least one GENERATED attempt"
PY
```

最后做一次反事实重放。只修改内存中的 candidate，不改 Capsule：

```bash
uv run python - <<'PY'
import json
from pathlib import Path

from eval_loop_studio.domain import AttemptOutput, TaskSpec
from eval_loop_studio.verifier import verify

capsule = json.loads(
    Path("var/course-run-capsule.json").read_text(encoding="utf-8")
)
task = TaskSpec.model_validate(capsule["run"]["task"])
counterfactual = verify(
    task,
    AttemptOutput(candidate='{"role":"engineer"}'),
)
for check in counterfactual.checks:
    print(check.kind, check.passed, check.observed)
print(f"counterfactual_passed={counterfactual.passed}")
PY
```

## 预期结果

- Capsule 顶层只有 `run` 与 `attempts`；
- task hash 与当前 canonical 计算一致；
- 未修改实现时，生成成功 attempt 显示 `checks_equal=True`；
- 反事实 candidate 仍是合法 JSON，但 `json_has_keys` 失败；
- 重放过程不增加 attempt，不改变 run 终态，也不写回数据库；
- Capsule 的 SHA-256 在重放前后保持相同。

如果未来升级 verifier 后出现 Diff，不要立即把它叫作回归。先判断变化是有意的版本迁移、
规范化差异、检查顺序变化，还是错误。原始收据描述历史上实际采用的判定；当前重放描述新实现
对同一输入的判定。两份证据都必须保留并标注版本。

## 完成验证

按[评分标准](rubrics.md)达到等级 3，并在实验记录中保存：

1. Capsule SHA-256 与 task hash；
2. 每个生成成功 attempt 的 `checks_equal`；
3. 反事实 candidate 的逐条结果；
4. 一段不超过 150 字的 Diff 解释；
5. 重放前后 API 详情中的 attempt 数量与终态，证明账本未被修改。

## 常见错误

- 把 task hash 当签名：它只证明当前任务与保存的哈希对应，不证明身份或防管理员篡改。
- 用重放结果覆盖原 receipt：这会抹掉历史判定版本，破坏审计语义。
- 对失败 attempt 强行读取 candidate：生成失败收据按合同没有 candidate 和检查列表。
- 看到 Diff 就修改旧 JSON：应先保留原文件，再分析版本、规范化和检查语义。
- 导出真实敏感任务到仓库：`var/` 是本机运行目录，Capsule 不应提交或公开传播。

## 检查点

1. 为什么“当前重放通过”不能改写历史上的失败收据？
2. task hash 与 Capsule 文件 SHA-256 分别对应什么对象？它们为什么都不是数字签名？
3. 哪些有意变更可能让同一 candidate 产生合法 Diff？
4. 为什么生成失败 attempt 需要单独处理？

完成后再核对[参考答案](reference-answers.md#第-11-课)，并回到[课程首页](README.md)复盘完整路线。
