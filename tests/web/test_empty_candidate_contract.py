from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from eval_loop_studio.web import install_web

PROJECT = Path(__file__).parents[2]
STATIC = PROJECT / "src" / "eval_loop_studio" / "static"
TEMPLATES = PROJECT / "src" / "eval_loop_studio" / "templates"


def test_generated_empty_candidate_has_a_distinct_focusable_text_state() -> None:
    script = (STATIC / "app.js").read_text()
    template = (TEMPLATES / "run.html").read_text()

    assert 'data-candidate-state="absent"' in template
    assert ">尚无候选</pre>" in template
    assert "candidate if candidate else" not in template
    assert 'const EMPTY_CANDIDATE_COPY = "候选为空字符串";' in script
    assert "let latestCandidate = null;" in script
    assert "attempt.candidate ||" not in script
    assert 'candidate === ""' in script
    assert 'candidate.dataset.candidateState = "generated-empty";' in script
    assert "candidate.tabIndex = 0;" in script
    assert "latestCandidate !== null" in script
    assert 'candidateOutput.dataset.candidateState = "absent";' in script
    assert 'candidateOutput.removeAttribute("tabindex");' in script
    assert "innerHTML" not in script


def test_pages_declare_a_csp_compatible_local_favicon() -> None:
    app = FastAPI()
    install_web(app)

    with TestClient(app) as client:
        page = client.get("/")
        favicon = client.get("/static/favicon.svg")

    assert '<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">' in (
        page.text
    )
    assert favicon.status_code == 200
    assert favicon.headers["content-type"].startswith("image/svg+xml")
