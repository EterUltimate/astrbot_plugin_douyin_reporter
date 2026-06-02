from __future__ import annotations

from pathlib import Path

from .client import DouyinApiError, DouyinOpenApiClient
from .domain import (
    CANDIDATE_STATUS_CONFIRMED,
    CANDIDATE_STATUS_IGNORED,
    EvidenceTask,
    build_report_text,
    export_task,
    extract_keywords,
    mark_candidate,
    rank_videos,
)
from .storage import EvidenceStore


class DouyinEvidenceService:
    def __init__(
        self,
        *,
        client: DouyinOpenApiClient,
        store: EvidenceStore,
        export_dir: Path,
        max_results: int,
        score_threshold: float,
    ) -> None:
        self.client = client
        self.store = store
        self.export_dir = export_dir
        self.max_results = max_results
        self.score_threshold = score_threshold

    async def scan(self, *, prompt: str, created_by: str) -> EvidenceTask:
        keywords = extract_keywords(prompt)
        if not keywords:
            raise ValueError("请输入需要搜索的提示词。")
        response = await self.client.search_videos(
            keywords=keywords,
            max_results=self.max_results,
        )
        candidates = rank_videos(
            response.videos,
            prompt=prompt,
            keywords=keywords,
            threshold=self.score_threshold,
        )
        task = EvidenceTask.create(
            prompt=prompt,
            keywords=keywords,
            created_by=created_by,
            candidates=candidates[: self.max_results],
            api_log_id=response.log_id,
        )
        self.store.add(task)
        return task

    def confirm(
        self,
        *,
        task_id: str,
        index: int,
        reviewer_id: str,
        reason: str,
    ) -> tuple[EvidenceTask, str]:
        task = self._require_task(task_id)
        candidate = mark_candidate(
            task,
            index,
            status=CANDIDATE_STATUS_CONFIRMED,
            reviewer_id=reviewer_id,
            reason=reason,
        )
        self.store.save_task(task)
        return task, build_report_text(task, candidate)

    def ignore(
        self,
        *,
        task_id: str,
        index: int,
        reviewer_id: str,
        reason: str,
    ) -> EvidenceTask:
        task = self._require_task(task_id)
        mark_candidate(
            task,
            index,
            status=CANDIDATE_STATUS_IGNORED,
            reviewer_id=reviewer_id,
            reason=reason,
        )
        self.store.save_task(task)
        return task

    def export(self, task_id: str) -> tuple[EvidenceTask, Path, Path]:
        task = self._require_task(task_id)
        json_path, md_path = export_task(task, self.export_dir)
        self.store.save_task(task)
        return task, json_path, md_path

    def _require_task(self, task_id: str) -> EvidenceTask:
        task = self.store.get(task_id)
        if task is None:
            raise KeyError(f"未找到任务: {task_id}")
        return task


__all__ = ["DouyinApiError", "DouyinEvidenceService"]
