---
name: "EvalLoop Studio"
version: "alpha"
description: "A dark verification bench where bounded AI attempts become inspectable evidence."
colors:
  surfacePrimary: "#08090a"
  surfaceSecondary: "#0f1011"
  surfaceElevated: "#191a1b"
  surfaceSoft: "#23252a"
  textPrimary: "#f7f8f8"
  textSecondary: "#d0d6e0"
  textTertiary: "#8a8f98"
  accentPrimary: "#7170ff"
  accentHover: "#828fff"
  statusSuccess: "#10b981"
  statusWarning: "#f59e0b"
  statusError: "#ef4444"
  statusInfo: "#60a5fa"
  surfacePrimaryLight: "#f7f8fb"
  surfaceSecondaryLight: "#ffffff"
  surfaceElevatedLight: "#f1f3f7"
  surfaceSoftLight: "#e8ebf2"
  textPrimaryLight: "#111318"
  textSecondaryLight: "#4b5565"
  textTertiaryLight: "#727987"
  borderDefaultLight: "#d8dde8"
  borderSubtleLight: "#e7eaf1"
  accentPrimaryLight: "#4f46e5"
  accentHoverLight: "#4338ca"
  statusSuccessLight: "#15803d"
  statusWarningLight: "#b45309"
  statusErrorLight: "#dc2626"
  statusInfoLight: "#2563eb"
typography:
  display:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "40px"
    fontWeight: 510
    lineHeight: 1.1
    letterSpacing: "0"
  h1:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "32px"
    fontWeight: 510
    lineHeight: 1.15
    letterSpacing: "0"
  h2:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "24px"
    fontWeight: 510
    lineHeight: 1.25
    letterSpacing: "0"
  h3:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "18px"
    fontWeight: 590
    lineHeight: 1.35
    letterSpacing: "0"
  bodyLarge:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.55
    letterSpacing: "0"
  body:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.55
    letterSpacing: "0"
  bodySmall:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.45
    letterSpacing: "0"
  caption:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "12px"
    fontWeight: 510
    lineHeight: 1.35
    letterSpacing: "0"
  mono:
    fontFamily: "Berkeley Mono, SFMono-Regular, Consolas, Liberation Mono, monospace"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "0"
spacing:
  space1: "4px"
  space2: "8px"
  space3: "12px"
  space4: "16px"
  space5: "20px"
  space6: "24px"
  space8: "32px"
  space10: "40px"
  space12: "48px"
rounded:
  sharp: "0px"
  compact: "4px"
components:
  goalForm:
    backgroundColor: "{colors.surfaceSecondary}"
    textColor: "{colors.textPrimary}"
    typography: "{typography.body}"
    padding: "{spacing.space5}"
    rounded: "{rounded.compact}"
  checkBuilder:
    backgroundColor: "{colors.surfaceElevated}"
    textColor: "{colors.textSecondary}"
    typography: "{typography.bodySmall}"
    padding: "{spacing.space4}"
    rounded: "{rounded.sharp}"
  runLedger:
    backgroundColor: "{colors.surfaceSecondary}"
    textColor: "{colors.textSecondary}"
    typography: "{typography.bodySmall}"
    padding: "{spacing.space4}"
    rounded: "{rounded.compact}"
  receiptTable:
    backgroundColor: "{colors.surfaceElevated}"
    textColor: "{colors.textSecondary}"
    typography: "{typography.mono}"
    padding: "{spacing.space3}"
    rounded: "{rounded.sharp}"
  statusBand:
    backgroundColor: "{colors.surfaceElevated}"
    textColor: "{colors.textPrimary}"
    typography: "{typography.bodySmall}"
    padding: "{spacing.space4}"
    rounded: "{rounded.sharp}"
  limitationsNotice:
    backgroundColor: "{colors.surfaceElevated}"
    textColor: "{colors.textSecondary}"
    typography: "{typography.bodySmall}"
    padding: "{spacing.space4}"
    rounded: "{rounded.sharp}"
---

# EvalLoop Studio Design System

## Overview

EvalLoop Studio 是一张安静、紧凑、可信的验证工作台。模型输出不是答案终点，
而是等待宿主验证器裁决的候选。产品的识别性视觉是“收据脊柱”：目标、预算、
每次尝试、逐条检查和最终状态沿一条清晰时间线展开，用户始终能追溯为什么停止。

根目录 `DESIGN.md` 是颜色、字体、字号和间距的唯一视觉令牌来源。本文件只把这些
令牌重组为 EvalLoop Studio 的产品语义。Carbon/IBM 仅用于参考高密度数据产品的
交互解剖，例如明确标签、表格语义、状态带和矩形控制；没有复制其蓝色、字体、
商标或品牌文案。

设计优先级依次为：证据可读性、操作边界可见性、键盘可达性、视觉氛围。任何
品牌令牌与 WCAG 2.2 AA 冲突时，以可访问性用法约束为准，并在下文记录偏差。

## Colors

### Authoritative palette

下表逐值保留根设计系统的明暗令牌。MVP 只实现暗色工作台；Light 列作为来源对照，
不构成已经实现或已经验收的浅色主题。

| Role | Token | Light | Dark | Product use |
| --- | --- | --- | --- | --- |
| Surface/primary | `--surface-primary` | `#f7f8fb` | `#08090a` | 页面背景 |
| Surface/secondary | `--surface-secondary` | `#ffffff` | `#0f1011` | 主面板、目标表单、运行账本 |
| Surface/elevated | `--surface-elevated` | `#f1f3f7` | `#191a1b` | 输入、检查行、收据行、状态带 |
| Surface/soft | `--surface-soft` | `#e8ebf2` | `#23252a` | 禁用控件、空状态底色 |
| Text/primary | `--text-primary` | `#111318` | `#f7f8f8` | 标题、关键结果 |
| Text/secondary | `--text-secondary` | `#4b5565` | `#d0d6e0` | 正文、表格内容 |
| Text/tertiary | `--text-tertiary` | `#727987` | `#8a8f98` | 帮助、时间与元数据 |
| Border/default | `--border-default` | `#d8dde8` | `rgba(255,255,255,0.08)` | 面板、输入边界 |
| Border/subtle | `--border-subtle` | `#e7eaf1` | `rgba(255,255,255,0.05)` | 表格分隔线 |
| Accent/primary | `--accent-primary` | `#4f46e5` | `#7170ff` | 主操作、链接、焦点 |
| Accent/hover | `--accent-hover` | `#4338ca` | `#828fff` | 悬停与按压反馈 |
| Status/success | `--status-success` | `#15803d` | `#10b981` | `PASSED`、通过检查 |
| Status/warning | `--status-warning` | `#b45309` | `#f59e0b` | `EXHAUSTED`、限制提示 |
| Status/error | `--status-error` | `#dc2626` | `#ef4444` | `FAILED`、错误检查 |
| Status/info | `--status-info` | `#2563eb` | `#60a5fa` | `DRAFT`、`QUEUED`、`RUNNING`、`INTERRUPTED` |

### WCAG 2.2 AA contrast contract

以下是生产界面允许作为文本使用的前景／背景组合。普通文本阈值是 4.5:1；本表
没有依赖“大字 3:1”例外。状态还必须同时显示完整英文状态和中文说明，不能只靠颜色。

<!-- contrast-contract -->
| Pair | Foreground | Background | Minimum |
| --- | --- | --- | --- |
| Primary page copy | `#f7f8f8` | `#08090a` | 4.5 |
| Primary panel copy | `#f7f8f8` | `#0f1011` | 4.5 |
| Primary elevated copy | `#f7f8f8` | `#191a1b` | 4.5 |
| Secondary panel copy | `#d0d6e0` | `#0f1011` | 4.5 |
| Secondary elevated copy | `#d0d6e0` | `#191a1b` | 4.5 |
| Tertiary metadata | `#8a8f98` | `#08090a` | 4.5 |
| Tertiary elevated metadata | `#8a8f98` | `#191a1b` | 4.5 |
| Disabled and empty copy | `#8a8f98` | `#23252a` | 4.5 |
| Accent link | `#7170ff` | `#08090a` | 4.5 |
| Accent panel link | `#7170ff` | `#0f1011` | 4.5 |
| Accent elevated link | `#7170ff` | `#191a1b` | 4.5 |
| Accent hover link | `#828fff` | `#08090a` | 4.5 |
| Primary button label | `#08090a` | `#7170ff` | 4.5 |
| Success status text | `#10b981` | `#0f1011` | 4.5 |
| Success elevated status text | `#10b981` | `#191a1b` | 4.5 |
| Warning status text | `#f59e0b` | `#0f1011` | 4.5 |
| Warning elevated status text | `#f59e0b` | `#191a1b` | 4.5 |
| Error status text | `#ef4444` | `#0f1011` | 4.5 |
| Error elevated status text | `#ef4444` | `#191a1b` | 4.5 |
| Informational status text | `#60a5fa` | `#0f1011` | 4.5 |
| Informational elevated status text | `#60a5fa` | `#191a1b` | 4.5 |

### Accessibility deviations and usage limits

- 根设计的 `rgba(113,112,255,0.24)` 只作为焦点光晕，不单独承担焦点识别；
  所有键盘焦点还要有 2px `#7170ff` 实线轮廓。
- 小号主按钮使用 `#08090a` 文本配 `#7170ff` 背景。禁止未经验证地改成白字，
  因为按钮标签必须继续满足 4.5:1。
- 暗色边框的半透明值只分隔表面，不作为文本或唯一状态信号。
- 浅色令牌原样保留以追踪来源，但 MVP 不提供主题切换；启用前必须另做完整对比度验收。
- `CANCELLED` 使用中性色文字、状态词和停止原因；状态含义不新增未经根设计授权的颜色。

## Typography

### Scale

| Level | Size | Weight | Line height | Tracking | Product use |
| --- | --- | --- | --- | --- | --- |
| Display | 40px | 510 | 1.1 | 0 | 页面标题 |
| H1 | 32px | 510 | 1.15 | 0 | 运行标题 |
| H2 | 24px | 510 | 1.25 | 0 | 主面板标题 |
| H3 | 18px | 590 | 1.35 | 0 | 检查组、尝试标题 |
| Body/lg | 17px | 400 | 1.55 | 0 | 首屏解释 |
| Body | 15px | 400 | 1.55 | 0 | 默认正文、表单值 |
| Body/sm | 13px | 400 | 1.45 | 0 | 表格与次级说明 |
| Caption | 12px | 510 | 1.35 | 0 | 标签、时间、预算元数据 |
| Mono | 13px | 400 | 1.5 | 0 | 候选文本、JSON、哈希和检查证据 |

### Font stacks and rules

- Primary: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont,
  "Segoe UI", sans-serif.
- Mono: "Berkeley Mono", "SFMono-Regular", Consolas, "Liberation Mono", monospace.
- 运行次数、耗时、状态计数使用 tabular numbers；候选内容保持可选择的纯文本。
- 正文不低于 13px，标签不低于 12px；200% 缩放时不截断控件或遮住状态。
- 中文目标与检查描述使用可伸缩列宽，禁止产生连续单字窄列；长令牌允许断行，
  候选和哈希区域允许水平滚动而不推动整页宽度。

## Layout

### Spacing and grid

所有间距来自 4px 基准：`--space-1` 4px、`--space-2` 8px、
`--space-3` 12px、`--space-4` 16px、`--space-5` 20px、
`--space-6` 24px、`--space-8` 32px、`--space-10` 40px、
`--space-12` 48px。

- 最大内容宽度 1440px；桌面为目标／检查工作区与运行账本的两列布局，收据区全宽。
- single column below 900px；字段按标签、控件、帮助信息顺序垂直排列。
- 表格在 1100px 以下置于带可见说明的横向滚动容器中；首列和表头保持语义，
  不把每个单元格重排成伪卡片。
- 主交互目标最小高度 48px，间距至少 8px；布局变化不能由模型输出长度触发跳动。
- 面板是页面级区域，不在面板内继续嵌套装饰卡片。检查行和收据行用色调与分隔线分组。

### Information order

1. 页面说明与始终可见的限制声明。
2. 目标、1–5 条检查和 1–5 次外层迭代预算。
3. 当前运行状态带与预算消耗。
4. 运行账本或单次运行详情。
5. 按时间排序的尝试收据及逐条验证证据。

窄屏保持同一阅读顺序，不依赖视觉列位传达先后关系。跳转链接允许键盘和读屏用户
直接进入主表单、当前状态和收据区域。

## Elevation & Depth

策略是克制的混合层次：暗色调变化负责大部分深度，细边框标明可操作区域，阴影只给
页面级主画布或真正覆盖内容的浮层。

| Level | Exact value | Usage |
| --- | --- | --- |
| Panel border | `1px solid var(--border-default)` | 目标表单、运行账本 |
| Subtle border | `1px solid var(--border-subtle)` | 检查行和收据表格分隔 |
| Panel shadow | `0 16px 60px rgba(0,0,0,0.22)` | 主画布，不用于嵌套行 |
| Focus halo | `0 0 0 3px rgba(113,112,255,0.24)` | 与 2px 实线轮廓同时使用 |

`--surface-primary` → `--surface-secondary` → `--surface-elevated` 的亮度递进必须先于
阴影。加载和轮询不产生漂浮卡片；状态更新只改变状态带内容和语义边线。

## Shapes

- 主面板与表单使用 4px 紧凑圆角；数据行、状态带、按钮和输入使用 0px 直角。
- 形状只有 `sharp: 0px` 与 `compact: 4px` 两级，不使用胶囊、超大圆角或装饰圆球。
- 输入以完整边框保证暗色可见性；聚焦时外加实线轮廓，不能只改底边颜色。
- 状态不使用圆点单独编码；若以后加入图标，图标必须是可访问 SVG，且旁边保留文本。

## Components

所有交互原语的状态词汇固定为：default, hover, active, focus-visible, disabled, loading, empty, error。
状态切换保持几何尺寸不变，错误消息与字段通过 `aria-describedby` 关联。

### Goal form

- **Structure**: 标题、目标可见标签、字符计数、帮助文本、外层迭代预算、提交操作。
- **Limits**: 目标 1–4,000 字符；迭代预算 1–5；单位与边界始终可见。
- **States**: 默认／悬停／按压／键盘焦点／禁用／提交中／空目标／字段错误全部有文本反馈。
- **Accessibility**: 不用 placeholder 代替标签；首次错误聚焦到错误摘要，再链接回字段。
- **Motion**: 120ms 按压反馈、180ms 状态变化；减少动态时为即时更新。

### Check builder

- **Structure**: 组标题、1–5 个编号检查行、类型选择、类型专属值、移除按钮、添加按钮。
- **Variants**: `contains`、`not_contains`、`min_chars`、`max_chars`、`valid_json`、
  `json_has_keys`；不提供 regex、URL、脚本或任意 Schema。
- **States**: 空状态解释如何添加第一条检查；达到 5 条时禁用添加并说明原因；
  类型切换后保持焦点并更新可见标签与帮助文字。
- **Accessibility**: 每行使用 `fieldset`/`legend`；移除按钮包含检查序号；错误按行汇总。
- **Motion**: 行出现／移除只淡入淡出，不动画高度；减少动态时无过渡。

### Run ledger

- **Structure**: 语义表格，列为运行 ID、目标摘要、状态、尝试／预算、创建时间、详情链接。
- **States**: 加载时显示文字；空状态给出创建入口；错误状态保留重试按钮；行悬停不改变布局。
- **Accessibility**: `caption` 解释排序；`th scope="col"`；链接文字包含运行摘要，
  状态单元格同时显示状态词与中文说明。
- **Motion**: 轮询更新不闪烁，不自动移动键盘焦点。

### Receipt table

- **Structure**: 尝试标题、生成结果类别、候选纯文本、用量、检查、期望、观察、结论。
- **Variants**: `GENERATED` 收据含候选和逐条证据；生成失败收据显示类型化失败类别，
  不伪造候选或检查结果。
- **States**: 收据一经持久化不提供编辑；空状态说明尚未发出模型请求；超长候选在 `pre` 中滚动。
- **Accessibility**: 表头有作用域；“通过／未通过”文本与颜色并存；候选绝不渲染为 HTML/Markdown。
- **Motion**: 新收据只做 180ms 不透明度变化，且不夺取焦点。

### Status band

- **Structure**: 完整状态词、中文解释、已用／总预算、下一步说明、允许时的取消按钮。
- **Semantics**: `role="status"` 仅播报重要状态变化；失败详情使用普通可导航内容，避免重复播报。
- **State mapping**: `DRAFT`、`QUEUED`、`RUNNING`、`PASSED`、`EXHAUSTED`、
  `FAILED`、`CANCELLED`、`INTERRUPTED` 都有固定文案和非颜色线索。
- **Motion**: 状态变化 180ms；`RUNNING` 不使用无限旋转器，以静态文字和预算计数表示进度。

### Limitations notice

- **Structure**: “能力边界”标题、一句结论、三条明确限制、指向教程的正文链接。
- **Required copy**: 声明式检查只能证明候选满足规则，不证明事实正确性或内容安全性；
  产品不执行代码、不修改文件、不访问网页或 MCP。
- **Placement**: 创建前始终可见；详情页在结果前重复一次，但不是嵌套卡片。
- **Accessibility**: 警示色与“能力边界”文字共同表达；正文链接默认有下划线。

### Global interaction and motion

- 按钮与输入：120ms `ease-out`；面板状态：180ms `ease-in-out`。
- 只动画 `opacity`、`transform`、`background-color`、`border-color`；不动画宽高、边距或位置。
- `@media (prefers-reduced-motion: reduce)` 关闭非必要过渡和位移，状态与焦点反馈仍立即出现。
- 轮询更新不能改变滚动位置、选中文本或当前焦点；隐藏页面时停止轮询，恢复可见后再继续。

## Do's and Don'ts

### Do

- 让每次成功、失败和停止都指向可读的不可变收据。
- 明确显示 1–5 次外层预算以及当前尝试号，单位永不省略。
- 使用宿主验证器的逐条事实，而不是模型自评语句作为状态依据。
- 保持候选为纯文本，使用 Jinja 自动转义和 DOM `textContent`。
- 为所有操作提供可见标签、`focus-visible` 轮廓、48px 目标和键盘顺序。
- 在 390px、768px、900px、1100px、1440px 宽度检查内容回流和表格滚动。
- 在减少动态模式下保留全部状态意义与操作反馈。

### Don't

- 不用颜色、图标、位置或动画单独表达 `PASSED`／`FAILED`／`RUNNING`。
- 不把限制声明藏进 tooltip、折叠区或页脚。
- 不嵌套卡片，不给每条检查和每张收据增加独立阴影。
- 不引入根设计之外的颜色、字号、字体或间距；需要新令牌时先更新本文件并重新验收。
- 不渲染候选 HTML/Markdown，不允许模型文本成为标签、属性或脚本。
- 不用无限动效暗示模型仍在工作，也不在轮询时重置焦点。
- 不把浅色来源令牌误称为已实现主题；必须经过独立 WCAG 和浏览器 QA 才能启用。
