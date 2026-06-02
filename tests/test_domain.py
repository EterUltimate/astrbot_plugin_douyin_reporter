from __future__ import annotations

import json

from astrbot_plugin_douyin_reporter.domain import (
    CANDIDATE_STATUS_CONFIRMED,
    DouyinVideo,
    EvidenceTask,
    build_markdown_export,
    build_report_text,
    dedupe_videos,
    extract_keywords,
    mark_candidate,
    rank_videos,
)


def test_extract_keywords_dedupes_prompt_terms() -> None:
    assert extract_keywords("售假 售假 旅游骗局 价格欺诈") == [
        "售假",
        "旅游骗局",
        "价格欺诈",
    ]


def test_rank_videos_filters_and_orders_candidates() -> None:
    videos = [
        DouyinVideo(item_id="1", title="日本旅游骗局 避坑", nickname="旅行"),
        DouyinVideo(item_id="2", title="普通风景", nickname="摄影"),
    ]
    candidates = rank_videos(
        videos,
        prompt="日本旅游骗局",
        keywords=["日本", "旅游骗局"],
        threshold=0.25,
    )
    assert [candidate.video.item_id for candidate in candidates] == ["1"]
    assert candidates[0].matched_keywords == ["日本", "旅游骗局"]


def test_dedupe_videos_keeps_first_item() -> None:
    videos = [
        DouyinVideo(item_id="1", title="first"),
        DouyinVideo(item_id="1", title="second"),
        DouyinVideo(item_id="2", title="third"),
    ]
    assert [video.title for video in dedupe_videos(videos)] == ["first", "third"]


def test_mark_candidate_and_export_text() -> None:
    task = EvidenceTask.create(
        prompt="售假",
        keywords=["售假"],
        created_by="admin",
        candidates=[
            rank_videos(
                [DouyinVideo(item_id="1", title="疑似售假", link="https://x/1")],
                prompt="售假",
                keywords=["售假"],
                threshold=0.0,
            )[0]
        ],
    )
    candidate = mark_candidate(
        task,
        1,
        status=CANDIDATE_STATUS_CONFIRMED,
        reviewer_id="admin",
        reason="标题和视频内容疑似售假",
    )
    report = build_report_text(task, candidate)
    assert "本插件仅整理证据材料" in report
    assert "标题和视频内容疑似售假" in report
    markdown = build_markdown_export(task)
    assert "## 已确认候选" in markdown
    assert "疑似售假" in markdown


def test_task_round_trips_public_json() -> None:
    task = EvidenceTask.create(
        prompt="售假",
        keywords=["售假"],
        created_by="admin",
        candidates=[
            rank_videos(
                [
                    DouyinVideo(
                        item_id="1",
                        title="疑似售假",
                        raw={"secret": "not exported"},
                    )
                ],
                prompt="售假",
                keywords=["售假"],
                threshold=0.0,
            )[0]
        ],
    )
    payload = task.to_dict()
    assert "secret" not in json.dumps(payload, ensure_ascii=False)
    reloaded = EvidenceTask.from_dict(payload)
    assert reloaded.candidates[0].video.item_id == "1"
