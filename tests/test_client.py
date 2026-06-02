from __future__ import annotations

import httpx
import pytest

from astrbot_plugin_douyin_reporter.client import (
    TOKEN_URL,
    VIDEO_SEARCH_URL,
    DouyinApiError,
    DouyinOpenApiClient,
)
from astrbot_plugin_douyin_reporter.config import DouyinReporterConfig

pytestmark = pytest.mark.asyncio


def _config() -> DouyinReporterConfig:
    return DouyinReporterConfig.from_mapping(
        {
            "client_key": "key",
            "client_secret": "secret",
            "rate_limit_seconds": 0,
            "device_id": "device-1",
        }
    )


async def test_token_is_cached_and_search_dedupes_videos() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if str(request.url) == TOKEN_URL:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "access_token": "token-1",
                        "expires_in": 7200,
                        "error_code": 0,
                    },
                    "message": "success",
                },
            )
        assert str(request.url).startswith(VIDEO_SEARCH_URL)
        assert request.headers["access-token"] == "token-1"
        assert request.url.params["keyword"] == "售假"
        assert request.url.params["device_id"] == "device-1"
        return httpx.Response(
            200,
            json={
                "log_id": "log-1",
                "data": {
                    "data": {
                        "cursor": 1,
                        "has_more": False,
                        "video_list": [
                            {
                                "item_id": "747",
                                "title": "疑似售假视频",
                                "nickname": "商家",
                                "link": "https://www.douyin.com/video/747",
                                "statistics": {"digg_count": 9},
                            },
                            {"item_id": "747", "title": "重复"},
                        ],
                    }
                },
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DouyinOpenApiClient(_config(), client=http)
        assert await client.get_client_token() == "token-1"
        response = await client.search_videos(keywords=["售假"], max_results=5)
        assert [video.item_id for video in response.videos] == ["747"]
        assert response.log_id == "log-1"

    token_calls = [call for call in calls if str(call.url) == TOKEN_URL]
    assert len(token_calls) == 1


async def test_api_error_is_normalized() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == TOKEN_URL:
            return httpx.Response(
                200,
                json={"data": {"access_token": "token-1", "expires_in": 7200}},
            )
        return httpx.Response(
            200,
            json={"data": {"error_code": 2190008, "description": "scope denied"}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DouyinOpenApiClient(_config(), client=http)
        with pytest.raises(DouyinApiError, match="scope denied"):
            await client.search_videos(keywords=["售假"], max_results=5)
