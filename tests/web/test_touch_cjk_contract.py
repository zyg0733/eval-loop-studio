from pathlib import Path

from tests.web.visual_contract_helpers import exact_css_rule

PROJECT = Path(__file__).parents[2]
STATIC = PROJECT / "src" / "eval_loop_studio" / "static"
TEMPLATES = PROJECT / "src" / "eval_loop_studio" / "templates"


def test_prose_links_use_the_control_height_without_changing_skip_links() -> None:
    # Given
    styles = (STATIC / "styles.css").read_text()
    index = (TEMPLATES / "index.html").read_text()
    run = (TEMPLATES / "run.html").read_text()

    # When
    link_rule = exact_css_rule(styles, ".limitations a,\n.error-summary a")

    # Then
    assert "display: inline-flex;" in link_rule
    assert "align-items: center;" in link_rule
    assert "min-height: var(--control-min-height);" in link_rule
    assert '<p><a href="/tutorial">阅读完整教程</a></p>' in index
    assert '<p><a href="/tutorial">阅读完整教程</a></p>' in run
    assert '<a id="run-error-action" href="/" hidden>返回新建运行</a>' in run
    assert ".skip-link" not in link_rule


def test_cjk_help_keeps_meaningful_phrases_and_error_copy_has_no_short_tail() -> None:
    # Given
    styles = (STATIC / "styles.css").read_text()
    script = (STATIC / "app.js").read_text()
    run = (TEMPLATES / "run.html").read_text()

    # When
    phrase_rule = exact_css_rule(styles, ".help-text__phrase")

    # Then
    assert "white-space: nowrap;" in phrase_rule
    assert '<span class="help-text__phrase">可横向滚动查看</span>' in run
    assert 'textElement("span", "每个键限 1-100 字符", "help-text__phrase")' in script
    assert (
        'const INVALID_FORM_COPY = "表单中有字段未通过检查。请修正标出的字段再提交。";'
        in script
    )
    assert (
        "提交表单。"
        not in script.split("const INVALID_FORM_COPY =", 1)[1].split(";", 1)[0]
    )
