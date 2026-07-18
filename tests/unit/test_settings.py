from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError
from pydantic_ai import models
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_settings import SettingsError

from eval_loop_studio.agent import PydanticCandidateGenerator, build_candidate_generator
from eval_loop_studio.config import AppSettings
from eval_loop_studio.domain import RunState, TaskSpec
from eval_loop_studio.store_models import StoredRun


@pytest.fixture(autouse=True)
def disable_real_model_requests() -> Iterator[None]:
    with models.override_allow_model_requests(allow_model_requests=False):
        yield


def test_openai_mode_rejects_missing_server_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    monkeypatch.setenv("EVAL_LOOP_MODE", "openai")
    monkeypatch.delenv("EVAL_LOOP_OPENAI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    # When / Then
    with pytest.raises(ValidationError, match="openai runtime is not configured"):
        _ = AppSettings()


def test_openai_mode_reads_only_server_owned_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    monkeypatch.setenv("EVAL_LOOP_MODE", "openai")
    monkeypatch.setenv("EVAL_LOOP_OPENAI_MODEL", "gpt-5-mini")
    monkeypatch.setenv("OPENAI_API_KEY", "server-secret")

    # When
    settings = AppSettings()

    # Then
    assert settings.mode == "openai"
    assert settings.openai_model == "gpt-5-mini"
    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == "server-secret"
    assert "server-secret" not in repr(settings)


def test_openai_model_rejects_names_too_long_for_persisted_version_contract() -> None:
    # Given
    model_name = "m" * 101

    # When
    with pytest.raises(ValidationError) as error_info:
        _ = StoredRun(
            run_id="00000000-0000-4000-8000-000000000000",
            task=TaskSpec.model_validate(
                {
                    "goal": "Return JSON",
                    "checks": [{"kind": "valid_json"}],
                    "max_iterations": 1,
                }
            ),
            task_hash="a" * 64,
            state=RunState.DRAFT,
            app_version="0.1.0",
            model_version=AppSettings.model_validate(
                {
                    "mode": "openai",
                    "openai_model": model_name,
                    "OPENAI_API_KEY": "server-secret",
                }
            ).openai_model
            or "",
            verifier_version="deterministic-v1",
            created_at=datetime.now(UTC),
            cancel_requested=False,
        )

    # Then
    assert error_info.value.errors()[0]["loc"] == ("openai_model",)


def test_openai_model_accepts_exact_persisted_version_length_boundary() -> None:
    # Given
    model_name = "m" * 100

    # When
    settings = AppSettings.model_validate(
        {
            "mode": "openai",
            "openai_model": model_name,
            "OPENAI_API_KEY": "server-secret",
        }
    )

    # Then
    assert settings.openai_model == model_name


def test_demo_mode_starts_without_openai_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    monkeypatch.delenv("EVAL_LOOP_MODE", raising=False)
    monkeypatch.delenv("EVAL_LOOP_OPENAI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    # When
    settings = AppSettings()

    # Then
    assert settings.mode == "demo"
    assert settings.openai_model is None
    assert settings.openai_api_key is None


def test_settings_do_not_implicitly_load_dotenv(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Given
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("EVAL_LOOP_MODE", raising=False)
    monkeypatch.delenv("EVAL_LOOP_OPENAI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    dotenv_lines = (
        "EVAL_LOOP_MODE=openai",
        "EVAL_LOOP_OPENAI_MODEL=unrequested-model",
        "OPENAI_API_KEY=unrequested-secret",
        "",
    )
    dotenv = "\n".join(dotenv_lines)
    _ = (tmp_path / ".env").write_text(dotenv, encoding="utf-8")

    # When
    settings = AppSettings()

    # Then
    assert settings.mode == "demo"
    assert settings.openai_model is None
    assert settings.openai_api_key is None


@pytest.mark.parametrize(
    ("model", "key"),
    [("gpt-5-mini", None), (None, "server-secret")],
)
def test_openai_mode_rejects_each_partial_configuration(
    monkeypatch: pytest.MonkeyPatch,
    model: str | None,
    key: str | None,
) -> None:
    # Given
    monkeypatch.setenv("EVAL_LOOP_MODE", "openai")
    if model is None:
        monkeypatch.delenv("EVAL_LOOP_OPENAI_MODEL", raising=False)
    else:
        monkeypatch.setenv("EVAL_LOOP_OPENAI_MODEL", model)
    if key is None:
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    else:
        monkeypatch.setenv("OPENAI_API_KEY", key)

    # When / Then
    with pytest.raises(ValidationError, match="openai runtime is not configured"):
        _ = AppSettings()


def test_unknown_mode_is_refused_without_leaking_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    monkeypatch.setenv("EVAL_LOOP_MODE", "unknown")
    monkeypatch.setenv("OPENAI_API_KEY", "server-secret")

    # When
    with pytest.raises(SettingsError) as error_info:
        _ = AppSettings()

    # Then
    assert "server-secret" not in str(error_info.value)


@pytest.mark.anyio
async def test_openai_mode_builds_responses_client_with_sdk_retries_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    monkeypatch.setenv("EVAL_LOOP_MODE", "openai")
    monkeypatch.setenv("EVAL_LOOP_OPENAI_MODEL", "gpt-5-mini")
    monkeypatch.setenv("OPENAI_API_KEY", "server-secret")

    # When
    generator = build_candidate_generator(AppSettings())

    # Then
    assert isinstance(generator, PydanticCandidateGenerator)
    model = generator.model
    assert isinstance(model, OpenAIResponsesModel)
    assert model.model_name == "gpt-5-mini"
    assert model.client.max_retries == 0
    await generator.aclose()
