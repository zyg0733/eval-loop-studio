# 第 0 课：准备可重复环境

预计用时：10 分钟。

## 学习目标

- 确认 Python、uv 和锁文件基线；
- 在不配置模型密钥的情况下安装项目；
- 理解为什么课程固定使用 `uv.lock`，而不是追随当天最新版。

## 本课产出

- 一条包含 Python、uv、`pydantic-ai` 与 Git commit 的环境基线记录；
- 一次不改写锁文件的依赖同步；
- 一次完全离线于模型提供商的文档测试结果。

## 开始前预测

先在[实验记录模板](lab-notebook-template.md)中写下你预计安装的 `pydantic-ai` 版本，以及
`uv sync --locked` 是否会修改 `uv.lock`。运行后再核对，不要先读取答案。

## 动手实验

从 `eval-loop-studio` 项目根执行：

```bash
python3 --version
uv --version
uv sync --locked
uv run python -c "from importlib.metadata import version; print(version('pydantic-ai'))"
uv run pytest -q tests/docs
```

随后打开 [`pyproject.toml`](../../pyproject.toml)确认 Python 下限，再打开 [`uv.lock`](../../uv.lock)
查找 `pydantic-ai`。课程解释的是锁定实现，不以未安装的新版本行为替代本地事实。

## 预期结果

- Python 显示 `3.13.x`；
- Pydantic AI 显示 `2.9.0`；
- `uv sync --locked` 不改写锁文件；
- 文档测试全部通过且不会调用真实模型。

如果版本不同，先不要继续。用 `uv sync --locked` 恢复项目基线；不要为了追新版本直接编辑
锁文件。升级属于独立迁移任务，需要重新核对官方
[Upgrade Guide](https://pydantic.dev/docs/ai/project/changelog/)。

## 完成验证

重新执行 `git status --short`，确认环境同步没有制造未预期的锁文件改动；再按
[课程评分标准](rubrics.md)保存版本输出和 `tests/docs` 的退出结果。若仓库原本已有改动，只记录
与本课命令新增的差异，不要覆盖他人的工作。

## 常见错误

- `uv: command not found`：按 uv 官方安装文档安装，再重新打开终端。
- Python 不是 3.13：不要用系统 Python 猜测兼容性；让 uv 安装或选择项目要求的解释器。
- `uv.lock` 被改写：通常执行了非锁定升级命令。保留改动前先确认你是否真的在做依赖迁移。
- 网络受限：首次同步需要取得依赖；同步完成后的默认 Demo 和测试不需要模型网络。

更多环境问题见[排错手册](troubleshooting.md)。

## 检查点

在继续前，口头回答：

1. 为什么教程声明版本基线，而不声称未来版本自动兼容？
2. 默认课程为什么不需要 `OPENAI_API_KEY`？
3. `uv sync --locked` 与任意升级依赖的目标有什么不同？

完成后再核对[参考答案](reference-answers.md#第-0-课)。

下一课：[跑出第一张收据](01-first-receipt.md)。
