"""Server-rendered HTML surface and owned static assets."""

from pathlib import Path
from typing import Final

from fastapi import APIRouter, FastAPI, HTTPException, status
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

_PACKAGE_DIRECTORY: Final = Path(__file__).parent
_TEMPLATE_DIRECTORY: Final = _PACKAGE_DIRECTORY / "templates"
_STATIC_DIRECTORY: Final = _PACKAGE_DIRECTORY / "static"
_PACKAGED_TUTORIAL_PATH: Final = _PACKAGE_DIRECTORY / "tutorial.md"
_SOURCE_TUTORIAL_PATH: Final = _PACKAGE_DIRECTORY.parents[1] / "docs" / "tutorial.md"
_TUTORIAL_PATH: Final = (
    _PACKAGED_TUTORIAL_PATH
    if _PACKAGED_TUTORIAL_PATH.is_file()
    else _SOURCE_TUTORIAL_PATH
)

_TEMPLATES = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIRECTORY),
    autoescape=select_autoescape(
        enabled_extensions=("html", "xml"),
        default_for_string=True,
        default=True,
    ),
    undefined=StrictUndefined,
)


def build_web_router(*, tutorial_path: Path | None = None) -> APIRouter:
    """Build schema-hidden HTML routes without owning application lifecycle."""
    router = APIRouter(include_in_schema=False)
    resolved_tutorial_path = _TUTORIAL_PATH if tutorial_path is None else tutorial_path

    @router.get("/", response_class=HTMLResponse)
    async def _index() -> HTMLResponse:
        template = _TEMPLATES.get_template("index.html")
        return HTMLResponse(
            template.render(
                title="新建验证运行",
                page="index",
                run_id="",
            )
        )

    _ = _index

    @router.get("/runs/{run_id}", response_class=HTMLResponse)
    async def _run(run_id: str) -> HTMLResponse:
        template = _TEMPLATES.get_template("run.html")
        return HTMLResponse(
            template.render(
                title="运行详情",
                page="run",
                run_id=run_id,
                candidate="",
            )
        )

    _ = _run

    @router.get("/tutorial", response_class=Response)
    def _tutorial() -> Response:
        try:
            content = resolved_tutorial_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tutorial is unavailable",
            ) from None
        return Response(content=content, media_type="text/markdown")

    _ = _tutorial
    return router


def install_web(app: FastAPI) -> None:
    """Install the HTML router and package-owned static asset mount."""
    app.include_router(build_web_router())
    app.mount(
        "/static",
        StaticFiles(directory=_STATIC_DIRECTORY, check_dir=True),
        name="static",
    )
