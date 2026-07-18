from datetime import datetime
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.app import create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.domain import RunState
from eval_loop_studio.store import RunStore
from eval_loop_studio.store_models import (
    CancellationDisposition,
    CancellationResult,
    RunDetail,
    RunId,
)
from tests.integration.store_helpers import generated_receipt
from tests.integration.test_api_idempotency import valid_task


@pytest.mark.anyio
async def test_cancel_response_uses_the_cancel_transaction_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        created = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-cancel-snapshot"},
            json=valid_task().model_dump(mode="json"),
        )
        original = RunDetail.model_validate_json(created.content)
        requested_run = original.run.model_copy(
            update={"state": RunState.RUNNING, "cancel_requested": True}
        )
        snapshot_receipt = generated_receipt(
            requested_run,
            attempt_no=1,
            passed=False,
        )
        advanced_run = requested_run.model_copy(update={"state": RunState.CANCELLED})

        def cancel_snapshot(
            _store: RunStore,
            _run_id: RunId,
            *,
            cancelled_at: datetime,
        ) -> CancellationResult:
            _ = cancelled_at
            return CancellationResult(
                disposition=CancellationDisposition.REQUESTED,
                run=requested_run,
                attempts=(snapshot_receipt,),
            )

        def advanced_detail(_store: RunStore, _run_id: RunId) -> RunDetail:
            return RunDetail(run=advanced_run, attempts=())

        monkeypatch.setattr(RunStore, "cancel_run", cancel_snapshot)
        monkeypatch.setattr(RunStore, "get_run", advanced_detail)

        # When
        response = await client.post(f"/api/runs/{original.run.run_id}/cancel")

    # Then
    detail = RunDetail.model_validate_json(response.content)
    assert response.status_code == 202
    assert detail.run.state == RunState.RUNNING
    assert detail.run.cancel_requested is True
    assert detail.attempts == (snapshot_receipt,)
