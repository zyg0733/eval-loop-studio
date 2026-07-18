# 课程检查点参考答案

请先独立写入[实验记录](lab-notebook-template.md)，再核对本页。这里给出判断依据，不提供第 7 课
综合作业的整份实现补丁。

## 第 0 课

1. 课程只承诺锁文件中的实现；未来版本可能改变签名、默认值或语义，需要独立迁移验证。
2. 默认 Demo 使用 `FunctionModel`，不访问真实提供商。
3. `uv sync --locked` 复现既有解析结果；升级命令会重新解析依赖，目标不同。

## 第 1 课

1. `PASSED` 由宿主 verifier 的逐条检查共同决定，模型只提供 candidate。
2. 固定 candidate 不含 `Grace`，唯一一次外层预算耗尽后进入 `EXHAUSTED`。
3. candidate 是待判断文本；检查收据中的 expected、observed 和 passed 才是成功证据。

## 第 2 课

1. 封闭判别联合让未知检查在输入边界失败，并让 verifier 的分支可以穷尽检查。
2. 不依赖。当前 verifier 只使用任务和规范化 candidate。
3. 它只证明 candidate 满足已声明规则，不证明事实正确、来源可靠或内容安全。

## 第 3 课

1. `RunDeps` 约束宿主依赖；`AttemptOutput` 约束模型运行结束时的结构化输出。
2. `GenerationContext` 被显式序列化成 JSON 用户消息时，模型才看到目标和检查。
3. Agent 保存稳定配置；每次 run 的任务和反馈不同，因此要创建新的不可变 deps。

## 第 4 课

1. 最多五次外层尝试；每次最多一次模型请求，所以最多五次请求。
2. Capability 不负责状态机、持久化、verifier、幂等或收据。
3. 框架能力不等于产品权限。启用 WebSearch 会改变工具、网络、成本和威胁模型合同。

## 第 5 课

1. 模型 I/O 在事务外；verifier 先产生检查事实，收据和状态随后在短事务中原子提交。
2. 只有 `RUNNING` 可继续。`PASSED`、`EXHAUSTED`、`FAILED`、`CANCELLED`、`INTERRUPTED`
   都是终态。
3. 响应返回后、提交前可能硬中断；提供商请求已发生，但 attempt 收据尚未提交。

## 第 6 课

1. 创建和开始是两个显式命令，便于审计、幂等和状态冲突处理。
2. 幂等键保护同一 endpoint/scope 下同一请求的重放；指纹防止同一键被误用于不同请求。
3. Demo 不需要模型网络；OpenAI 模式会向提供商发送目标、检查和有界失败反馈。

## 第 7 课

1. 领域合法性测试应最先暴露缺失的 `starts_with` 类型；verifier 测试保护判定语义。
2. 通过版本化迁移和旧 v1 fixture 升级测试处理；迁移失败必须保持原账本可恢复。
3. 是。新检查仍只证明前缀约束，不证明事实或安全。
4. 只有在真实页面分别观察通过和失败路径后，产品表面验收才完成。

## 第 8 课

1. Capability 保存可变状态时必须返回 per-run 实例；异步方法允许构造过程使用异步资源。
2. deferred instructions 由 `load_capability` 工具结果进入历史，因此可能出现在可见消息中。
3. `before_*` 正序，`after_*` 反序，`wrap_*` 按中间件方式嵌套。
4. 会破坏安全守卫生效时机、零工具限制和单请求预算。

## 第 9 课

1. Dataset 保存 Cases；experiment 用同一 task 执行它们；evaluator 比较实际结果并汇总报告。
2. 三条 case 只验证确定性函数与三条预期一致，没有调用或测量 OpenAI 模式。
3. 离线 eval 使用部署前策划数据；online evaluation 对预发布或生产调用后台采样。
4. 只有运行时宿主 verifier 可以写入本次运行的 `PASSED`。

## 第 10 课

1. 模型响应返回后到 `record_attempt()` 原子提交前。
2. API 键保护客户端命令；workflow event ID 保护工作流投递；业务键保护具体外部副作用。
3. 至少要保存步骤身份、模型请求状态/响应、attempt 身份和收据提交结果。
4. 认证、逐资源授权、TLS、tenant 数据隔离、秘密管理与配额都是典型上线阻断项；还需要
   保留/删除、备份恢复、迁移、脱敏遥测和 SLO 等控制。

## 第 11 课

1. 原始收据是历史事实；重放结果是新实现对同一输入的观察，二者不能互相覆盖。
2. task hash 覆盖 canonical task 字节；Capsule SHA-256 覆盖这次导出的整个 JSON 文件字节。
   两者都没有身份密钥，因此都不是数字签名。
3. verifier 版本、规范化规则、检查语义或序列化格式变化都可能造成 Diff。
4. 生成失败没有 candidate，不能按生成成功路径重跑 verifier；应保留并解释原失败收据。
