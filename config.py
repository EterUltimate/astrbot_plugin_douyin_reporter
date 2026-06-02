from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def _as_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off"}:
            return False
    return default


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


@dataclass(slots=True)
class DouyinReporterConfig:
    client_key: str = ""
    client_secret: str = ""
    max_results: int = 20
    score_threshold: float = 0.25
    request_timeout: float = 10.0
    rate_limit_seconds: float = 1.0
    model_provider: str = ""
    reviewer_allowlist: list[str] = field(default_factory=list)
    sort_type: int = 0
    publish_time: int = 0
    device_id: str = ""

    @classmethod
    def from_mapping(cls, raw: dict[str, Any] | None) -> DouyinReporterConfig:
        raw = raw or {}
        max_results = min(max(_as_int(raw.get("max_results"), 20), 1), 100)
        threshold = min(max(_as_float(raw.get("score_threshold"), 0.25), 0.0), 1.0)
        request_timeout = min(
            max(_as_float(raw.get("request_timeout"), 10.0), 1.0), 60.0
        )
        rate_limit_seconds = min(
            max(_as_float(raw.get("rate_limit_seconds"), 1.0), 0.0),
            60.0,
        )
        sort_type = _as_int(raw.get("sort_type"), 0)
        if sort_type not in {0, 1, 2}:
            sort_type = 0
        publish_time = _as_int(raw.get("publish_time"), 0)
        if publish_time not in {0, 1, 7, 180}:
            publish_time = 0

        return cls(
            client_key=str(raw.get("client_key", "") or "").strip(),
            client_secret=str(raw.get("client_secret", "") or "").strip(),
            max_results=max_results,
            score_threshold=threshold,
            request_timeout=request_timeout,
            rate_limit_seconds=rate_limit_seconds,
            model_provider=str(raw.get("model_provider", "") or "").strip(),
            reviewer_allowlist=_as_str_list(raw.get("reviewer_allowlist")),
            sort_type=sort_type,
            publish_time=publish_time,
            device_id=str(raw.get("device_id", "") or "").strip(),
        )

    @property
    def has_credentials(self) -> bool:
        return bool(self.client_key and self.client_secret)

    def reviewer_allowed(self, sender_id: str) -> bool:
        if not self.reviewer_allowlist:
            return True
        return sender_id in self.reviewer_allowlist
