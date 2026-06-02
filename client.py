from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from typing import Any

import httpx

from .config import DouyinReporterConfig
from .domain import DouyinVideo, dedupe_videos

TOKEN_URL = "https://open.douyin.com/oauth/client_token/"
VIDEO_SEARCH_URL = "https://open.douyin.com/dy_open_api/v2/search/video/"


class DouyinApiError(RuntimeError):
    pass


@dataclass(slots=True)
class TokenCache:
    access_token: str = ""
    expires_at: float = 0.0

    def valid(self, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        return bool(self.access_token and now < self.expires_at - 300)


@dataclass(slots=True)
class SearchResponse:
    videos: list[DouyinVideo]
    log_id: str = ""


class DouyinOpenApiClient:
    def __init__(
        self,
        config: DouyinReporterConfig,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.config = config
        self._client = client
        self._owns_client = client is None
        self._token_cache = TokenCache()
        self._last_request_at = 0.0

    async def close(self) -> None:
        if self._client and self._owns_client:
            await self._client.aclose()

    async def get_client_token(self) -> str:
        if self._token_cache.valid():
            return self._token_cache.access_token
        if not self.config.has_credentials:
            raise DouyinApiError("未配置抖音 client_key/client_secret。")

        response = await self._request(
            "POST",
            TOKEN_URL,
            json={
                "client_key": self.config.client_key,
                "client_secret": self.config.client_secret,
                "grant_type": "client_credential",
            },
            headers={"content-type": "application/json"},
            auth_request=True,
        )
        payload = response.json()
        data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        error_code = data.get("error_code", 0) if isinstance(data, dict) else 0
        if error_code not in {0, "0"}:
            message = (
                data.get("description")
                or payload.get("message")
                or "获取 client_token 失败。"
            )
            raise DouyinApiError(str(message))
        token = str(data.get("access_token") or data.get("client_token") or "").strip()
        if not token:
            raise DouyinApiError("抖音 token 响应缺少 access_token。")
        expires_in = _as_int(data.get("expires_in"), 7200)
        self._token_cache = TokenCache(
            access_token=token,
            expires_at=time.time() + max(expires_in, 300),
        )
        return token

    async def search_videos(
        self,
        *,
        keywords: list[str],
        max_results: int,
    ) -> SearchResponse:
        token = await self.get_client_token()
        videos: list[DouyinVideo] = []
        log_ids: list[str] = []

        for keyword in keywords:
            if len(videos) >= max_results:
                break
            cursor = 0
            search_id = ""
            while len(videos) < max_results:
                page_size = min(10, max_results - len(videos))
                payload = await self._search_page(
                    token=token,
                    keyword=keyword,
                    cursor=cursor,
                    count=page_size,
                    search_id=search_id,
                )
                log_id = str(payload.get("log_id") or "")
                if log_id:
                    log_ids.append(log_id)
                data = _extract_data(payload)
                raw_videos = data.get("video_list", [])
                if not isinstance(raw_videos, list):
                    raise DouyinApiError("抖音搜索响应 video_list 格式异常。")
                videos.extend(
                    video
                    for item in raw_videos
                    if isinstance(item, dict)
                    for video in [DouyinVideo.from_api(item)]
                    if video is not None
                )
                has_more = bool(data.get("has_more"))
                cursor = _as_int(data.get("cursor"), 0)
                search_id = str(data.get("search_id") or search_id)
                videos = dedupe_videos(videos)
                if not has_more or not raw_videos:
                    break

        return SearchResponse(videos=videos[:max_results], log_id=",".join(log_ids[:3]))

    async def _search_page(
        self,
        *,
        token: str,
        keyword: str,
        cursor: int,
        count: int,
        search_id: str = "",
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "keyword": keyword,
            "cursor": cursor,
            "count": count,
            "sort_type": self.config.sort_type,
            "publish_time": self.config.publish_time,
            "device_id": self.config.device_id or str(secrets.randbelow(10**18)),
        }
        if search_id:
            params["search_id"] = search_id

        response = await self._request(
            "GET",
            VIDEO_SEARCH_URL,
            params=params,
            headers={"access-token": token, "content-type": "application/json"},
        )
        payload = response.json()
        self._raise_for_api_error(payload)
        return payload

    async def _request(
        self,
        method: str,
        url: str,
        *,
        auth_request: bool = False,
        **kwargs: Any,
    ) -> httpx.Response:
        if not auth_request and self.config.rate_limit_seconds > 0:
            elapsed = time.monotonic() - self._last_request_at
            if elapsed < self.config.rate_limit_seconds:
                await _sleep(self.config.rate_limit_seconds - elapsed)
        client = self._client
        if client is None:
            client = httpx.AsyncClient(timeout=self.config.request_timeout)
            self._client = client
        try:
            response = await client.request(method, url, **kwargs)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise DouyinApiError(f"抖音接口 HTTP {exc.response.status_code}。") from exc
        except httpx.HTTPError as exc:
            raise DouyinApiError(f"抖音接口请求失败: {exc}") from exc
        finally:
            if not auth_request:
                self._last_request_at = time.monotonic()
        return response

    def _raise_for_api_error(self, payload: dict[str, Any]) -> None:
        data = payload.get("data")
        candidates = [payload]
        if isinstance(data, dict):
            candidates.append(data)
            nested = data.get("data")
            if isinstance(nested, dict):
                candidates.append(nested)
        for item in candidates:
            code = item.get("error_code") or item.get("err_no")
            if code in (None, 0, "0"):
                continue
            message = (
                item.get("description") or item.get("err_msg") or item.get("message")
            )
            raise DouyinApiError(str(message or f"抖音接口错误: {code}"))


async def _sleep(seconds: float) -> None:
    import asyncio

    await asyncio.sleep(seconds)


def _extract_data(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data")
    if not isinstance(data, dict):
        return {}
    nested = data.get("data")
    if isinstance(nested, dict):
        return nested
    return data


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
