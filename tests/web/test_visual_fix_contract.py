import re

from tests.web.visual_contract_helpers import (
    STATIC,
    exact_css_rule,
    js_block,
    rendered_probe,
    tag_position,
)


def test_receipt_scroll_is_owned_by_an_independent_css_rule() -> None:
    # Given
    styles = (STATIC / "styles.css").read_text()

    # When
    scroll_rule = exact_css_rule(styles, ".table-scroll")

    # Then
    assert "width: 100%;" in scroll_rule
    assert "min-width: 0;" in scroll_rule
    assert "max-width: 100%;" in scroll_rule
    assert "overflow-x: auto;" in scroll_rule
    assert "grid-template-columns: minmax(0, 1fr);" in exact_css_rule(
        styles, ".attempt-timeline"
    )
    assert "min-width: 0;" in exact_css_rule(styles, ".attempt")
    assert "--table-min-width: 900px;" in exact_css_rule(styles, ":root")
    for match in re.finditer(r"(?m)^\s*([^@{}][^{}]*)\{([^{}]*)\}", styles):
        selectors, declarations = match.groups()
        if re.search(r"(?<![-\w])(?:html|body)(?![-\w])", selectors):
            assert (
                re.search(
                    r"(?m)^\s*overflow(?:-[xy])?\s*:\s*hidden\s*;",
                    declarations,
                )
                is None
            )


def test_ledger_headers_and_dynamic_row_have_six_ordered_cells() -> None:
    # Given
    probe = rendered_probe("/")
    script = (STATIC / "app.js").read_text()

    # When
    render = js_block(script, "const renderRunList")
    row = render[render.index("page.items.forEach") : render.index("body.append(row)")]
    ordered_cells = (
        'row.append(textElement("td", run.run_id, "ledger-id ledger-nowrap"));',
        'row.append(textElement("td", goalSummary, "ledger-goal"));',
        """row.append(textElement("td", `${statusWord}\uff0c${statusText}`, \
"ledger-status ledger-nowrap"));""",
        """row.append(textElement("td", `${run.attempt_count} / \
${run.max_iterations} 次`, "ledger-budget ledger-nowrap"));""",
        """row.append(textElement("td", formatTime(run.created_at), \
"ledger-time ledger-nowrap"));""",
        "row.append(detailCell);",
    )

    # Then
    assert probe.headers == [
        "运行 ID",
        "目标摘要",
        "状态",
        "尝试 / 预算",
        "创建时间",
        "详情",
    ]
    assert row.count("row.append(") == 6
    assert [row.index(cell) for cell in ordered_cells] == sorted(
        row.index(cell) for cell in ordered_cells
    )
    link_text = 'const link = textElement("a", `查看“${goalSummary}”详情`);'
    accessible_text = 'link.setAttribute("aria-label", `查看“${goalSummary}”运行详情`);'
    assert row.index(link_text) < row.index("detailCell.append(link);")
    assert row.index(accessible_text) < row.index("detailCell.append(link);")


def test_candidate_empty_state_and_text_only_sink_are_exact() -> None:
    # Given
    probe = rendered_probe("/runs/123e4567-e89b-42d3-a456-426614174000")
    script = (STATIC / "app.js").read_text()

    # When
    candidate_attrs = dict(probe.candidate_attrs)
    attempts = js_block(script, "const renderAttempts")
    text_helper = js_block(script, "const textElement")

    # Then
    assert probe.candidate_text == "尚无候选"
    assert candidate_attrs["aria-labelledby"] == "candidate-title"
    assert candidate_attrs["data-candidate-state"] == "absent"
    assert "tabindex" not in candidate_attrs
    assert "element.textContent = text;" in text_helper
    assert 'const candidate = textElement("pre", candidateText);' in attempts
    assert 'attempt.candidate === ""' in attempts
    assert 'candidate.dataset.candidateState = "generated-empty";' in attempts
    assert attempts.index("latestCandidate !== null") < attempts.index(
        'candidateOutput.removeAttribute("tabindex");'
    )
    for dangerous_sink in (
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "document.write",
        "eval(",
        "Function(",
    ):
        assert dangerous_sink not in script


def test_poll_control_flow_stops_permanent_errors_and_retries_only_transient() -> None:
    # Given
    script = (STATIC / "app.js").read_text()

    # When
    poll = js_block(script, "const pollRun")
    permanent = js_block(script, "const showPermanentRunError")
    schedule = js_block(script, "const schedulePoll")
    retry = script[
        script.index("const isRetryableRequestError") : script.index(
            "const abortAllRequests"
        )
    ]

    # Then
    assert "PERMANENT_POLL_STATUSES = new Set([400, 404, 422])" in script
    assert "pollingStopped = true;" in permanent
    permanent_branch = "PERMANENT_POLL_STATUSES.has(error.status)"
    retry_branch = "isRetryableRequestError(error)"
    assert poll.index(permanent_branch) < poll.index(retry_branch)
    assert poll.count("showPermanentRunError(error);") == 2
    assert "finally" in poll
    assert "schedulePoll();" in poll
    assert schedule.index("pollingStopped") < schedule.index("window.setTimeout")
    for retryable in (
        "error instanceof RequestTimeoutError",
        "error instanceof TypeError",
        "error.status === 408",
        "error.status === 429",
        "error.status >= 500",
    ):
        assert retryable in retry


def test_valid_json_serialization_omits_value_while_value_checks_keep_it() -> None:
    # Given
    script = (STATIC / "app.js").read_text()

    # When
    read_check = js_block(script, "const readCheck")
    build_task = js_block(script, "const buildTask")
    valid_start = read_check.index('if (kind === "valid_json")')
    valid_end = read_check.index('if (kind === "json_has_keys")')
    valid_branch = read_check[valid_start:valid_end]

    # Then
    assert 'return { kind: "valid_json" };' in valid_branch
    assert "value:" not in valid_branch
    assert "return { kind, value };" in read_check
    assert 'return { kind: "json_has_keys", keys };' in read_check
    assert "rows.map((row, index) => readCheck(row, index + 1))" in build_task
    assert "return { goal, checks, max_iterations: maxIterations };" in build_task


def test_form_and_dynamic_check_dom_order_is_label_control_help() -> None:
    # Given
    probe = rendered_probe("/")
    script = (STATIC / "app.js").read_text()

    # When
    goal_order = (
        tag_position(probe, "label", "for", "goal"),
        tag_position(probe, "textarea", "id", "goal"),
        tag_position(probe, "p", "id", "goal-help"),
    )
    iteration_order = (
        tag_position(probe, "label", "for", "max-iterations"),
        tag_position(probe, "input", "id", "max-iterations"),
        tag_position(probe, "p", "id", "iterations-help"),
    )
    check_order = (
        tag_position(probe, "label", "for", "check-value-1"),
        tag_position(probe, "input", "id", "check-value-1"),
        tag_position(probe, "p", "id", "check-help-1"),
    )
    add_check = js_block(script, "const addCheckRow")

    # Then
    assert goal_order == tuple(sorted(goal_order))
    assert iteration_order == tuple(sorted(iteration_order))
    assert check_order == tuple(sorted(check_order))
    assert "first.cloneNode(true)" in add_check
    assert "insertBefore" not in add_check
    assert ".prepend(" not in add_check


def test_form_errors_and_heading_tokens_keep_the_design_contract() -> None:
    # Given
    script = (STATIC / "app.js").read_text()
    styles = (STATIC / "styles.css").read_text()

    # When
    global_h1 = exact_css_rule(styles, "h1")
    run_h1 = exact_css_rule(styles, ".run-heading h1")

    # Then
    assert "表单中有字段未通过检查。请修正标出的字段再提交。" in script
    assert (
        "创建或开始运行时发生错误。请检查表单内容和网络连接\uff0c然后再次提交表单。"
        in script
    )
    assert "text-wrap: pretty;" in exact_css_rule(styles, ".error-summary")
    assert "font-size: var(--type-display);" in global_h1
    assert "font-size: var(--type-h1);" in run_h1
