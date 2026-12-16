# C 团队环境证据（2026-12-14，北京时间）

- `monitoring-baseline.json`：监控已运行、API 未接入时的基线。
- `api-rollout.json`：滚动更新后的初次采样，含短暂旧 Pod 序列。
- `team-ready.json`：两个 API UP、HTTP/耗时指标和工作负载查询。
- `manual-running.json`：手动报告 Job active=1；`manual-report.json`、`manual-job.txt` 为业务结果和日志。
- `cron-timeline.json`、`cron-job.json`、`cron-report.json`、`cron-job.txt`：一次真实自动调度及完成；`cron-before.json`、`cron-restored.json` 为调度变更前后。
- `experiment-b-final.json`：实验 B 结束后的 Prometheus/Kubernetes 完整对照；`final-kubectl.txt` 为易读摘要。
- `metrics-smoke.json`：单轮业务冒烟；`service-distribution.json`：32 次 Service 请求分布，均不替代正式实验 A。
- `dashboard-queries.json`：A 的 20 条查询在团队环境的实际响应；`grafana-*.json`：数据源与代理查询证据。
- `panel-*.png`、`dashboard-smoke.png`、`prometheus-targets.png`：真实界面截图。绝对时间范围、URL 与截取时间见 `screenshots.json`；截图为 C 环境验证，不是 A/C 完整实验。
- `api-image.json`、`helm-releases.json`、`node-resources.txt`、`nodes.json`、`monitoring-pods.json`、`services.json`：镜像、版本及组件基线。

快照工具只读取工作负载、节点、Targets 和查询结果，不读取 Secret。Grafana 凭据仅存于集群。CronJob 实验恢复正式 schedule 后不再继续短周期运行；临时负载客户端已清理。当前本机端口转发可因会话结束失效，按监控 README 重启即可。

最终报告的选图组合与来源边界见 [正式选图索引](report-screenshots.md)。原始完整 Dashboard 包含日期、绝对范围和 namespace，单面板图用于阅读细节；不修改原图或将两组集群截图混用。
