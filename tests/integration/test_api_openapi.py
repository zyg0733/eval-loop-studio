from pathlib import Path
from typing import ClassVar

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, ConfigDict, Field

from eval_loop_studio.app import create_app
from eval_loop_studio.config import AppSettings


class SchemaReference(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    reference: str = Field(alias="$ref")


class JsonMediaType(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    schema_: SchemaReference = Field(alias="schema")


class OpenApiResponse(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    content: dict[str, JsonMediaType]


class OpenApiOperation(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    responses: dict[str, OpenApiResponse]


class OpenApiPath(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    get: OpenApiOperation | None = None
    post: OpenApiOperation | None = None


class OpenApiDocument(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)

    paths: dict[str, OpenApiPath]


def response_reference(response: OpenApiResponse) -> str:
    return response.content["application/json"].schema_.reference


@pytest.mark.anyio
async def test_run_routes_publish_exact_success_response_models(tmp_path: Path) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))

    # When
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        response = await client.get("/openapi.json")

    # Then
    document = OpenApiDocument.model_validate_json(response.content)
    collection = document.paths["/api/runs"]
    detail = document.paths["/api/runs/{run_id}"]
    start = document.paths["/api/runs/{run_id}/start"]
    cancel = document.paths["/api/runs/{run_id}/cancel"]
    assert collection.get is not None
    assert collection.post is not None
    assert detail.get is not None
    assert start.post is not None
    assert cancel.post is not None
    assert response_reference(collection.get.responses["200"]).endswith("/RunPage")
    assert response_reference(collection.post.responses["201"]).endswith("/RunDetail")
    assert response_reference(detail.get.responses["200"]).endswith("/RunDetail")
    assert response_reference(start.post.responses["202"]).endswith("/RunDetail")
    assert response_reference(cancel.post.responses["200"]).endswith("/RunDetail")
    assert response_reference(cancel.post.responses["202"]).endswith("/RunDetail")
