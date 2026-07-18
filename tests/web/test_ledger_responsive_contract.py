from pathlib import Path

from tests.web.visual_contract_helpers import exact_css_rule, rendered_probe

PROJECT = Path(__file__).parents[2]
STATIC = PROJECT / "src" / "eval_loop_studio" / "static"


def test_goal_column_has_a_flexible_cjk_safe_minimum_inside_local_scroll() -> None:
    # Given
    probe = rendered_probe("/")
    styles = (STATIC / "styles.css").read_text()

    # When
    headers = [attrs for tag, attrs in probe.start_tags if tag == "th"]
    goal_rule = exact_css_rule(styles, ".ledger-goal")
    scroll_rule = exact_css_rule(styles, ".table-scroll")

    # Then
    assert probe.headers == [
        "运行 ID",
        "目标摘要",
        "状态",
        "尝试 / 预算",
        "创建时间",
        "详情",
    ]
    assert ("class", "ledger-goal") in headers[1]
    assert "inline-size: 100%;" in goal_rule
    assert "min-inline-size: 24em;" in goal_rule
    assert "overflow-wrap: break-word;" in goal_rule
    assert "word-break: keep-all;" in goal_rule
    assert "overflow-wrap: anywhere;" not in goal_rule
    assert "min-width: 0;" in exact_css_rule(styles, ".panel")
    assert "min-width: 0;" in scroll_rule
    assert "max-width: 100%;" in scroll_rule
    assert "overflow-x: auto;" in scroll_rule
