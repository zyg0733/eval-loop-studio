import tomllib
from pathlib import Path
from typing import ClassVar, Final

from pydantic import BaseModel, ConfigDict, Field

PROJECT: Final = Path(__file__).parents[2]
README: Final = PROJECT / "README.md"
ENV_EXAMPLE: Final = PROJECT / ".env.example"
GITIGNORE: Final = PROJECT / ".gitignore"
LICENSE: Final = PROJECT / "LICENSE"
SECURITY: Final = PROJECT / "SECURITY.md"
CONTRIBUTING: Final = PROJECT / "CONTRIBUTING.md"
CODE_OF_CONDUCT: Final = PROJECT / "CODE_OF_CONDUCT.md"
SUPPORT: Final = PROJECT / "SUPPORT.md"
CHANGELOG: Final = PROJECT / "CHANGELOG.md"
THIRD_PARTY_NOTICES: Final = PROJECT / "THIRD_PARTY_NOTICES.md"
PYPROJECT: Final = PROJECT / "pyproject.toml"


class ProjectAuthor(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    name: str


class DistributionMetadata(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    readme: str
    license_expression: str = Field(alias="license")
    license_files: tuple[str, ...] = Field(alias="license-files")
    authors: tuple[ProjectAuthor, ...]
    urls: dict[str, str]
    classifiers: tuple[str, ...]
    keywords: tuple[str, ...]


class PyProject(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    project: DistributionMetadata


def test_public_release_includes_license_and_maintainer_policies() -> None:
    # Given
    required_files = (
        LICENSE,
        SECURITY,
        CONTRIBUTING,
        CODE_OF_CONDUCT,
        SUPPORT,
        CHANGELOG,
        THIRD_PARTY_NOTICES,
    )

    # When
    missing = tuple(path.name for path in required_files if not path.is_file())

    # Then
    assert missing == ()
    assert "Apache License" in LICENSE.read_text(encoding="utf-8")
    assert "Version 2.0, January 2004" in LICENSE.read_text(encoding="utf-8")
    assert "security/advisories/new" in SECURITY.read_text(encoding="utf-8")


def test_distribution_metadata_identifies_public_project() -> None:
    # Given
    expected_urls = {
        "Homepage": "https://github.com/zyg0733/eval-loop-studio",
        "Repository": "https://github.com/zyg0733/eval-loop-studio.git",
        "Issues": "https://github.com/zyg0733/eval-loop-studio/issues",
        "Changelog": "https://github.com/zyg0733/eval-loop-studio/blob/main/CHANGELOG.md",
    }

    # When
    project = PyProject.model_validate(
        tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    ).project

    # Then
    assert project.readme == "README.md"
    assert project.license_expression == "Apache-2.0"
    assert project.license_files == ("LICENSE", "THIRD_PARTY_NOTICES.md")
    assert project.authors == (ProjectAuthor(name="zyg0733"),)
    assert project.urls == expected_urls
    assert "Development Status :: 3 - Alpha" in project.classifiers
    assert "pydantic-ai" in project.keywords


def test_env_example_is_safe_explicit_demo_configuration() -> None:
    # Given
    expected_demo_lines = {
        "EVAL_LOOP_MODE=demo",
        "EVAL_LOOP_DB_PATH=var/eval-loop-studio.sqlite3",
    }
    expected_provider_placeholders = {
        "# EVAL_LOOP_OPENAI_MODEL=",
        "# OPENAI_API_KEY=",
    }

    # When
    lines = set(ENV_EXAMPLE.read_text(encoding="utf-8").splitlines())

    # Then
    assert expected_demo_lines <= lines
    assert expected_provider_placeholders <= lines
    assert not any(
        line.startswith(("OPENAI_API_KEY=", "EVAL_LOOP_OPENAI_MODEL="))
        for line in lines
    )


def test_gitignore_covers_local_runtime_and_secret_artifacts() -> None:
    # Given
    required_patterns = {
        ".uv-cache/",
        ".DS_Store",
        "coverage.xml",
        ".env.*",
        "!.env.example",
        "*.sqlite*",
        "*.db*",
    }

    # When
    lines = GITIGNORE.read_text(encoding="utf-8").splitlines()

    # Then
    assert required_patterns <= set(lines)
    assert lines.index("!.env.example") > lines.index(".env.*")


def test_readme_states_release_local_security_and_provider_boundaries() -> None:
    # Given
    required_facts = (
        "0.1.0\N{FULLWIDTH LEFT PARENTHESIS}alpha\N{FULLWIDTH RIGHT PARENTHESIS}",
        "不会自动读取 `.env`",
        "uv run --env-file .env uvicorn",
        "没有认证",
        "仅供本机单用户",
        "禁止直接暴露到公网",
        "目标、确定性检查和上一轮未通过检查的反馈事实",
        "发送给 OpenAI",
        "eval-loop-studio.sqlite3-wal",
        "eval-loop-studio.sqlite3-shm",
        "确定性 Demo",
    )

    # When
    readme = README.read_text(encoding="utf-8")

    # Then
    for fact in required_facts:
        assert fact in readme
    assert "后续独立验收" not in readme
