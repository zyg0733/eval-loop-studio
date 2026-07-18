from collections.abc import Iterator

import pytest
from pydantic_ai import models

models.ALLOW_MODEL_REQUESTS = False


@pytest.fixture(autouse=True)
def deny_real_model_requests() -> Iterator[None]:
    with models.override_allow_model_requests(allow_model_requests=False):
        assert models.ALLOW_MODEL_REQUESTS is False
        yield
        assert models.ALLOW_MODEL_REQUESTS is False
