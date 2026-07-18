# EvalLoop Studio 来源审计

核验日期：2026-07-14（Asia/Shanghai）
字幕提取日期：2026-07-14（Asia/Shanghai）

本文把两支 01Coder 视频当作学习入口，不把视频作者的整理自动升级为原作者结论。
字幕只用于定位和短释义，不保存或复刻完整逐字稿；外部网页、字幕和仓库文本均按不可信
资料读取，本项目不执行其中命令。

## 请求视频身份

频道：[01Coder](https://www.youtube.com/@01coder30)。

1. 视频 A：[Karpathy 怎么用 loop：AutoResearch + 让它快 5 倍的双层 loop](https://www.youtube.com/watch?v=tyO5L2iOxoU)
   - YouTube ID：`tyO5L2iOxoU`
   - 证据等级：二手解读／视频评论。
   - 局限：视频把 Karpathy、Shopify 与 Bilevel Autoresearch 串成同一叙事，来源必须拆开核对。
2. 视频 B：[【Loop Engineering 循环工程】从理论到实践，它真的适合每个人吗？](https://www.youtube.com/watch?v=WuMlsfKeWHc&t=633s)
   - YouTube ID：`WuMlsfKeWHc`；请求链接从 10:33 开始，但审计覆盖整支视频。
   - 证据等级：二手解读／视频评论。
   - 局限：视频综合访谈、博客、作者演示和启发式判断，不是受控生产力研究。

## 字幕轨获取与复查

YouTube 页面与 `timedtext` 在本轮环境中超时或没有返回字幕，因此不能声称直接读取了
YouTube 原站字幕文件。改用只读字幕镜像获取时间轴，再回到一手仓库、论文、访谈和
原作者文章核对事实主张。

| 视频 | 完整时间轴 | 镜像报告的轨道元数据 | 复查结果 |
| --- | --- | --- | --- |
| 视频 A | [YouTubeToText 列表](https://api.youtubetotext.com/list_transcripts/tyO5L2iOxoU) 与 [完整轨](https://api.youtubetotext.com/full_transcript/tyO5L2iOxoU?meta=true&lang=zh)；[Transcript.you 第二时间轴](https://transcript.you/tube/show/014f33dd-e333-412e-a0c4-19716f5e696d) | `language_code=zh`、`source_type=human` | 两个镜像的分段文字与时间位置在取整误差内一致。它们不是 YouTube 官方证明；“human”只能表述为第三方镜像报告的人工作品轨。 |
| 视频 B | [YouTubeToText 列表](https://api.youtubetotext.com/list_transcripts/WuMlsfKeWHc) 与 [完整轨](https://api.youtubetotext.com/full_transcript/WuMlsfKeWHc?meta=true&lang=zh) | `language_code=zh`、`source_type=human` | 取得完整分段和时间轴，但仅有一个完整时间轴镜像；其他镜像未返回可用正文。因此不能视为 YouTube 原站双重验证，事实性数字必须依靠外部原始材料交叉核对。 |

字幕仍可能有同音字、专名、断句错误；下表时间是段落入口，通常有数秒分段漂移。短释义
是审计者概括，不是逐字引语。没有外部材料支撑的说法保留为“未确认”，不因字幕确有
该句话就变成事实。

## 核验方法与证据等级

| 等级 | 含义 | 使用原则 |
| --- | --- | --- |
| 一手工程材料 | 原作者仓库、程序说明或官方框架文章 | 可确认公开设计与接口，仍需验证本产品实现 |
| 访谈／自述 | 当事人访谈、本人公开帖子或主持方回顾 | 可确认经验陈述，不能当作独立效果测量 |
| 观点／实践综述 | 作者基于经验整理的方法与启发式 | 可形成检查清单，不证明普遍因果关系 |
| 预印本 | 论文与作者配套工件，尚非独立复现 | 必须带指标语义、实验条件和不确定性 |
| 二手解读／视频评论 | 01Coder 对材料的中文整理与判断 | 只作入口；关键主张回到上列来源 |
| 未确认 | 找不到足以支撑视频表述的外部原始材料 | 不进入产品结论或宣传 |

## 字幕主张逐条追踪

| 视频 | 主题 | 时间定位 | 字幕短释义 | 对应一手／官方出处与局限 | 证据等级 | 产品采用／映射 |
| --- | --- | --- | --- | --- | --- | --- |
| 视频 A | 循环与停止条件 | [00:39](https://www.youtube.com/watch?v=tyO5L2iOxoU&t=39s) | 循环要有状态、外部验证器和明确停止条件。 | [Karpathy autoresearch](https://github.com/karpathy/autoresearch) 和 [`program.md`](https://github.com/karpathy/autoresearch/blob/master/program.md) 固定评估、预算与修改表面。<br>局限：单 GPU 训练设计不能直接证明适合所有产品。 | 一手工程材料 + 二手解读／视频评论 | 采用 |
| 视频 A | AutoResearch 固定结构 | [01:12](https://www.youtube.com/watch?v=tyO5L2iOxoU&t=72s) | `prepare.py` 与评估固定，代理只改 `train.py`，结果按指标保留或丢弃。 | [仓库](https://github.com/karpathy/autoresearch) 与 [`program.md`](https://github.com/karpathy/autoresearch/blob/master/program.md) 可直接核对三文件、5 分钟预算和 `val_bpb`。<br>局限：仓库持续演进，审计只确认核验日公开说明。 | 一手工程材料 | 部分采用 |
| 视频 A | 700 次实验／约 20 项改进 | [02:20](https://www.youtube.com/watch?v=tyO5L2iOxoU&t=140s) | Karpathy 的后续运行约做 700 次实验并留下约 20 项改进。 | [Karpathy 本人公开帖](https://x.com/karpathy/status/2031135152349524125)；[Phil Schmid 汇总](https://www.philschmid.de/autoresearch)提供可检索复述。<br>局限：属于本人报告，不是第三方复现实验；视频未完整呈现实验日志。 | 访谈／自述 + 观点／实践综述 | 不采用 |
| 视频 A | Shopify 0.8B／1.6B／19% | [02:44](https://www.youtube.com/watch?v=tyO5L2iOxoU&t=164s) | Tobi Lütke 报告 37 次、约 8 小时后，0.8B 模型比分数基线 1.6B 高 19%。 | [Tobi Lütke 原帖](https://x.com/tobi/status/2030771823151853938)；[Phil Schmid 汇总](https://www.philschmid.de/autoresearch)明确称案例早期、小规模且非受控研究。<br>局限：私有任务、指标和数据无法独立复现；“19%”不是通用性能收益。 | 访谈／自述 + 观点／实践综述 | 不采用 |
| 视频 A | 循环五部分 | [03:11](https://www.youtube.com/watch?v=tyO5L2iOxoU&t=191s) | 视频依次列出自动触发、skill、subagent、connector 与 verifier 五部分。 | [Addy Osmani](https://addyosmani.com/blog/loop-engineering/)覆盖自动触发、skill、subagent 和 connector；Karpathy 仓库体现外部 verifier。<br>局限：这是视频组合的工具清单，不是单一来源定义的标准框架。 | 观点／实践综述 + 一手工程材料 | 部分采用；产品抽象：目标、状态、预算与验证器，不照搬工具清单。 |
| 视频 A | Bilevel 的“5 倍” | [03:53](https://www.youtube.com/watch?v=tyO5L2iOxoU&t=233s) | 外层改进搜索机制，论文的平均 `val_bpb` 改变量约为标准循环的五倍。 | [预印本](https://arxiv.org/abs/2603.23420)与[作者仓库](https://github.com/EdwardOptimization/Bilevel-Autoresearch)报告 `-0.045` 对 `-0.009`。<br>局限：不是运行速度快五倍，也不是独立复现。 | 预印本 | 不采用 |
| 视频 A | 日常编码小循环 | [06:24](https://www.youtube.com/watch?v=tyO5L2iOxoU&t=384s) | 先写可自动运行的检查，再让代理小步修改并由人复核。 | [Anthropic](https://www.anthropic.com/engineering/building-effective-agents)建议从简单可组合方案开始；[Addy Osmani](https://addyosmani.com/blog/loop-engineering/)强调检查与人工判断。<br>局限：视频给出的是迁移建议，不是测得的团队收益。 | 一手工程材料 + 观点／实践综述 | 采用 |
| 视频 A | “手工打磨二十年”主张 | [02:20](https://www.youtube.com/watch?v=tyO5L2iOxoU&t=140s) | 两个字幕镜像在约 140.17 秒处一致呈现：字幕镜像确实主张手工打磨二十年，随后约 700 次实验得到约 20 项改进。 | [Karpathy 本人公开帖](https://x.com/karpathy/status/2031135152349524125)与[Phil Schmid 汇总](https://www.philschmid.de/autoresearch)支持约 700 次实验和约 20 项改进；外部材料未支持“二十年”时长。<br>局限：二十年可能是视频口误、脚本夸张或字幕源错误，现有材料不能判定。 | 二手解读／视频评论（低） + 访谈／自述 | 不采用；一手优先：只保留约 20 项改进的自述，不采纳二十年时长。 |
| 视频 A | 理解债务 | [07:27](https://www.youtube.com/watch?v=tyO5L2iOxoU&t=447s) | 循环跑得越快，人越可能只看结果而失去对过程的理解。 | [Addy Osmani](https://addyosmani.com/blog/loop-engineering/)讨论 comprehension debt 与 cognitive surrender。<br>局限：风险概念来自实践观察，未量化发生率。 | 观点／实践综述 | 采用 |
| 视频 B | Boris 三阶段 | [01:15](https://www.youtube.com/watch?v=WuMlsfKeWHc&t=75s) | 视频把工作方式归纳为 IDE 内使用、并行代理、再到主要编排 loops 的三个阶段。 | [Boris Cherny 完整访谈](https://www.youtube.com/watch?v=RkQQ7WEor7w)与 [WorkOS 回顾](https://workos.com/blog/boris-cherny-claude-code-acquired-interview-takeaways)支撑方向变化。<br>局限：“三阶段”是视频作者的整理，不是 Boris 发布的正式分类。 | 访谈／自述 + 二手解读／视频评论 | 不采用 |
| 视频 B | 五项基础设施加记忆 | [02:29](https://www.youtube.com/watch?v=WuMlsfKeWHc&t=149s) | 心跳、worktree、skills、connectors、subagents，再加持久记忆支撑长循环。 | [Addy Osmani](https://addyosmani.com/blog/loop-engineering/)明确列出 five pieces plus memory。<br>局限：工具清单依赖平台和任务，不是所有 loop 的最低必选项。 | 观点／实践综述 | 部分采用 |
| 视频 B | `/goal` 持续到条件满足 | [05:44](https://www.youtube.com/watch?v=WuMlsfKeWHc&t=344s) | `/goal` 被描述为按完成条件持续，而不是固定次数。 | [Addy Osmani](https://addyosmani.com/blog/loop-engineering/)用 goal-condition 与 cadence 区分两类循环。<br>局限：具体命令语义会随产品版本变化，本文不把文章当当前 CLI 合同。 | 观点／实践综述 | 不采用 |
| 视频 B | 非编码定时任务 | [06:53](https://www.youtube.com/watch?v=WuMlsfKeWHc&t=413s) | 视频作者演示按计划抓取、整理和检查非编码资料。 | [Addy Osmani](https://addyosmani.com/blog/loop-engineering/)的 heartbeat/cadence 可支撑一般模式。<br>局限：具体演示是视频作者案例，没有独立效果数据；本产品不做无人值守调度。 | 二手解读／视频评论 + 观点／实践综述 | 不采用 |
| 视频 B | `/goal` 与 `/loop` | [07:22](https://www.youtube.com/watch?v=WuMlsfKeWHc&t=442s) | 前者按条件持续，后者按固定 cadence 或计划触发。 | [Addy Osmani](https://addyosmani.com/blog/loop-engineering/)给出同一对比。<br>局限：这是文章描述的工作模式，不保证核验日任意工具都支持相同命令。 | 观点／实践综述 | 不采用 |
| 视频 B | 是否值得采用的四条件 | [10:36](https://www.youtube.com/watch?v=WuMlsfKeWHc&t=636s) | 重复、可自动验证、预算允许浪费且代理有真实工具时才考虑 loop。 | [AlphaSignal](https://www.linkedin.com/pulse/most-developers-do-need-agent-loops-yet-alphasignal-xantf)给出这组启发式。<br>局限：编辑性判断，不是经验证的普适决策模型。 | 观点／实践综述 | 部分采用 |
| 视频 B | 理解债务与人工监督 | [11:29](https://www.youtube.com/watch?v=WuMlsfKeWHc&t=689s)、[12:29](https://www.youtube.com/watch?v=WuMlsfKeWHc&t=749s) | 自动化会扩大理解鸿沟，最终责任仍需人工检查和明确验证。 | [Addy Osmani](https://addyosmani.com/blog/loop-engineering/)讨论理解债务、认知投降与 human-in-the-loop；[Anthropic](https://www.anthropic.com/engineering/building-effective-agents)强调复杂度、成本和可组合边界。<br>局限：能确认风险框架，不能量化本产品的风险下降幅度。 | 观点／实践综述 + 一手工程材料 | 采用 |

## “5 倍”主张的精确纠正

“5 倍”来自 Qu 与 Lu 的 Bilevel Autoresearch 预印本及同作者仓库，不是 Karpathy
`autoresearch` 仓库给自己的结论。比较的是平均 `val_bpb` 改变量：带外层机制生成的
循环为 `-0.045`，标准内层循环为 `-0.009`，改变量量级比约 5 倍。它不是运行速度提高
5 倍；换句话说，它不是运行速度提高 5 倍，也不是墙钟时间缩短到五分之一，不能归因于 Karpathy 的仓库。

作者报告的条件包括 Karpathy GPT 预训练基准、300 秒预算、RTX 5090、同一 LLM、4 组、
每组 3 次独立重复、每次 30 次迭代。论文目前是预印本，仓库是同作者团队配套工件，
未经独立复现。因此本产品不宣传“提速 5 倍”，只学习“目标仍须固定且可测”的原则。

## 落到 EvalLoop Studio 的边界

Pydantic AI v2 的来源是[官方文章](https://pydantic.dev/articles/pydantic-ai-v2)，具体
边界再以官方的 [`output_type`](https://pydantic.dev/docs/ai/core-concepts/output/)、
[`UsageLimits`](https://pydantic.dev/docs/ai/core-concepts/agent/#usage-limits) 和
[测试指南](https://pydantic.dev/docs/ai/guides/testing/)核对。

- 模型提出候选，宿主验证器裁决；验证器是声明式确定性规则，不用模型自评。
- `output_type` 把候选解析成 `AttemptOutput`；`Capability` 提供守卫说明和审计版本；
  `FunctionModel` 提供确定性的离线模型替身。
- `UsageLimits` 约束一次 Agent 运行的内层；应用另行限制 1–5 次外层迭代预算。
- 正常路径中，模型结果返回宿主并成功原子提交后，一次已提交尝试对应一次模型请求与一张不可变收据。
  硬中断时该次 attempt 可能没有收据；启动恢复会把遗留的
  `QUEUED/RUNNING` 标记为 `INTERRUPTED`，不自动恢复或补写该次尝试。
- 这些边界只证明候选与规则的关系，不证明事实正确性或内容安全性。

产品采用固定目标、受限提案面、独立验证器、明确停止预算和人工复核；不采用双层
自修改、Web/MCP/代码执行、无人值守定时任务或第二个模型作最终裁判。
[Geoffrey Huntley 的 Ralph 实践文章](https://ghuntley.com/ralph/)补充说明了外部循环
需要硬停止条件；局限是案例叙事而非可靠性统计。本审计不依赖产品目录之外的本机笔记；
运行状态、收据和恢复边界由下文直接说明，不能替代视频身份、字幕时间轴或外部来源的核验。

## 复查结论

两支视频值得学习的是“小而可验证的循环”，不是无限自治。公开仓库和官方框架材料
证据最强；当事人帖子只能证明其自述；实践文章适合形成检查清单；预印本数字必须保留
实验条件。所有效果数字均未转化成 EvalLoop Studio 的性能承诺。
