# 参与贡献

感谢你改进 EvalLoop Studio。这个项目优先保持“小而可验证的循环”：模型提出候选，宿主
验证器复算，SQLite 保存可审计收据。新增工具、联网、代码执行、多租户或无人值守能力会
改变威胁模型，提交实现前请先创建 Issue 讨论边界。

## 准备环境

需要 Python 3.13 和 `uv`：

```bash
uv sync --locked
```

默认测试只使用 `FunctionModel` 或受控替身，不需要模型密钥。不要把真实密钥、个人信息或
受监管数据写入测试、Issue、日志或示例数据库。

## 提交改动

1. 从小而独立的改动开始；大型行为或架构变化先创建 Issue。
2. 修复缺陷时先添加能复现问题的测试；测试应验证公开行为，而不是内部实现细节。
3. 同步更新相关教程、来源说明、API 合同和安全边界。
4. 在提交前运行：

```bash
uv run ruff format --check .
uv run ruff check .
uv run basedpyright
uv run pytest -q
uv build
```

5. Pull Request 应说明问题、设计取舍、验证证据和仍未覆盖的风险。

提交到本项目的贡献默认按 [Apache License 2.0](LICENSE) 第 5 节授权，除非贡献者明确以书面
方式标记为“Not a Contribution”。

未公开漏洞必须按 [SECURITY.md](SECURITY.md) 私密报告，不要放入公开 Issue 或 Pull Request。
