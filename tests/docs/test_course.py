import re
from pathlib import Path

PROJECT = Path(__file__).parents[2]
COURSE = PROJECT / "docs" / "course"
COURSE_INDEX = COURSE / "README.md"
README = PROJECT / "README.md"
TUTORIAL = PROJECT / "docs" / "tutorial.md"
FULLWIDTH_COLON = "\N{FULLWIDTH COLON}"
EN_DASH = "\N{EN DASH}"

CORE_LESSONS = (
    "00-prepare.md",
    "01-first-receipt.md",
    "02-task-and-verifier.md",
    "03-typed-agent.md",
    "04-capability-and-budgets.md",
    "05-outer-loop-and-ledger.md",
    "06-api-and-ui.md",
    "07-capstone.md",
)
ADVANCED_LESSONS = (
    "08-capability-lifecycle.md",
    "09-evals-and-observability.md",
    "10-durable-production.md",
)
LESSONS = CORE_LESSONS + ADVANCED_LESSONS
REFERENCE_PAGES = ("troubleshooting.md", "glossary.md")
REQUIRED_LESSON_SECTIONS = (
    "## 学习目标",
    "## 动手实验",
    "## 预期结果",
    "## 常见错误",
    "## 检查点",
)


def _relative_targets(document: str, base: Path) -> tuple[Path, ...]:
    targets: list[Path] = []
    for match in re.finditer(r"\[[^]]*\]\((<[^>]+>|[^)\s]+)", document):
        target = match.group(1).removeprefix("<").removesuffix(">")
        if target.startswith(("http://", "https://", "#")):
            continue
        clean_target = target.split("#", maxsplit=1)[0].split("?", maxsplit=1)[0]
        if clean_target:
            targets.append((base / clean_target).resolve())
    return tuple(targets)


def test_course_has_three_timeboxed_paths_and_clear_prerequisites() -> None:
    # Given
    index = COURSE_INDEX.read_text(encoding="utf-8")

    # When / Then
    for contract in (
        "30 分钟快速路线",
        "4\u20134.5 小时核心路线",
        "6.5\u20137 小时进阶路线",
        "Python 3.13",
        "无需 `OPENAI_API_KEY`",
        "完成定义",
        "课程地图",
    ):
        assert contract in index


def test_course_timeboxes_match_the_sum_of_lesson_estimates() -> None:
    # Given
    lesson_estimates: dict[str, tuple[int, int]] = {}
    for filename in LESSONS:
        document = (COURSE / filename).read_text(encoding="utf-8")
        match = re.search(
            rf"预计用时{FULLWIDTH_COLON}(\d+)(?:{EN_DASH}(\d+))? 分钟",
            document,
        )
        assert match is not None, filename
        minimum = int(match.group(1))
        maximum = int(match.group(2) or minimum)
        lesson_estimates[filename] = (minimum, maximum)

    # When
    core_total = tuple(
        sum(lesson_estimates[filename][position] for filename in CORE_LESSONS)
        for position in (0, 1)
    )
    advanced_total = tuple(
        sum(lesson_estimates[filename][position] for filename in LESSONS)
        for position in (0, 1)
    )

    # Then
    assert core_total == (235, 265)
    assert advanced_total == (385, 415)


def test_each_lesson_has_a_complete_hands_on_teaching_shape() -> None:
    # Given
    lessons = tuple(COURSE / filename for filename in LESSONS)

    # When / Then
    for lesson in lessons:
        document = lesson.read_text(encoding="utf-8")
        for section in REQUIRED_LESSON_SECTIONS:
            assert document.count(section) == 1, f"{lesson.name}: {section}"
        assert "预计用时" in document
        assert "```" in document


def test_course_links_resolve_inside_the_product() -> None:
    # Given
    documents = tuple(
        COURSE / filename for filename in (*LESSONS, *REFERENCE_PAGES, "README.md")
    )

    # When
    targets = tuple(
        target
        for document in documents
        for target in _relative_targets(
            document.read_text(encoding="utf-8"),
            document.parent,
        )
    )

    # Then
    assert targets
    assert all(target.is_relative_to(PROJECT) for target in targets)
    assert all(target.exists() for target in targets)


def test_course_commands_cover_the_real_learning_surfaces() -> None:
    # Given
    combined = "\n".join(
        (COURSE / filename).read_text(encoding="utf-8") for filename in LESSONS
    )

    # When / Then
    for command_or_symbol in (
        "uv sync --locked",
        "uv run uvicorn eval_loop_studio.app:create_app --factory",
        "uv run pytest -q tests/unit/test_domain.py tests/unit/test_verifier.py",
        "uv run pytest -q tests/unit/test_agent.py",
        "uv run pytest -q tests/unit/test_orchestrator.py",
        "uv run pytest -q tests/integration/test_store.py",
        "uv run pytest -q tests/integration/test_api.py",
        "Agent[RunDeps, AttemptOutput]",
        "UsageLimits",
        "FunctionModel",
        "starts_with",
        "先写失败测试",
        "AbstractCapability.for_run",
        "before_model_request",
        "pydantic_evals",
        "EqualsExpected",
        "test_transaction_atomicity.py",
    ):
        assert command_or_symbol in combined


def test_course_includes_troubleshooting_glossary_and_safe_boundaries() -> None:
    # Given
    troubleshooting = (COURSE / "troubleshooting.md").read_text(encoding="utf-8")
    glossary = (COURSE / "glossary.md").read_text(encoding="utf-8")
    combined = f"{troubleshooting}\n{glossary}"

    # When / Then
    for topic in (
        "端口已被占用",
        "数据库路径",
        "OPENAI_API_KEY",
        "Agent",
        "Capability",
        "内层循环",
        "外层循环",
        "收据",
        "Hooks",
        "Evals",
        "durable execution",
        "重放",
    ):
        assert topic in combined
    assert "不要输入秘密" in combined
    assert "不证明事实正确性或内容安全性" in combined


def test_course_uses_current_official_pydantic_learning_urls() -> None:
    # Given
    documents = tuple(COURSE.glob("*.md"))

    # When
    combined = "\n".join(path.read_text(encoding="utf-8") for path in documents)

    # Then
    for url in (
        "https://pydantic.dev/articles/pydantic-ai-v2",
        "https://pydantic.dev/docs/ai/core-concepts/agent/",
        "https://pydantic.dev/docs/ai/core-concepts/capabilities/",
        "https://pydantic.dev/docs/ai/core-concepts/hooks/",
        "https://pydantic.dev/docs/ai/evals/evals/",
        "https://pydantic.dev/docs/ai/evals/online-evaluation/",
        "https://pydantic.dev/docs/ai/integrations/durable_execution/overview/",
        "https://pydantic.dev/docs/ai/project/changelog/",
    ):
        assert url in combined


def test_readme_and_reference_tutorial_link_to_the_hands_on_course() -> None:
    # Given
    readme = README.read_text(encoding="utf-8")
    tutorial = TUTORIAL.read_text(encoding="utf-8")

    # When / Then
    assert "docs/course/README.md" in readme
    assert "course/README.md" in tutorial
    assert f"6.5{EN_DASH}7 小时进阶路线" in readme
    assert "Capability 生命周期" in tutorial
    assert "Pydantic Evals" in tutorial
    assert "Durable execution" in tutorial
