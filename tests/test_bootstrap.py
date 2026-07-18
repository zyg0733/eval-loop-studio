from importlib import import_module
from pathlib import Path

import pytest
from pydantic import ValidationError

from eval_loop_studio import __version__
from eval_loop_studio.app import create_app
from eval_loop_studio.config import AppSettings


def test_package_imports_when_project_is_bootstrapped() -> None:
    # Given
    package_name = "eval_loop_studio"

    # When
    package = import_module(package_name)

    # Then
    assert package.__name__ == package_name


def test_app_factory_uses_typed_bootstrap_settings() -> None:
    # Given
    settings = AppSettings()

    # When
    app = create_app(settings)

    # Then
    assert app.title == "EvalLoop Studio"
    assert app.version == __version__
    assert settings.mode == "demo"
    assert settings.db_path == Path("var/eval-loop-studio.sqlite3")


def test_settings_reject_unknown_field() -> None:
    # Given
    unknown_settings = {"unexpected": "value"}

    # When / Then
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        _ = AppSettings.model_validate(unknown_settings)
