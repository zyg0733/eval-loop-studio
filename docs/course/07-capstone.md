# 第 7 课：综合作业，新增 `starts_with`

预计用时：45–75 分钟。

## 学习目标

- 把一种新检查视为跨领域、存储、API、UI 和文档的合同变更；
- 按红、绿、重构顺序实现 `starts_with`；
- 用完整门禁证明旧收据仍可读、新行为可观察。

## 本课产出

- 一组先失败、后通过的领域和 verifier 测试；
- 一份 schema v2 迁移设计与旧 v1 fixture 证据；
- 一个从领域、存储、API 到 UI 可观察的 `starts_with` 闭环；
- 一份按[综合作业评分](rubrics.md#综合作业评分)逐项勾选的验收记录。

## 开始前预测

在改代码前列出你认为必须修改的文件，并按“领域合同、判定、持久化、HTTP、UI、文档”分组。
再写出最可能遗漏的兼容性风险。完成后把预测清单与真实 diff 对照。

## 动手实验

请在项目副本或你自己初始化的分支中完成，不要直接破坏课程基线。`starts_with` 的语义是：
规范化后的 candidate 必须以大小写敏感的给定文本开头。

第一步必须先写失败测试：

1. 在 [`test_domain.py`](../../tests/unit/test_domain.py)加入合法、空值、超长值和未知字段边界；
2. 在 [`test_verifier.py`](../../tests/unit/test_verifier.py)加入通过、失败、大小写敏感与 NFC 用例；
3. 运行目标测试，确认它因为 `starts_with` 尚不存在而失败，而不是因为拼写或导入错误。

```bash
uv run pytest -q tests/unit/test_domain.py tests/unit/test_verifier.py
```

然后按这个顺序实现最小闭环：

1. 在 [`domain.py`](../../src/eval_loop_studio/domain.py)扩展 `CheckKind`、冻结模型和 `Check` 联合；
2. 在 [`verifier.py`](../../src/eval_loop_studio/verifier.py)增加穷尽 `match` 分支与收据观察值；
3. 在 [`schema.py`](../../src/eval_loop_studio/schema.py)设计 schema v2 迁移，不能只改新建表 SQL；
4. 更新 store codec/往返测试，证明旧 v1 六种收据仍可读；
5. 更新 [`index.html`](../../src/eval_loop_studio/templates/index.html)和
   [`app.js`](../../src/eval_loop_studio/static/app.js)的选择、输入与序列化；
6. 增加 API、Web 与完整产品流测试；
7. 更新原理教程、课程、README 和来源边界说明中的“六种检查”。

最后运行完整门禁：

```bash
uv run ruff format --check .
uv run ruff check .
uv run basedpyright
uv run pytest -q
```

再从浏览器创建 `starts_with` 任务，分别观察 `PASSED` 与 `EXHAUSTED`。只有测试和真实页面
都能观察到正确行为，作业才完成。

建议按以下三个检查点保存本地小步变更，任何一步失败都先修复再继续：

1. **领域与判定**：目标测试从红到绿，旧 verifier 测试仍通过；
2. **存储与迁移**：旧 v1 fixture 可升级，失败路径可恢复；
3. **产品表面**：API/OpenAPI、表单、详情收据和浏览器两条路径一致。

## 预期结果

- `starts_with` 在 Pydantic 边界有严格值约束；
- verifier 不访问网络、模型、文件或时钟；
- 每次判定产生位置、kind、expected、observed 和 passed；
- 新数据库接受第七种 kind，旧数据库有明确、可测试的迁移路径；
- API OpenAPI、页面选择器和详情收据使用同一语义；
- 六种旧检查的所有回归继续通过。

## 完成验证

必须同时满足[综合作业评分](rubrics.md#综合作业评分)的十个项目。最终记录至少包含：第一次目标
测试为何失败、迁移前后 schema 版本、旧收据回归、完整门禁退出结果，以及浏览器中各一条
`PASSED` 和 `EXHAUSTED` 证据。只通过单元测试不算完成。

## 常见错误

- 只改 verifier：API 能接收不等于 SQLite CHECK、UI 和旧账本都兼容。
- 直接修改 schema v1：已有数据库不会重新执行 `CREATE TABLE`，需要版本化迁移。
- 用 `candidate.strip().startswith(...)`：这偷偷改变了既有规范化语义。
- 把检查实现成模型工具：确定性 verifier 不应增加模型请求或权限。
- 先写实现再补测试：容易把实现偶然行为错当成需求。

## 检查点

提交作业前逐项回答：

1. 撤销领域模型改动时，哪一个测试会首先失败？
2. 现有 v1 SQLite 文件如何升级，失败时能否保持原文件可恢复？
3. 新检查是否仍只证明声明式约束，而不证明事实正确性或内容安全性？
4. 你是否通过真实浏览器表面观察了通过和失败两条路径？

完成后再核对[参考答案](reference-answers.md#第-7-课)。参考答案只给判断依据，不提供整份实现。

回到[课程首页](README.md)，对照“完成定义”复盘整条链路。
