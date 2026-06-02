from __future__ import annotations

from astrbot_plugin_douyin_reporter.config import DouyinReporterConfig


def test_config_clamps_ranges() -> None:
    config = DouyinReporterConfig.from_mapping(
        {
            "max_results": 999,
            "score_threshold": 2,
            "request_timeout": 0,
            "rate_limit_seconds": -1,
            "sort_type": 99,
            "publish_time": 99,
            "reviewer_allowlist": [" 123 ", ""],
        }
    )
    assert config.max_results == 100
    assert config.score_threshold == 1.0
    assert config.request_timeout == 1.0
    assert config.rate_limit_seconds == 0.0
    assert config.sort_type == 0
    assert config.publish_time == 0
    assert config.reviewer_allowed("123")
    assert not config.reviewer_allowed("456")
