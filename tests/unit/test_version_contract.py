import re
from importlib.metadata import version
from pathlib import Path
from typing import Final

from eval_loop_studio import __version__

PROJECT: Final = Path(__file__).parents[2]
VERSION_LINE: Final = re.compile(r'^version = "([^"]+)"$', re.MULTILINE)
LOCKED_PROJECT: Final = re.compile(
    r'\[\[package\]\]\nname = "eval-loop-studio"\nversion = "([^"]+)"'
)


def test_release_version_matches_project_package_and_lock_metadata() -> None:
    # Given
    project_match = VERSION_LINE.search(
        (PROJECT / "pyproject.toml").read_text(encoding="utf-8")
    )
    lock_match = LOCKED_PROJECT.search(
        (PROJECT / "uv.lock").read_text(encoding="utf-8")
    )

    # When
    installed_version = version("eval-loop-studio")

    # Then
    assert project_match is not None
    assert lock_match is not None
    assert project_match.group(1) == "0.1.0"
    assert __version__ == project_match.group(1)
    assert installed_version == project_match.group(1)
    assert lock_match.group(1) == project_match.group(1)
