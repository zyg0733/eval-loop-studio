from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

PROJECT_ROOT: Final = Path(__file__).parents[2]
DESIGN_PATH: Final = PROJECT_ROOT / "DESIGN.md"
REQUIRED_SECTIONS: Final = (
    "## Overview",
    "## Colors",
    "## Typography",
    "## Layout",
    "## Elevation & Depth",
    "## Shapes",
    "## Components",
    "## Do's and Don'ts",
)
REQUIRED_COMPONENTS: Final = (
    "goalForm:",
    "checkBuilder:",
    "runLedger:",
    "receiptTable:",
    "statusBand:",
    "limitationsNotice:",
)
ROOT_COLOR_VALUES: Final = (
    "#f7f8fb",
    "#08090a",
    "#ffffff",
    "#0f1011",
    "#f1f3f7",
    "#191a1b",
    "#e8ebf2",
    "#23252a",
    "#111318",
    "#f7f8f8",
    "#4b5565",
    "#d0d6e0",
    "#727987",
    "#8a8f98",
    "#d8dde8",
    "#e7eaf1",
    "#4f46e5",
    "#7170ff",
    "#4338ca",
    "#828fff",
    "#15803d",
    "#10b981",
    "#b45309",
    "#f59e0b",
    "#dc2626",
    "#ef4444",
    "#2563eb",
    "#60a5fa",
)
EXPECTED_TYPOGRAPHY_ROWS: Final = (
    ("Display", "40px", "510", "1.1", "0", "页面标题"),
    ("H1", "32px", "510", "1.15", "0", "运行标题"),
    ("H2", "24px", "510", "1.25", "0", "主面板标题"),
    ("H3", "18px", "590", "1.35", "0", "检查组、尝试标题"),
    ("Body/lg", "17px", "400", "1.55", "0", "首屏解释"),
    ("Body", "15px", "400", "1.55", "0", "默认正文、表单值"),
    ("Body/sm", "13px", "400", "1.45", "0", "表格与次级说明"),
    ("Caption", "12px", "510", "1.35", "0", "标签、时间、预算元数据"),
    ("Mono", "13px", "400", "1.5", "0", "候选文本、JSON、哈希和检查证据"),
)
type ContrastPair = tuple[str, str, str, float]


def _front_matter(document: str) -> str:
    parts = document.split("---", maxsplit=2)
    assert len(parts) == 3, "DESIGN.md must contain two YAML fences"
    assert parts[0].strip() == "", "YAML front matter must begin on line one"
    return parts[1]


def _relative_luminance(hex_color: str) -> float:
    channels = tuple(int(hex_color[index : index + 2], 16) / 255 for index in (1, 3, 5))
    linear = tuple(
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    )
    red, green, blue = linear
    return (0.2126 * red) + (0.7152 * green) + (0.0722 * blue)


def _contrast_ratio(foreground: str, background: str) -> float:
    lighter, darker = sorted(
        (_relative_luminance(foreground), _relative_luminance(background)),
        reverse=True,
    )
    return (lighter + 0.05) / (darker + 0.05)


def _contrast_pairs(document: str) -> tuple[ContrastPair, ...]:
    pairs: list[ContrastPair] = []
    for line in document.splitlines():
        columns = tuple(column.strip().strip("`") for column in line.split("|")[1:-1])
        if (
            len(columns) == 4
            and columns[1].startswith("#")
            and columns[2].startswith("#")
            and columns[3] in ("4.5", "3.0")
        ):
            pairs.append((columns[0], columns[1], columns[2], float(columns[3])))
    return tuple(pairs)


def _assert_contrast_contract(document: str) -> None:
    pairs = _contrast_pairs(document)
    assert len(pairs) >= 8, "document at least eight production text pairings"
    for label, foreground, background, minimum in pairs:
        ratio = _contrast_ratio(foreground, background)
        assert ratio >= minimum, f"{label}: {ratio:.2f}:1 is below {minimum:.1f}:1"


def _typography_rows(document: str) -> tuple[tuple[str, ...], ...]:
    typography = document.split("## Typography", maxsplit=1)[1]
    scale = typography.split("### Font stacks and rules", maxsplit=1)[0]
    rows: list[tuple[str, ...]] = []
    for line in scale.splitlines():
        if line.startswith("| "):
            columns = tuple(column.strip() for column in line.split("|")[1:-1])
            if columns[0] not in ("Level", "---"):
                rows.append(columns)
    return tuple(rows)


def test_design_document_has_conformant_front_matter_and_section_order() -> None:
    document = DESIGN_PATH.read_text(encoding="utf-8")
    front_matter = _front_matter(document)

    for key in ("name:", "version:", "description:", "colors:", "typography:"):
        assert key in front_matter
    for key in ("spacing:", "rounded:", "components:"):
        assert key in front_matter

    positions = tuple(document.index(section) for section in REQUIRED_SECTIONS)
    assert positions == tuple(sorted(positions))


def test_design_document_preserves_root_tokens_and_product_components() -> None:
    document = DESIGN_PATH.read_text(encoding="utf-8")

    for value in ROOT_COLOR_VALUES:
        assert value in document
    for value in ("4px", "8px", "12px", "16px", "20px", "24px", "32px", "40px", "48px"):
        assert value in document
    for component in REQUIRED_COMPONENTS:
        assert component in _front_matter(document)

    assert "Inter, ui-sans-serif, system-ui" in document
    assert '"Berkeley Mono", "SFMono-Regular", Consolas' in document
    required_states = (
        "default, hover, active, focus-visible, disabled, loading, empty, error"
    )
    assert required_states in document
    assert "prefers-reduced-motion" in document
    assert "single column below 900px" in document


def test_typography_table_preserves_exact_root_mapping() -> None:
    rows = _typography_rows(DESIGN_PATH.read_text(encoding="utf-8"))

    assert all(len(row) == 6 for row in rows)
    assert rows == EXPECTED_TYPOGRAPHY_ROWS


def test_documented_text_pairs_meet_wcag_22_aa() -> None:
    _assert_contrast_contract(DESIGN_PATH.read_text(encoding="utf-8"))


def test_inaccessible_pair_is_rejected_in_temporary_copy(tmp_path: Path) -> None:
    document = DESIGN_PATH.read_text(encoding="utf-8")
    injected_pair = "| Injected failure | `#777777` | `#888888` | 4.5 |"
    broken = document.replace(
        "<!-- contrast-contract -->",
        f"<!-- contrast-contract -->\n{injected_pair}",
    )
    temporary_design = tmp_path / "DESIGN.md"
    _ = temporary_design.write_text(broken, encoding="utf-8")

    with pytest.raises(AssertionError, match="Injected failure"):
        _assert_contrast_contract(temporary_design.read_text(encoding="utf-8"))


def test_malformed_front_matter_is_rejected() -> None:
    with pytest.raises(AssertionError, match="two YAML fences"):
        _ = _front_matter("name: malformed\n## Overview\n")
