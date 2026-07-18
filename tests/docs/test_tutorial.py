import re
from pathlib import Path

PROJECT = Path(__file__).parents[2]
README = PROJECT / "README.md"
DESIGN = PROJECT / "DESIGN.md"
TUTORIAL = PROJECT / "docs" / "tutorial.md"
DOCUMENT_PATHS = (README, DESIGN, *sorted((PROJECT / "docs").glob("*.md")))

CHAPTERS = (
    "为什么值得学 loop",
    "从视频回到一手出处",
    "产品边界与成功标准",
    "项目地图与数据流",
    "用 TaskSpec 锁住输入边界",
    "六种确定性检查",
    "规范化、哈希与可复算证据",
    "定义 typed Agent",
    "GenerationContext 是 JSON 用户消息",
    "Capability 的真实职责",
    "内层 UsageLimits",
    "外层迭代与停止",
    "SQLite 不可变收据",
    "运行状态机与取消恢复",
    "FastAPI JSON API",
    "Web UI 完整流程",
    "FunctionModel 确定性 Demo",
    "切换 OpenAI Responses",
    "测试与复查方法",
    "安全扩展路线图",
    "Capability 生命周期与 Hook 组合",
    "Pydantic Evals、运行时门槛与可观测性",
    "Durable execution、重放与生产边界",
)

OFFICIAL_URLS = (
    "https://pydantic.dev/articles/pydantic-ai-v2",
    "https://pydantic.dev/docs/ai/core-concepts/agent/",
    "https://pydantic.dev/docs/ai/core-concepts/dependencies/",
    "https://pydantic.dev/docs/ai/core-concepts/output/",
    "https://pydantic.dev/docs/ai/core-concepts/capabilities/",
    "https://pydantic.dev/docs/ai/core-concepts/hooks/",
    "https://pydantic.dev/docs/ai/core-concepts/agent/#usage-limits",
    "https://pydantic.dev/docs/ai/guides/testing/",
    "https://pydantic.dev/docs/ai/evals/evals/",
    "https://pydantic.dev/docs/ai/evals/online-evaluation/",
    "https://pydantic.dev/docs/ai/integrations/durable_execution/overview/",
    "https://pydantic.dev/docs/ai/project/changelog/",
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


def _invalid_relative_links(document: str, base: Path) -> tuple[Path, ...]:
    return tuple(
        path
        for path in _relative_targets(document, base)
        if not path.is_relative_to(PROJECT) or not path.exists()
    )


def test_tutorial_has_exact_progressive_twenty_three_chapter_contract() -> None:
    # Given
    tutorial = TUTORIAL.read_text()

    # When
    headings = tuple(re.findall(r"^## \d+\. (.+)$", tutorial, flags=re.MULTILINE))

    # Then
    assert headings == CHAPTERS
    assert tutorial.count("```mermaid") == 2


def test_every_relative_document_link_resolves() -> None:
    # Given
    documents = tuple((path, path.parent) for path in DOCUMENT_PATHS)

    # When
    invalid = tuple(
        path
        for document, base in documents
        for path in _invalid_relative_links(document.read_text(), base)
    )

    # Then
    assert invalid == ()


def test_broken_relative_link_fixture_is_rejected() -> None:
    # Given
    document = "阅读 [不存在的文件](missing.md)。"

    # When
    invalid = _invalid_relative_links(document, TUTORIAL.parent)

    # Then
    assert invalid == ((TUTORIAL.parent / "missing.md").resolve(),)


def test_existing_relative_link_outside_product_is_rejected() -> None:
    # Given
    document = "阅读 [产品外目录](..)。"

    # When
    invalid = _invalid_relative_links(document, PROJECT)

    # Then
    assert invalid == (PROJECT.parent.resolve(),)


def test_tutorial_records_exact_implementation_facts_and_dates() -> None:
    # Given
    tutorial_path = TUTORIAL

    # When
    tutorial = tutorial_path.read_text()

    # Then
    for fact in (
        "Agent[RunDeps, AttemptOutput]",
        "deps_type=RunDeps",
        "deps=RunDeps(context=context)",
        "typed deps 不会自动进入模型消息",
        "GenerationContext",
        "JSON 用户消息",
        "Capability 是本实现唯一的 instructions 来源",
        "FunctionModel 同时承担运行时 Demo 与测试替身",
        "candidate 可以是空字符串",
        "每次外层迭代最多发出一次模型请求",
        "来源审计日期: 2026-07-14",
        "官方文档复查日期: 2026-07-17",
        "pydantic-ai==2.9.0",
        "val_bpb",
        "不是速度提升 5 倍",
        "相对于启动命令的当前工作目录",
    ):
        assert fact in tutorial


def test_tutorial_links_all_required_official_pydantic_pages() -> None:
    # Given
    tutorial_path = TUTORIAL

    # When
    tutorial = tutorial_path.read_text()

    # Then
    for url in OFFICIAL_URLS:
        assert url in tutorial


def test_readme_contains_clean_uv_quick_start_and_runtime_boundaries() -> None:
    # Given
    readme_path = README

    # When
    readme = readme_path.read_text()

    # Then
    for command_or_fact in (
        "cd eval-loop-studio",
        "uv sync --locked",
        "uv run uvicorn eval_loop_studio.app:create_app --factory",
        "http://127.0.0.1:8000/",
        "EVAL_LOOP_MODE",
        "EVAL_LOOP_DB_PATH",
        "OPENAI_API_KEY",
        "EVAL_LOOP_OPENAI_MODEL",
        "uv run ruff format --check .",
        "uv run ruff check .",
        "uv run basedpyright",
        "uv run pytest -q",
        "SQLite",
        "无远程遥测",
        "零工具",
    ):
        assert command_or_fact in readme


def test_docs_do_not_contain_machine_paths_or_unsupported_success_claims() -> None:
    # Given
    document_paths = (README, TUTORIAL)

    # When
    combined = "\n".join(path.read_text() for path in document_paths)

    # Then
    for forbidden in (
        "/Users/",
        "file://",
        "5 倍提速",
        "速度提高 5 倍",
        "已经通过 Lighthouse",
        "浏览器 QA 已全部通过",
        "经过同行评审证明",
        "事实正确性得到保证",
        "内容安全性得到保证",
        "每次已发出的请求写入 SQLite 收据",
        "每个已发出的模型请求恰有一张",
    ):
        assert forbidden not in combined
