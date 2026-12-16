# 实验 B 正式选图索引

本次整理只选择 2026-12-14 已归档的真实截图，没有重新执行实验、重绘或修改原图。

| 用途 | 原始截图 | 时间及来源 |
| --- | --- | --- |
| 日期、时间范围、namespace 与全局对照 | [完整 Dashboard](dashboard-smoke.png) | 2026-12-14 10:27:01.273–10:42:01.273 +08:00；10:42:30.054 截图；顶部显示日期和 venue-booking |
| Deployment / StatefulSet | [Deployment](panel-9.png)、[StatefulSet](panel-10.png) | 同一固定查询范围；10:42:06.570、10:42:10.171 截图 |
| 手动和自动报告 Job | [Job 状态](panel-12.png) | 同一固定查询范围；10:42:13.789 截图；结合任务名区分本轮任务和历史任务 |
| CronJob 最近调度 | [CronJob](panel-13.png) | 同一固定查询范围；10:42:17.393 截图；调度不等于成功，结合 owner、日志和报告 API |
| DaemonSet | [DaemonSet](panel-14.png) | 同一固定查询范围；10:42:21.013 截图 |

所有图片来自 C 主机 context `kind-venue-lab2`，应用 namespace `venue-booking`、监控 namespace `monitoring`；API/报告镜像 `venue-booking-api:lab3-c-2707100-20261214`。URL、时间戳和时区见 [机器可读原始索引](screenshots.json)。

单面板图本身未显示日期和 namespace，必须与完整 Dashboard 和本索引配套阅读。完整图的 Job 图例未列全，因此用 panel-12.png 补充任务名称；手动 Job `venue-report-manual-lab3-c-20261214` 和自动 Job `venue-report-daily-29953599` 的成功结论还须对照 JSON、日志和报告 API。完整图中的 HTTP 错误纵轴为修正前历史状态，不用于 A/C 正式实验结论，也不将其中旧 Pod 重启解释为实验 C 故障。
