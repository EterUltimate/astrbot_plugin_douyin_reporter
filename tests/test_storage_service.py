from __future__ import annotations

import httpx
import pytest

from astrbot_plugin_douyin_reporter.client import DouyinOpenApiClient
from astrbot_plugin_douyin_reporter.service import DouyinEvidenceService
from astrbot_plugin_douyin_reporter.storage import EvidenceStore

pytestmark = pytest.mark.asyncio


class FakeClient(DouyinOpenApiClient):
    def __init__(self) -> None:
        self.closed = False

    async def search_videos(self, *, keywords: list[str], max_results: int):
        from astrbot_plugin_douyin_reporter.client import SearchResponse
        from astrbot_plugin_douyin_reporter.domain import DouyinVideo

        assert keywords == ["售假"]
        assert max_results == 10
        return SearchResponse(
            videos=[
                DouyinVideo(
                    item_id="100",
                    title="疑似售假",
                    link="https://www.douyin.com/video/100",
                )
            ],
            log_id="log-100",
        )


async def test_service_scan_confirm_ignore_and_export(tmp_path) -> None:
    store = EvidenceStore(tmp_path / "tasks.json")
    service = DouyinEvidenceService(
        client=FakeClient(),
        store=store,
        export_dir=tmp_path / "exports",
        max_results=10,
        score_threshold=0.0,
    )
    task = await service.scan(prompt="售假", created_by="admin")
    assert task.api_log_id == "log-100"
    assert len(task.candidates) == 1
    assert store.get(task.task_id) is not None

    task, report = service.confirm(
        task_id=task.task_id,
        index=1,
        reviewer_id="admin",
        reason="人工确认疑似售假",
    )
    assert "人工确认疑似售假" in report
    _, json_path, md_path = service.export(task.task_id)
    assert json_path.exists()
    assert md_path.exists()

    reloaded = EvidenceStore(tmp_path / "tasks.json")
    assert reloaded.get(task.task_id).confirmed_candidates()
