from __future__ import annotations

from pathlib import Path
from typing import Any

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, StarTools
from astrbot.core.star.filter.command import GreedyStr

from .client import DouyinApiError, DouyinOpenApiClient
from .config import DouyinReporterConfig
from .domain import EvidenceTask
from .service import DouyinEvidenceService
from .storage import EvidenceStore


class CommentProvider:
    async def fetch_comments(self, item_id: str) -> list[dict[str, Any]]:
        raise NotImplementedError(
            "Comment fetching is disabled until an approved Douyin comment API is configured."
        )


class ReportSubmitter:
    async def submit_report(self, payload: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError(
            "Report submission is disabled until an official Douyin report API is configured."
        )


class DouyinReporterPlugin(Star):
    def __init__(self, context: Context, config: dict[str, Any] | None = None) -> None:
        super().__init__(context)
        self.context = context
        self.config = DouyinReporterConfig.from_mapping(config)
        self.data_dir = StarTools.get_data_dir()
        self.store = EvidenceStore(Path(self.data_dir) / "tasks.json")
        self.client = DouyinOpenApiClient(self.config)
        self.service = DouyinEvidenceService(
            client=self.client,
            store=self.store,
            export_dir=Path(self.data_dir) / "exports",
            max_results=self.config.max_results,
            score_threshold=self.config.score_threshold,
        )
        self.comment_provider = CommentProvider()
        self.report_submitter = ReportSubmitter()

    async def terminate(self) -> None:
        await self.client.close()

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("dy_scan")
    async def dy_scan(self, event: AstrMessageEvent, prompt: GreedyStr) -> None:
        """根据提示词搜索抖音视频并创建人工复核任务。"""
        if not self._allowed_reviewer(event):
            event.set_result("该指令仅允许配置中的复核人员使用。")
            return
        prompt = str(prompt).strip()
        if not prompt:
            event.set_result("用法: /dy_scan <提示词>")
            return
        if not self.config.has_credentials:
            event.set_result(
                "请先在插件配置中填写 Douyin client_key 和 client_secret。"
            )
            return
        try:
            task = await self.service.scan(
                prompt=prompt,
                created_by=self._sender_id(event),
            )
        except (DouyinApiError, ValueError) as exc:
            logger.warning(f"Douyin scan failed: {exc}")
            event.set_result(f"搜索失败: {exc}")
            return

        event.set_result(self._task_summary(task, prefix="已创建抖音复核任务"))

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("dy_task")
    async def dy_task(self, event: AstrMessageEvent, task_id: str = "") -> None:
        """查看抖音复核任务候选列表。"""
        if not self._allowed_reviewer(event):
            event.set_result("该指令仅允许配置中的复核人员使用。")
            return
        task_id = task_id.strip()
        if not task_id:
            event.set_result(self._recent_tasks_text())
            return
        task = self.store.get(task_id)
        if task is None:
            event.set_result(f"未找到任务: {task_id}")
            return
        event.set_result(self._task_summary(task, prefix="抖音复核任务"))

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("dy_confirm")
    async def dy_confirm(
        self,
        event: AstrMessageEvent,
        task_id: str,
        index: int,
        reason: GreedyStr,
    ) -> None:
        """人工确认一个候选并生成举报材料。"""
        if not self._allowed_reviewer(event):
            event.set_result("该指令仅允许配置中的复核人员使用。")
            return
        reason = str(reason).strip()
        if not reason:
            event.set_result("请填写人工确认理由。")
            return
        try:
            task, report_text = self.service.confirm(
                task_id=task_id,
                index=index,
                reviewer_id=self._sender_id(event),
                reason=reason,
            )
        except (IndexError, KeyError) as exc:
            event.set_result(str(exc))
            return
        event.set_result(
            f"已确认任务 {task.task_id} 的第 {index} 条候选。\n\n{report_text}"
        )

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("dy_ignore")
    async def dy_ignore(
        self,
        event: AstrMessageEvent,
        task_id: str,
        index: int,
    ) -> None:
        """将一个候选标记为忽略。"""
        if not self._allowed_reviewer(event):
            event.set_result("该指令仅允许配置中的复核人员使用。")
            return
        try:
            task = self.service.ignore(
                task_id=task_id,
                index=index,
                reviewer_id=self._sender_id(event),
                reason=self._ignore_reason(event) or "人工判定不处理。",
            )
        except (IndexError, KeyError) as exc:
            event.set_result(str(exc))
            return
        event.set_result(f"已忽略任务 {task.task_id} 的第 {index} 条候选。")

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("dy_export")
    async def dy_export(self, event: AstrMessageEvent, task_id: str) -> None:
        """导出已确认的举报材料。"""
        if not self._allowed_reviewer(event):
            event.set_result("该指令仅允许配置中的复核人员使用。")
            return
        try:
            task, json_path, md_path = self.service.export(task_id)
        except KeyError as exc:
            event.set_result(str(exc))
            return
        event.set_result(
            "\n".join(
                [
                    f"已导出任务 {task.task_id} 的举报材料。",
                    f"Markdown: {md_path}",
                    f"JSON: {json_path}",
                    "本插件未自动提交举报，请人工核验后使用官方渠道提交。",
                ]
            )
        )

    def _allowed_reviewer(self, event: AstrMessageEvent) -> bool:
        return self.config.reviewer_allowed(self._sender_id(event))

    def _sender_id(self, event: AstrMessageEvent) -> str:
        try:
            return str(event.get_sender_id())
        except Exception:
            return ""

    def _ignore_reason(self, event: AstrMessageEvent) -> str:
        try:
            parts = event.get_message_str().strip().split(maxsplit=3)
        except Exception:
            return ""
        if len(parts) < 4:
            return ""
        return parts[3].strip()

    def _recent_tasks_text(self) -> str:
        tasks = self.store.recent()
        if not tasks:
            return "暂无任务。用法: /dy_scan <提示词>"
        lines = ["最近任务:"]
        for task in tasks:
            lines.append(
                f"- {task.task_id}: {task.prompt} ({len(task.candidates)} 条候选, {task.status})"
            )
        return "\n".join(lines)

    def _task_summary(self, task: EvidenceTask, *, prefix: str) -> str:
        lines = [
            f"{prefix}: {task.task_id}",
            f"提示词: {task.prompt}",
            f"关键词: {'、'.join(task.keywords)}",
            f"候选数量: {len(task.candidates)}",
            "说明: v1 仅整理公开视频证据，不抓取评论，也不自动提交举报。",
        ]
        for idx, candidate in enumerate(task.candidates[:10], start=1):
            video = candidate.video
            title = video.title or video.item_id
            lines.extend(
                [
                    "",
                    f"{idx}. [{candidate.status}] 置信度 {candidate.score:.3f}",
                    f"标题: {title}",
                    f"作者: {video.nickname or '未知'}",
                    f"链接: {video.link}",
                    f"匹配: {candidate.match_reason}",
                ]
            )
        if len(task.candidates) > 10:
            lines.append(f"\n还有 {len(task.candidates) - 10} 条候选未显示。")
        return "\n".join(lines)


def make_plugin_for_tests(
    *,
    data_dir: Path,
    config: dict[str, Any] | None = None,
    client: DouyinOpenApiClient | None = None,
) -> DouyinReporterPlugin:
    plugin = object.__new__(DouyinReporterPlugin)
    plugin.context = None
    plugin.config = DouyinReporterConfig.from_mapping(config)
    plugin.data_dir = data_dir
    plugin.store = EvidenceStore(data_dir / "tasks.json")
    plugin.client = client or DouyinOpenApiClient(plugin.config)
    plugin.service = DouyinEvidenceService(
        client=plugin.client,
        store=plugin.store,
        export_dir=data_dir / "exports",
        max_results=plugin.config.max_results,
        score_threshold=plugin.config.score_threshold,
    )
    plugin.comment_provider = CommentProvider()
    plugin.report_submitter = ReportSubmitter()
    return plugin
