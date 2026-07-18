from pathlib import Path

from tests.web.visual_contract_helpers import exact_css_rule, js_block

PROJECT = Path(__file__).parents[2]
STATIC = PROJECT / "src" / "eval_loop_studio" / "static"
TEMPLATES = PROJECT / "src" / "eval_loop_studio" / "templates"
TUTORIAL = PROJECT / "docs" / "tutorial.md"


def test_home_mobile_phrases_use_only_local_semantic_nowrap() -> None:
    # Given
    index = (TEMPLATES / "index.html").read_text()
    styles = (STATIC / "styles.css").read_text()

    # When
    phrase_rule = exact_css_rule(styles, ".cjk-phrase")

    # Then
    assert '<span class="cjk-phrase">可检查</span>' in index
    assert '<span class="cjk-phrase">宿主验证器</span>' in index
    assert '<span class="cjk-phrase">网页或 MCP</span>' in index
    assert phrase_rule.strip() == "white-space: nowrap;"
    assert "overflow: hidden;" not in styles


def test_dynamic_error_summary_protects_required_copy_with_safe_dom() -> None:
    # Given
    script = (STATIC / "app.js").read_text()

    # When
    show_error = js_block(script, "const showFormError")

    # Then
    assert 'const INVALID_FORM_PHRASE = "表单中有字段未通过检查";' in script
    assert "const ERROR_SUMMARY_PHRASES = [INVALID_FORM_PHRASE," in script
    assert 'textElement("span", phrase, "cjk-phrase")' in show_error
    assert "document.createTextNode" in show_error
    assert "summary.replaceChildren(paragraph);" in show_error
    assert "innerHTML" not in show_error
    assert "insertAdjacentHTML" not in show_error


def test_raw_tutorial_uses_semantic_lines_for_mobile_cjk_phrases() -> None:
    # Given
    tutorial = TUTORIAL.read_text()
    lines = tutorial.splitlines()

    # When
    protected_lines = (
        "它不是成功证据。对应实现从纯函数",
        "身份、主张映射和局限集中记录在",
        "它们不是整个产品的外层循环预算。",
        "真实浏览器视觉与可访问性必须另行验收。",
        "也禁止提前声称浏览器门禁已经通过。",
    )

    # Then
    for expected in protected_lines:
        assert expected in lines
    assert not ({"\u00a0", "\u2060", "\ufeff"} & set(tutorial))
