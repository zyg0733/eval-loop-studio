import os
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

PROJECT = Path(__file__).parents[2]
TUTORIAL = PROJECT / "docs" / "tutorial.md"
WHEEL_ROUTE_CHECK = """
from fastapi import FastAPI
from fastapi.testclient import TestClient

from eval_loop_studio.web import install_web

app = FastAPI()
install_web(app)
response = TestClient(app).get("/tutorial")
assert response.status_code == 200, response.text
assert response.headers["content-type"].startswith("text/markdown")
assert response.text.startswith("# 用 Pydantic AI v2 落地 EvalLoop Studio")
"""


def _build_wheel(tmp_path: Path) -> Path:
    uv_executable = shutil.which("uv")
    assert uv_executable is not None
    distribution_directory = tmp_path / "dist"
    build = subprocess.run(  # noqa: S603
        (
            uv_executable,
            "build",
            "--wheel",
            "--out-dir",
            str(distribution_directory),
        ),
        cwd=PROJECT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr
    return next(distribution_directory.glob("*.whl"))


def test_built_wheel_contains_canonical_tutorial(tmp_path: Path) -> None:
    # Given / When
    wheel = _build_wheel(tmp_path)

    # Then
    with ZipFile(wheel) as archive:
        packaged_tutorial = archive.read("eval_loop_studio/tutorial.md").decode("utf-8")
    assert packaged_tutorial == TUTORIAL.read_text(encoding="utf-8")


def test_installed_wheel_serves_tutorial(tmp_path: Path) -> None:
    # Given
    wheel = _build_wheel(tmp_path)
    unpacked_wheel = tmp_path / "installed"
    with ZipFile(wheel) as archive:
        archive.extractall(unpacked_wheel)
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(unpacked_wheel)

    # When
    route_check = subprocess.run(  # noqa: S603
        (sys.executable, "-c", WHEEL_ROUTE_CHECK),
        cwd=tmp_path,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )

    # Then
    assert route_check.returncode == 0, route_check.stderr
