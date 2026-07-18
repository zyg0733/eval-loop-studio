# 安全策略

## 支持范围

EvalLoop Studio `0.1.x` 是本机单用户 alpha。维护者会尽力处理当前 `main` 分支和最新
`0.1.x` 版本中的安全问题；更早版本不提供安全更新承诺。

产品没有认证、用户隔离或 TLS，只允许绑定 `127.0.0.1`。把它直接暴露到公网不属于受支持
部署方式。

## 私密报告漏洞

请不要为未修复漏洞创建公开 Issue。使用 GitHub 的
[Private vulnerability reporting](https://github.com/zyg0733/eval-loop-studio/security/advisories/new)
提交复现步骤、影响范围、受影响版本和可行的缓解措施。

维护者目标是在 7 个自然日内确认收到报告，但这是一个没有付费支持或漏洞赏金计划的个人
alpha 项目，不能承诺固定修复时限。披露时间应在修复方案和使用者风险得到协调后确定。

普通错误、功能建议和不涉及未公开漏洞的安全加固建议，请使用公开 Issue。
