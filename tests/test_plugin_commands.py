from __future__ import annotations

from dataclasses import dataclass

import pytest

from astrbot_plugin_douyin_reporter.client import SearchResponse
from astrbot_plugin_douyin_reporter.domain import DouyinVideo
from astrbot_plugin_douyin_reporter.main import make_plugin_for_tests

pytestmark = pytest.mark.asyncio


class FakeClient:
    async def search_videos(self, *, keywords: list[str], max_results: int):
        return SearchResponse(
            videos=[
                DouyinVideo(
                    item_id="200",
                    title="售假线索",
                    link="https://www.douyin.com/video/200",
                    nickname="测试作者",
                )
            ],
            log_id="log-200",
        )

    async def close(self) -> None:
        pass


@dataclass
class FakeEvent:
    text: str = ""
    sender_id: str = "admin"

    def __post_init__(self) -> None:
        self.result = None

    def set_result(self, result):
        self.result = result

    def get_sender_id(self):
        return self.sender_id

    def get_message_str(self):
        return self.text


async def test_scan_confirm_ignore_and_export_commands(tmp_path) -> None:
    plugin = make_plugin_for_tests(
        data_dir=tmp_path,
        config={
            "client_key": "key",
            "client_secret": "secret",
            "score_threshold": 0,
            "rate_limit_seconds": 0,
        },
        client=FakeClient(),
    )
    event = FakeEvent()
    await plugin.dy_scan(event, "售假")
    assert "已创建抖音复核任务" in event.result
    task_id = next(iter(plugin.store._tasks))

    task_event = FakeEvent()
    await plugin.dy_task(task_event, task_id)
    assert "售假线索" in task_event.result

    confirm_event = FakeEvent()
    await plugin.dy_confirm(confirm_event, task_id, 1, "人工确认")
    assert "人工确认" in confirm_event.result

    export_event = FakeEvent()
    await plugin.dy_export(export_event, task_id)
    assert "Markdown:" in export_event.result

    ignore_event = FakeEvent(text=f"dy_ignore {task_id} 1 后续不处理")
    await plugin.dy_ignore(ignore_event, task_id, 1)
    assert "已忽略" in ignore_event.result


async def test_scan_rejects_missing_credentials(tmp_path) -> None:
    plugin = make_plugin_for_tests(data_dir=tmp_path, client=FakeClient())
    event = FakeEvent()
    await plugin.dy_scan(event, "售假")
    assert "client_key" in event.result


async def test_reviewer_allowlist_blocks_sender(tmp_path) -> None:
    plugin = make_plugin_for_tests(
        data_dir=tmp_path,
        config={
            "client_key": "key",
            "client_secret": "secret",
            "reviewer_allowlist": ["admin"],
        },
        client=FakeClient(),
    )
    event = FakeEvent(sender_id="other")
    await plugin.dy_scan(event, "售假")
    assert "复核人员" in event.result
