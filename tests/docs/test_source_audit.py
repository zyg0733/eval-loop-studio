from __future__ import annotations

import re
from pathlib import Path
from typing import Final
from urllib.parse import parse_qs, urlparse

PROJECT_ROOT: Final = Path(__file__).parents[2]
SOURCE_AUDIT_PATH: Final = PROJECT_ROOT / "docs" / "source-audit.md"
VIDEO_A: Final = "https://www.youtube.com/watch?v=tyO5L2iOxoU"
VIDEO_B: Final = "https://www.youtube.com/watch?v=WuMlsfKeWHc&t=633s"
CHANNEL: Final = "https://www.youtube.com/@01coder30"
FULLWIDTH_COLON: Final = "\N{FULLWIDTH COLON}"
FULLWIDTH_COMMA: Final = "\N{FULLWIDTH COMMA}"
FULLWIDTH_QUESTION: Final = "\N{FULLWIDTH QUESTION MARK}"
FULLWIDTH_SLASH: Final = "\N{FULLWIDTH SOLIDUS}"
FULLWIDTH_SEMICOLON: Final = "\N{FULLWIDTH SEMICOLON}"
REQUIRED_SOURCE_LINKS: Final = (
    "https://github.com/karpathy/autoresearch",
    "https://github.com/karpathy/autoresearch/blob/master/program.md",
    "https://arxiv.org/abs/2603.23420",
    "https://github.com/EdwardOptimization/Bilevel-Autoresearch",
    "https://www.youtube.com/watch?v=RkQQ7WEor7w",
    "https://workos.com/blog/boris-cherny-claude-code-acquired-interview-takeaways",
    "https://addyosmani.com/blog/loop-engineering/",
    "https://www.linkedin.com/pulse/most-developers-do-need-agent-loops-yet-alphasignal-xantf",
    "https://www.anthropic.com/engineering/building-effective-agents",
    "https://ghuntley.com/ralph/",
    "https://pydantic.dev/articles/pydantic-ai-v2",
    "https://x.com/tobi/status/2030771823151853938",
    "https://www.philschmid.de/autoresearch",
)

VIDEO_IDS: Final = {
    "视频 A": "tyO5L2iOxoU",
    "视频 B": "WuMlsfKeWHc",
}
EVIDENCE_GRADES: Final = (
    "一手工程材料",
    f"访谈{FULLWIDTH_SLASH}自述",
    f"观点{FULLWIDTH_SLASH}实践综述",
    "预印本",
    f"二手解读{FULLWIDTH_SLASH}视频评论",
    "未确认",
)
ADOPTION_STATUSES: Final = ("采用", "部分采用", "不采用", "未确认")


def _claim_mapping_rows(document: str) -> tuple[tuple[str, ...], ...]:
    section = document.split("## 字幕主张逐条追踪", maxsplit=1)[1]
    table = section.split("\n## ", maxsplit=1)[0]
    table_lines = [line for line in table.splitlines() if line.startswith("|")]
    return tuple(
        tuple(cell.strip() for cell in line.strip("|").split("|"))
        for line in table_lines[2:]
    )


def _claim_row(document: str, topic: str) -> tuple[str, ...]:
    matches = tuple(row for row in _claim_mapping_rows(document) if row[1] == topic)
    assert len(matches) == 1
    return matches[0]


def test_audit_identifies_requested_videos_channel_and_freshness() -> None:
    document = SOURCE_AUDIT_PATH.read_text(encoding="utf-8")

    assert f"核验日期{FULLWIDTH_COLON}2026-07-14" in document
    assert CHANNEL in document
    assert VIDEO_A in document
    assert VIDEO_B in document
    video_a_title = (
        f"Karpathy 怎么用 loop{FULLWIDTH_COLON}AutoResearch + 让它快 5 倍的双层 loop"
    )
    video_b_title = (
        "【Loop Engineering 循环工程】从理论到实践"
        f"{FULLWIDTH_COMMA}它真的适合每个人吗{FULLWIDTH_QUESTION}"
    )
    assert video_a_title in document
    assert video_b_title in document
    assert "不依赖产品目录之外的本机笔记" in document
    assert "运行状态、收据和恢复边界由下文直接说明" in document
    assert "不能替代" in document
    assert "Worlds-Fair-2026-Harness-Talks.md" not in document


def test_audit_contains_direct_links_evidence_grades_and_limits() -> None:
    document = SOURCE_AUDIT_PATH.read_text(encoding="utf-8")

    for link in REQUIRED_SOURCE_LINKS:
        assert link in document
    required_grades = (
        "一手工程材料",
        f"访谈{FULLWIDTH_SLASH}自述",
        f"观点{FULLWIDTH_SLASH}实践综述",
        "预印本",
    )
    for grade in required_grades:
        assert grade in document
    assert document.count("局限") >= 10
    assert not any(line.startswith("> ") for line in document.splitlines())


def test_audit_records_subtitle_track_provenance_and_limitations() -> None:
    document = SOURCE_AUDIT_PATH.read_text(encoding="utf-8")

    assert f"字幕提取日期{FULLWIDTH_COLON}2026-07-14" in document
    assert "api.youtubetotext.com" in document
    assert "transcript.you" in document
    assert document.count("language_code=zh") >= 2
    assert document.count("source_type=human") >= 2
    assert "第三方镜像报告的人工作品轨" in document
    assert "视频 B" in document
    assert "仅有一个完整时间轴镜像" in document
    assert "不能视为 YouTube 原站双重验证" in document


def test_each_subtitle_claim_has_video_time_evidence_and_adoption_status() -> None:
    document = SOURCE_AUDIT_PATH.read_text(encoding="utf-8")
    rows = _claim_mapping_rows(document)

    assert rows
    for row in rows:
        assert len(row) == 7
        video, _topic, timestamp, _paraphrase, _source, evidence, adoption = row
        assert video in VIDEO_IDS
        assert any(grade in evidence for grade in EVIDENCE_GRADES)
        assert adoption.split(FULLWIDTH_SEMICOLON, maxsplit=1)[0] in ADOPTION_STATUSES

        urls: tuple[str, ...] = tuple(
            match.group(0)
            for match in re.finditer(
                r"https://www\.youtube\.com/watch\?[^)]+", timestamp
            )
        )
        assert urls
        for url in urls:
            query = parse_qs(urlparse(url).query)
            assert query["v"] == [VIDEO_IDS[video]]
            assert query["t"][0].removesuffix("s").isdigit()


def test_mapping_covers_requested_video_topics_and_non_adopted_claims() -> None:
    document = SOURCE_AUDIT_PATH.read_text(encoding="utf-8")
    rows = _claim_mapping_rows(document)
    mapping_text = "\n".join(" | ".join(row) for row in rows)

    for topic in (
        f"700 次实验{FULLWIDTH_SLASH}约 20 项改进",
        f"Shopify 0.8B{FULLWIDTH_SLASH}1.6B{FULLWIDTH_SLASH}19%",
        "循环五部分",
        "日常编码小循环",
        "Boris 三阶段",
        "五项基础设施加记忆",
        "`/goal` 与 `/loop`",
        "非编码定时任务",
        "理解债务与人工监督",
    ):
        assert topic in mapping_text
    assert "二十年" in mapping_text
    assert "不采用" in mapping_text


def test_video_a_review_points_use_exact_timestamps_and_track_paraphrases() -> None:
    document = SOURCE_AUDIT_PATH.read_text(encoding="utf-8")

    twenty_year_row = _claim_row(document, "“手工打磨二十年”主张")
    assert twenty_year_row[2] == (
        "[02:20](https://www.youtube.com/watch?v=tyO5L2iOxoU&t=140s)"
    )
    assert "字幕镜像确实主张手工打磨二十年" in twenty_year_row[3]
    assert "约 20 项改进" in twenty_year_row[3]
    assert "外部材料未支持“二十年”时长" in twenty_year_row[4]
    assert "一手优先" in twenty_year_row[6]
    assert twenty_year_row[6].startswith("不采用")
    assert "t=164s" not in twenty_year_row[2]
    assert "字幕没有说" not in document
    assert "没有说手工打磨了二十年" not in document

    bilevel_row = _claim_row(document, "Bilevel 的“5 倍”")
    assert bilevel_row[2] == (
        "[03:53](https://www.youtube.com/watch?v=tyO5L2iOxoU&t=233s)"
    )
    assert "t=226s" not in bilevel_row[2]


def test_video_a_five_parts_preserve_subtitle_terms_and_product_mapping() -> None:
    document = SOURCE_AUDIT_PATH.read_text(encoding="utf-8")
    row = _claim_row(document, "循环五部分")
    paraphrase = row[3]
    product_mapping = row[6]

    assert f"| 产品采用{FULLWIDTH_SLASH}映射 |" in document
    for subtitle_term in ("自动触发", "skill", "subagent", "connector", "verifier"):
        assert subtitle_term in paraphrase
    for product_term in ("目标", "状态", "预算"):
        assert product_term not in paraphrase
        assert product_term in product_mapping
    assert "产品抽象" in product_mapping
    assert product_mapping.startswith(f"部分采用{FULLWIDTH_SEMICOLON}")


def test_five_times_claim_is_precisely_qualified() -> None:
    document = SOURCE_AUDIT_PATH.read_text(encoding="utf-8")

    assert "Qu 与 Lu" in document
    assert "-0.045" in document
    assert "-0.009" in document
    assert "val_bpb" in document
    assert "不是运行速度提高 5 倍" in document
    assert "未经独立复现" in document
    assert "不能归因于 Karpathy 的仓库" in document


def test_product_claim_mapping_preserves_framework_boundaries() -> None:
    document = SOURCE_AUDIT_PATH.read_text(encoding="utf-8")

    for concept in ("Capability", "output_type", "UsageLimits", "FunctionModel"):
        assert concept in document
    assert f"模型提出候选{FULLWIDTH_COMMA}宿主验证器裁决" in document
    assert "内层" in document
    assert "外层迭代预算" in document
    assert "不证明事实正确性或内容安全性" in document


def test_receipt_claim_acknowledges_hard_interruption_window() -> None:
    document = SOURCE_AUDIT_PATH.read_text(encoding="utf-8")

    assert "每次已发出的请求都留下不可变收据" not in document
    assert "模型结果返回宿主并成功原子提交后" in document
    assert "一次模型请求与一张不可变收据" in document
    assert "该次 attempt 可能没有收据" in document
    assert "QUEUED/RUNNING" in document
    assert "标记为 `INTERRUPTED`" in document
    assert "不自动恢复或补写该次尝试" in document
