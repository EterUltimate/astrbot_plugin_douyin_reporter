# Douyin Evidence Reporter

AstrBot 插件：根据管理员提示词调用抖音开放平台“视频搜索”能力，整理疑似相关视频候选，并在人审确认后导出举报材料。

## 能力边界

- v1 只调用公开视频搜索接口：`GET https://open.douyin.com/dy_open_api/v2/search/video/`。
- v1 不抓取评论，因为当前方案未配置评论读取授权流程。
- v1 不自动提交举报，因为公开 OpenAPI 列表中未确认可用的举报提交接口。
- 插件只生成证据材料，需人工核验后通过官方渠道提交。

## 配置

在 AstrBot 插件配置中填写：

- `client_key`
- `client_secret`
- `max_results`
- `score_threshold`
- `rate_limit_seconds`
- `reviewer_allowlist`，为空时允许所有 AstrBot 管理员使用

抖音应用需要具备 `aweme.dy.video_search_v2` 权限。

## 指令

- `/dy_scan <提示词>`：搜索相关视频并创建复核任务。
- `/dy_task <task_id>`：查看任务候选；不带 ID 时显示最近任务。
- `/dy_confirm <task_id> <序号> <确认理由>`：人工确认候选并生成举报材料文本。
- `/dy_ignore <task_id> <序号> [原因]`：忽略误报候选。
- `/dy_export <task_id>`：导出 JSON 和 Markdown 材料。

导出文件保存在 `data/plugin_data/astrbot_plugin_douyin_reporter/exports/`。
