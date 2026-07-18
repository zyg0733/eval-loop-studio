from fastapi import FastAPI
from fastapi.testclient import TestClient

from eval_loop_studio.web import install_web


def web_client() -> TestClient:
    app = FastAPI()
    install_web(app)
    return TestClient(app)


def test_index_is_a_semantic_csp_safe_workbench() -> None:
    response = web_client().get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    page = response.text
    assert '<html lang="zh-CN">' in page
    assert '<main id="main-content"' in page
    assert page.count("<h1") == 1
    assert '<label for="goal">' in page
    assert '<textarea id="goal"' in page
    assert 'minlength="1"' in page
    assert "maxlength=" not in page
    assert '<label for="max-iterations">' in page
    assert 'min="1"' in page
    assert 'max="5"' in page
    assert 'aria-describedby="check-limit-message"' in page
    assert "还可添加 4 条检查" in page
    assert 'aria-describedby="checks-help checks-error"' in page
    assert 'aria-describedby="check-help-1 check-error-1"' in page
    assert 'id="check-error-1"' in page
    assert "表格过宽时可横向滚动" in page
    assert "声明式检查不能证明事实正确性或内容安全性" in page
    assert '<a href="/tutorial">阅读完整教程</a>' in page
    assert "<caption>" in page
    assert 'scope="col"' in page
    assert '<script src="/static/app.js" defer></script>' in page
    assert '<link rel="stylesheet" href="/static/styles.css">' in page
    assert "<script>" not in page
    assert "style=" not in page


def test_run_page_exposes_status_budget_receipts_and_cancel_semantics() -> None:
    response = web_client().get("/runs/123e4567-e89b-42d3-a456-426614174000")

    assert response.status_code == 200
    page = response.text
    assert 'data-page="run"' in page
    assert 'data-run-id="123e4567-e89b-42d3-a456-426614174000"' in page
    assert 'role="status"' in page
    assert "已用 0 / 0 次尝试" in page
    assert 'id="cancel-run"' in page
    assert 'id="attempt-timeline"' in page
    assert 'id="candidate-output"' in page
    assert "能力边界" in page
    assert "不能证明事实正确性或内容安全性" in page
    assert "产品不执行代码\uff0c也不修改文件" in page
    assert "产品不访问网页或 MCP" in page
    assert page.count("<li>") == 3
    assert '<a href="/tutorial">阅读完整教程</a>' in page


def test_jinja_autoescape_keeps_hostile_path_literal_in_markup() -> None:
    response = web_client().get("/runs/%3Cimg%20src=x%20onerror=alert(1)%3E")

    assert response.status_code == 200
    assert "<img src=x onerror=alert(1)>" not in response.text
    assert "&lt;img src=x onerror=alert(1)&gt;" in response.text


def test_owned_static_assets_are_served_locally() -> None:
    client = web_client()

    stylesheet = client.get("/static/styles.css")
    script = client.get("/static/app.js")

    assert stylesheet.status_code == 200
    assert stylesheet.headers["content-type"].startswith("text/css")
    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]
