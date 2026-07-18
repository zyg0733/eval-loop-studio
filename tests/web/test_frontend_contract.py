from pathlib import Path
from unicodedata import normalize

PROJECT = Path(__file__).parents[2]
STATIC = PROJECT / "src" / "eval_loop_studio" / "static"
TEMPLATES = PROJECT / "src" / "eval_loop_studio" / "templates"


def test_script_builds_the_closed_six_check_payloads() -> None:
    script = (STATIC / "app.js").read_text()

    for kind in (
        "contains",
        "not_contains",
        "min_chars",
        "max_chars",
        "valid_json",
        "json_has_keys",
    ):
        assert f'"{kind}"' in script
    assert "checks.length < 1 || checks.length > 5" in script
    assert "normalizedCodePointLength(goal)" in script
    assert "maxIterations < 1 || maxIterations > 5" in script


def test_check_kind_reset_clears_numeric_keyboard_hint_before_branching() -> None:
    script = (STATIC / "app.js").read_text()
    reset = 'input.removeAttribute("inputmode");'
    numeric = 'input.inputMode = "numeric";'

    assert script.count(reset) == 1
    assert script.count(numeric) == 1
    assert script.index(reset) < script.index(numeric)


def test_decomposed_unicode_bounds_follow_the_api_nfc_contract() -> None:
    decomposed = "e\u0301" * 4_000
    script = (STATIC / "app.js").read_text()
    normalized_length_definition = (
        "const normalizedCodePointLength = (value) => "
        'Array.from(value.normalize("NFC")).length;'
    )

    assert len(decomposed) == 8_000
    assert len(normalize("NFC", decomposed)) == 4_000
    assert normalized_length_definition in script
    assert "codePointLength(" not in script
    assert "normalizedCodePointLength(goal)" in script
    assert "normalizedCodePointLength(value)" in script
    assert "normalizedCodePointLength(key)" in script
    assert "normalizedCodePointLength(goal.value)" in script


def test_script_uses_idempotent_create_start_and_safe_dom_writes() -> None:
    script = (STATIC / "app.js").read_text()

    assert '"/api/runs"' in script
    assert "`${apiRunPath(runId)}/start`" in script
    assert '"Idempotency-Key"' in script
    assert "crypto.randomUUID()" in script
    assert ".textContent" in script
    assert "setTextIfChanged(candidateOutput" in script
    assert "summarizeGoal" in script
    assert "Array.from(goal)" in script
    for forbidden in (
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "eval(",
        "Function(",
    ):
        assert forbidden not in script


def test_polling_is_recursive_bounded_and_lifecycle_aware() -> None:
    script = (STATIC / "app.js").read_text()

    assert "POLL_DELAY_MS = 750" in script
    assert "REQUEST_TIMEOUT_MS = 5000" in script
    assert "setTimeout" in script
    assert "setInterval" not in script
    assert "pollInFlight" in script
    assert "AbortController" in script
    assert "visibilitychange" in script
    assert "pagehide" in script
    assert "beforeunload" in script
    assert "document.hidden" in script
    assert "TERMINAL_STATES" in script
    assert "POLLING_STATES" in script
    assert "POLLING_STATES.has(lastRunState)" in script


def test_script_preserves_focus_and_explains_cooperative_cancel_race() -> None:
    script = (STATIC / "app.js").read_text()

    assert "remainingRows" in script
    assert "focusTarget?.focus()" in script
    assert "最终结果可能与完成发生竞争" in script
    assert "link.href = `#${targetId}`" in script
    assert "querySelector(\"#check-list [aria-invalid='true']\")" in script
    assert "data-check-error" in script
    assert "clonedError" in script
    assert "clearFieldError(value, clonedError)" in script
    assert "clearCheckSummary()" in script


def test_script_rejects_blank_numbers_and_invalidates_stale_poll_responses() -> None:
    script = (STATIC / "app.js").read_text()

    assert 'value === ""' in script
    assert "normalizedCodePointLength(value)" in script
    assert "normalizedCodePointLength(key)" in script
    assert "runRequestGeneration" in script
    assert "responseGeneration !== runRequestGeneration" in script
    assert "runRequestGeneration += 1" in script


def test_poll_refresh_preserves_receipt_focus_selection_and_live_region() -> None:
    script = (STATIC / "app.js").read_text()

    assert "timeline.replaceChildren()" not in script
    assert "article.dataset.attemptNo" in script
    assert "timeline.querySelector(`[data-attempt-no=" in script
    assert "setTextIfChanged(candidateOutput, candidateText)" in script
    assert "latestCandidate !== null" in script
    assert "setTextIfChanged(statusWord" in script
    assert "setTextIfChanged(description" in script
    assert "表格过宽时可横向滚动" in script


def test_poll_and_cancel_errors_explain_what_happens_next_without_raw_details() -> None:
    script = (STATIC / "app.js").read_text()
    poll_message = "暂时无法更新运行\uff0c当前内容可能已过期\uff1b系统会自动重试。"
    cancel_message = "取消请求未确认\uff0c请选择重试取消\uff1b页面状态将继续自动更新。"

    assert poll_message in script
    assert cancel_message in script
    assert "showRunError(error" not in script
    assert "showCancelError(error" not in script


def test_script_suspends_and_resumes_safely_across_bfcache() -> None:
    script = (STATIC / "app.js").read_text()

    assert 'addEventListener("pageshow"' in script
    assert "event.persisted" in script
    assert "pageSuspended" in script


def test_styles_follow_tokens_accessibility_and_responsive_contract() -> None:
    styles = (STATIC / "styles.css").read_text()

    assert "--surface-primary: #08090a" in styles
    assert "--accent-primary: #7170ff" in styles
    control_declaration = "--control-min-height: 48px;"
    assert styles.count(control_declaration) == 1
    assert "min-height: 48px" not in styles.replace(control_declaration, "")
    assert "min-height: var(--control-min-height)" in styles
    assert ":focus-visible" in styles
    assert "outline: 2px solid var(--accent-primary)" in styles
    assert "@media (max-width: 900px)" in styles
    assert "@media (max-width: 1100px)" in styles
    assert "@media (prefers-reduced-motion: reduce)" in styles
    assert "--layout-max: 1440px" in styles
    assert "overflow-x: auto" in styles
    assert "white-space: pre;" in styles
    assert ".ledger-panel td a" in styles
    assert ".wordmark" in styles
    assert ".panel + .panel" not in styles
    assert "\n    color var(--transition-press)" not in styles
    assert "url(" not in styles


def test_templates_and_assets_have_no_inline_or_external_execution_surface() -> None:
    contents = [path.read_text() for path in TEMPLATES.glob("*.html")]
    contents.extend(path.read_text() for path in STATIC.glob("*"))
    combined = "\n".join(contents)
    svg_namespace = 'xmlns="http://www.w3.org/2000/svg"'

    assert combined.count(svg_namespace) == 1
    assert "http://" not in combined.replace(svg_namespace, "")
    assert "https://" not in combined
    assert "<script>" not in combined
    assert "style=" not in combined
    assert "onerror=" not in combined
    assert "onclick=" not in combined
    favicon = (STATIC / "favicon.svg").read_text()
    assert "<script" not in favicon
    assert "href=" not in favicon
    assert "onload=" not in favicon
