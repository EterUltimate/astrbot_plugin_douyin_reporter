from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

TASK_STATUS_OPEN = "open"
TASK_STATUS_REVIEWED = "reviewed"
CANDIDATE_STATUS_NEEDS_REVIEW = "needs_review"
CANDIDATE_STATUS_CONFIRMED = "confirmed"
CANDIDATE_STATUS_IGNORED = "ignored"

WORD_RE = re.compile(r"[\w\u4e00-\u9fff]+", re.UNICODE)


@dataclass(slots=True)
class DouyinVideo:
    item_id: str
    title: str = ""
    link: str = ""
    nickname: str = ""
    avatar: str = ""
    cover: str = ""
    create_time: int | None = None
    duration: int | None = None
    digg_count: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> DouyinVideo | None:
        item_id = str(raw.get("item_id") or raw.get("aweme_id") or "").strip()
        if not item_id:
            return None
        stats = raw.get("statistics") if isinstance(raw.get("statistics"), dict) else {}
        return cls(
            item_id=item_id,
            title=str(raw.get("title") or raw.get("desc") or "").strip(),
            link=str(raw.get("link") or "").strip()
            or f"https://www.douyin.com/video/{item_id}",
            nickname=str(raw.get("nickname") or "").strip(),
            avatar=str(raw.get("avatar") or "").strip(),
            cover=str(raw.get("cover") or "").strip(),
            create_time=_optional_int(
                raw.get("create_time") or raw.get("publish_time")
            ),
            duration=_optional_int(raw.get("duration")),
            digg_count=_optional_int(stats.get("digg_count")),
            raw=raw,
        )

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "title": self.title,
            "link": self.link,
            "nickname": self.nickname,
            "avatar": self.avatar,
            "cover": self.cover,
            "create_time": self.create_time,
            "duration": self.duration,
            "digg_count": self.digg_count,
        }


@dataclass(slots=True)
class EvidenceCandidate:
    video: DouyinVideo
    score: float
    matched_keywords: list[str]
    match_reason: str
    status: str = CANDIDATE_STATUS_NEEDS_REVIEW
    reviewer_id: str = ""
    review_reason: str = ""
    reviewed_at: str = ""

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> EvidenceCandidate:
        video_raw = raw.get("video", {})
        video = DouyinVideo(
            item_id=str(video_raw.get("item_id", "")),
            title=str(video_raw.get("title", "")),
            link=str(video_raw.get("link", "")),
            nickname=str(video_raw.get("nickname", "")),
            avatar=str(video_raw.get("avatar", "")),
            cover=str(video_raw.get("cover", "")),
            create_time=_optional_int(video_raw.get("create_time")),
            duration=_optional_int(video_raw.get("duration")),
            digg_count=_optional_int(video_raw.get("digg_count")),
            raw=video_raw.get("raw", {})
            if isinstance(video_raw.get("raw"), dict)
            else {},
        )
        return cls(
            video=video,
            score=float(raw.get("score", 0.0) or 0.0),
            matched_keywords=[
                str(item) for item in raw.get("matched_keywords", []) if str(item)
            ],
            match_reason=str(raw.get("match_reason", "")),
            status=str(raw.get("status", CANDIDATE_STATUS_NEEDS_REVIEW)),
            reviewer_id=str(raw.get("reviewer_id", "")),
            review_reason=str(raw.get("review_reason", "")),
            reviewed_at=str(raw.get("reviewed_at", "")),
        )

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["video"] = self.video.to_public_dict()
        return payload


@dataclass(slots=True)
class EvidenceTask:
    task_id: str
    prompt: str
    keywords: list[str]
    created_at: str
    created_by: str
    status: str
    candidates: list[EvidenceCandidate] = field(default_factory=list)
    exports: list[dict[str, str]] = field(default_factory=list)
    api_log_id: str = ""

    @classmethod
    def create(
        cls,
        *,
        prompt: str,
        keywords: list[str],
        created_by: str,
        candidates: list[EvidenceCandidate],
        api_log_id: str = "",
    ) -> EvidenceTask:
        now = datetime.now().strftime("%Y%m%d%H%M%S")
        compact = re.sub(r"[^0-9a-zA-Z]+", "", created_by)[-6:] or "user"
        return cls(
            task_id=f"dy-{now}-{compact}",
            prompt=prompt,
            keywords=keywords,
            created_at=datetime.now().isoformat(timespec="seconds"),
            created_by=created_by,
            status=TASK_STATUS_OPEN,
            candidates=candidates,
            api_log_id=api_log_id,
        )

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> EvidenceTask:
        return cls(
            task_id=str(raw.get("task_id", "")),
            prompt=str(raw.get("prompt", "")),
            keywords=[str(item) for item in raw.get("keywords", []) if str(item)],
            created_at=str(raw.get("created_at", "")),
            created_by=str(raw.get("created_by", "")),
            status=str(raw.get("status", TASK_STATUS_OPEN)),
            candidates=[
                EvidenceCandidate.from_dict(item)
                for item in raw.get("candidates", [])
                if isinstance(item, dict)
            ],
            exports=[
                {
                    "path": str(item.get("path", "")),
                    "created_at": str(item.get("created_at", "")),
                }
                for item in raw.get("exports", [])
                if isinstance(item, dict)
            ],
            api_log_id=str(raw.get("api_log_id", "")),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "prompt": self.prompt,
            "keywords": self.keywords,
            "created_at": self.created_at,
            "created_by": self.created_by,
            "status": self.status,
            "api_log_id": self.api_log_id,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
            "exports": self.exports,
        }

    def confirmed_candidates(self) -> list[EvidenceCandidate]:
        return [
            candidate
            for candidate in self.candidates
            if candidate.status == CANDIDATE_STATUS_CONFIRMED
        ]


def extract_keywords(prompt: str, *, limit: int = 5) -> list[str]:
    seen: set[str] = set()
    keywords: list[str] = []
    for token in WORD_RE.findall(prompt):
        value = token.strip().lower()
        if len(value) < 2 or value in seen:
            continue
        seen.add(value)
        keywords.append(token.strip())
        if len(keywords) >= limit:
            break
    if not keywords and prompt.strip():
        keywords.append(prompt.strip()[:30])
    return keywords


def rank_videos(
    videos: list[DouyinVideo],
    *,
    prompt: str,
    keywords: list[str],
    threshold: float,
) -> list[EvidenceCandidate]:
    candidates: list[EvidenceCandidate] = []
    prompt_terms = set(_normalize_terms(prompt))
    keyword_terms = {
        term.lower() for keyword in keywords for term in _normalize_terms(keyword)
    }

    for video in videos:
        text = " ".join([video.title, video.nickname, video.item_id]).lower()
        matched = [
            keyword
            for keyword in keywords
            if keyword.lower() in text
            or any(term in text for term in _normalize_terms(keyword))
        ]
        text_terms = set(_normalize_terms(text))
        overlap = len((prompt_terms | keyword_terms) & text_terms)
        score = min(1.0, (0.2 * len(matched)) + (0.1 * overlap))
        if not matched and video.title:
            score = max(score, 0.1)
        if score < threshold:
            continue
        reason = (
            "标题/作者命中关键词: " + "、".join(matched)
            if matched
            else "低置信度文本相关，需要人工复核。"
        )
        candidates.append(
            EvidenceCandidate(
                video=video,
                score=round(score, 3),
                matched_keywords=matched,
                match_reason=reason,
            )
        )

    return sorted(candidates, key=lambda item: item.score, reverse=True)


def dedupe_videos(videos: list[DouyinVideo]) -> list[DouyinVideo]:
    seen: set[str] = set()
    result: list[DouyinVideo] = []
    for video in videos:
        if video.item_id in seen:
            continue
        seen.add(video.item_id)
        result.append(video)
    return result


def mark_candidate(
    task: EvidenceTask,
    index: int,
    *,
    status: str,
    reviewer_id: str,
    reason: str,
) -> EvidenceCandidate:
    if index < 1 or index > len(task.candidates):
        raise IndexError("candidate index out of range")
    candidate = task.candidates[index - 1]
    candidate.status = status
    candidate.reviewer_id = reviewer_id
    candidate.review_reason = reason.strip()
    candidate.reviewed_at = datetime.now().isoformat(timespec="seconds")
    if task.confirmed_candidates():
        task.status = TASK_STATUS_REVIEWED
    return candidate


def build_report_text(task: EvidenceTask, candidate: EvidenceCandidate) -> str:
    video = candidate.video
    published_at = (
        datetime.fromtimestamp(video.create_time).isoformat(timespec="seconds")
        if video.create_time
        else "未知"
    )
    return "\n".join(
        [
            "抖音疑似违规视频举报材料",
            f"任务ID: {task.task_id}",
            f"原始提示词: {task.prompt}",
            f"视频ID: {video.item_id}",
            f"视频链接: {video.link}",
            f"标题: {video.title or '无标题'}",
            f"作者: {video.nickname or '未知'}",
            f"发布时间: {published_at}",
            f"匹配关键词: {'、'.join(candidate.matched_keywords) or '无'}",
            f"匹配说明: {candidate.match_reason}",
            f"人工确认理由: {candidate.review_reason or '待补充'}",
            f"确认人: {candidate.reviewer_id or '未知'}",
            f"确认时间: {candidate.reviewed_at or '未知'}",
            "说明: 本插件仅整理证据材料，不会自动提交举报。",
        ]
    )


def export_task(task: EvidenceTask, export_dir: Path) -> tuple[Path, Path]:
    export_dir.mkdir(parents=True, exist_ok=True)
    json_path = export_dir / f"{task.task_id}.json"
    md_path = export_dir / f"{task.task_id}.md"
    json_path.write_text(
        json.dumps(task.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(build_markdown_export(task), encoding="utf-8")
    task.exports.append(
        {
            "path": str(md_path),
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
    )
    return json_path, md_path


def build_markdown_export(task: EvidenceTask) -> str:
    lines = [
        f"# 抖音举报材料 - {task.task_id}",
        "",
        f"- 原始提示词: {task.prompt}",
        f"- 搜索关键词: {'、'.join(task.keywords)}",
        f"- 创建时间: {task.created_at}",
        f"- 创建人: {task.created_by}",
        f"- 状态: {task.status}",
        "",
        "## 已确认候选",
        "",
    ]
    confirmed = task.confirmed_candidates()
    if not confirmed:
        lines.append("暂无已确认候选。")
    for idx, candidate in enumerate(confirmed, start=1):
        lines.extend(
            [
                f"### {idx}. {candidate.video.title or candidate.video.item_id}",
                "",
                build_report_text(task, candidate),
                "",
            ]
        )
    lines.extend(["", "## 全部候选", ""])
    for idx, candidate in enumerate(task.candidates, start=1):
        lines.extend(
            [
                f"- {idx}. [{candidate.video.title or candidate.video.item_id}]({candidate.video.link})",
                f"  - 状态: {candidate.status}",
                f"  - 置信度: {candidate.score:.3f}",
                f"  - 匹配说明: {candidate.match_reason}",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def _normalize_terms(text: str) -> list[str]:
    return [item.lower() for item in WORD_RE.findall(text) if len(item.strip()) >= 2]


def _optional_int(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None
