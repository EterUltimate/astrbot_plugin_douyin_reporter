from __future__ import annotations

import json
from pathlib import Path

from .domain import EvidenceTask


class EvidenceStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._tasks: dict[str, EvidenceTask] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self._tasks = {}
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._tasks = {}
            return
        tasks = raw.get("tasks", {}) if isinstance(raw, dict) else {}
        if not isinstance(tasks, dict):
            self._tasks = {}
            return
        self._tasks = {
            task_id: EvidenceTask.from_dict(task)
            for task_id, task in tasks.items()
            if isinstance(task, dict)
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "tasks": {
                task_id: task.to_dict() for task_id, task in sorted(self._tasks.items())
            },
        }
        self.path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def add(self, task: EvidenceTask) -> None:
        self._tasks[task.task_id] = task
        self.save()

    def get(self, task_id: str) -> EvidenceTask | None:
        return self._tasks.get(task_id)

    def save_task(self, task: EvidenceTask) -> None:
        self._tasks[task.task_id] = task
        self.save()

    def recent(self, limit: int = 5) -> list[EvidenceTask]:
        return sorted(
            self._tasks.values(),
            key=lambda task: task.created_at,
            reverse=True,
        )[:limit]
