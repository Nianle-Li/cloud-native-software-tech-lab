# Lab 3 角色 A：Dashboard 与观测实验

## 1. 工作范围与当前进度

按本组 ABC 分工计划，A 负责 Grafana Dashboard、正常业务负载实验 A、故障观测实验 C。本章只记录已实现或已验证的内容；B 的指标接入及隔离集群验证见 [报告 B](report-b.md)。

第一步已实现 [负载脚本](../../scripts/load-test.py)，用于产生可辨认的读请求、预约创建、时段冲突和取消请求。第二步已生成 [Grafana Dashboard JSON](../../observability/dashboards/venue-booking-lab3.json)。集群负载实测及故障实验属于后续步骤，当前无对应截图或结论。

## 2. 实验 A 负载脚本设计

脚本从指定 API 地址读取场地详情，确认场地开放、预约时间落在营业时间内、预约日期至少是北京时间的次日。每轮读取场地列表和预约列表；每 `--write-every` 轮创建一笔预约，立即对同一场地、日期和时段再提交一次，严格核对 HTTP 409 与 `error.code=TIME_CONFLICT`，最后取消本轮创建的预约。若创建或冲突响应不符合预期，脚本报错退出；冲突检查失败时仍尝试取消已创建的预约。每次 HTTP 请求关闭连接，以便从集群内部经 Service 发起请求时观察多个 API 副本。

脚本使用标准库，无第三方依赖。参数 `--duration`、`--interval`、`--write-every` 控制运行时长、读请求周期和写请求频度；默认分别为 300 秒、2 秒、每 5 轮一次。结束或报错时输出开始/结束时间、轮数和各预期响应计数。输出为客户端请求记录，不能替代 Prometheus 指标和 Dashboard 截图。

在团队集群中，应从集群内客户端访问 `http://api:8080`，并使用实际开放场地及未来时段。例如：

```sh
python scripts/load-test.py --base-url http://api:8080 --venue-id 4 \
  --date 2026-12-15 --start 10:00 --end 10:30 \
  --duration 300 --interval 2 --write-every 5
```

命令中的场地、日期和时间只是参数示例，运行前必须根据团队集群实际数据替换。脚本会在数据库保留已取消的预约记录，实验时应使用专门测试场地和时段，避免与真实预约竞争。若客户端采用 `kubectl port-forward svc/api`，不能据此推断多个副本的分流；应使用集群内客户端或其他实际经过 Service 的链路。

实验计划按空闲、正常负载、较高负载、恢复四个阶段记录北京时间起止、相同的 PromQL 查询窗口、负载参数、请求计数及对应截图。较高负载阶段缩短 `--interval`，恢复阶段停止脚本并继续观测。集群实测及阶段参数确认后补充结果，不预填数值。

## 3. 本步验证

本地执行 `python -m unittest discover -s scripts -p test_load_test.py -v`，2 项测试通过：受控 HTTP 响应覆盖完整创建→冲突→取消流程，以及非 `TIME_CONFLICT` 的 409 报错并尝试取消。`python -m py_compile scripts/load-test.py scripts/test_load_test.py` 通过。该测试不证明团队集群的负载效果；需要待集群就绪后在同一 context 下对照 Prometheus、Grafana 和 API 实际响应。

## 4. Dashboard 设计与导入

Dashboard 由 [构建脚本](../../scripts/build-lab3-dashboard.py)生成，共 14 个面板：请求量 2 个、错误 3 个、响应时间 1 个、资源使用 2 个、工作负载状态 3 个、后台任务 3 个。默认时间范围为最近一小时，15 秒刷新。导入 Grafana 时选择 Prometheus 数据源；顶部文本变量 `namespace` 默认 `venue-booking`，若团队使用其他应用命名空间需修改。建议将实验前、负载期和恢复期固定到同一绝对时间范围截图。

下表是 JSON 中的完整 PromQL。API 查询沿用 [B 已验证的指标口径](report-b.md#给-dashboard-的-promql)，始终排除 Actuator 抓取流量；`rate(...[5m])` 先按时间序列计算再聚合，抓取间隔为 15 秒。`$namespace` 由 Grafana 文本变量替换。Kubernetes 指标名参照 kube-state-metrics 的 [Deployment](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/deployment-metrics.md)、[StatefulSet](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/statefulset-metrics.md)、[Job](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/job-metrics.md) 与 [DaemonSet](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/daemonset-metrics.md) 指标目录；团队环境的实际存在性仍需查询确认。

| 面板 | PromQL | 单位与解释 |
| --- | --- | --- |
| API 请求速率 · 路由/状态 | `sum by (uri, method, status) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))` | req/s；按路由模板、方法、状态码拆分 |
| API 请求速率 · Pod | `sum by (pod) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))` | req/s；观察 Service 分流 |
| HTTP 409 与 5xx | `sum by (status) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*",status=~"409|5.."}[5m]))` | req/s；409 不等于服务故障 |
| 预约时段冲突 | `sum(rate(venue_reservation_conflicts_total{namespace="$namespace",service="api",reason="time_conflict"}[5m]))` | 次/s；仅 TIME_CONFLICT |
| 5xx 比例 | `(sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*",status=~"5.."}[5m])) or 0 * sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) > 0)` | 0–1 百分比；没有业务请求时无样本 |
| API 响应时间 · 平均 | `sum(rate(http_server_requests_seconds_sum{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) > 0)` | 秒；按请求数加权 |
| API 响应时间 · P95 | `histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])))` | 秒；跨 Pod 合并桶后估算 |
| Pod CPU 使用 | `sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="$namespace",container!="",container!="POD"}[5m]))` | 核；cAdvisor 容器使用量 |
| Pod 内存使用 | `sum by (pod) (container_memory_working_set_bytes{namespace="$namespace",container!="",container!="POD"})` | 字节；working set |
| Deployment 副本 | `kube_deployment_spec_replicas{namespace="$namespace"}`；`kube_deployment_status_replicas_available{namespace="$namespace"}` | 期望/可用 |
| StatefulSet 副本 | `kube_statefulset_replicas{namespace="$namespace"}`；`kube_statefulset_status_replicas_ready{namespace="$namespace"}` | 期望/就绪 |
| Pod 容器重启 | `sum by (pod) (kube_pod_container_status_restarts_total{namespace="$namespace"})` | 次；Pod 更替会换时间序列 |
| 报告 Job 执行 | `kube_job_status_succeeded{namespace="$namespace",job_name=~"venue-report.*"}`；`sum by (job_name) (kube_job_status_failed{namespace="$namespace",job_name=~"venue-report.*"})` | 成功/失败 Pod 数；Job 被清理后无序列 |
| CronJob 最近调度距今 | `time() - kube_cronjob_status_last_schedule_time{namespace="$namespace"}` | 秒；未调度则无数据，不代表任务成功 |
| DaemonSet 调度/就绪 | `kube_daemonset_status_desired_number_scheduled{namespace="$namespace"}`；`kube_daemonset_status_number_ready{namespace="$namespace"}` | 期望/就绪节点数 |

Dashboard 使用 Grafana 的 JSON 导入流程。导入后需在团队环境逐项核对数据源、命名空间、各查询是否返回本组实际工作负载，并将 Job、CronJob、DaemonSet 与 `kubectl get` 对照。Grafana 导入方式见 [官方文档](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/import-dashboards/)。本地生成的 JSON 可解析，14 个面板 ID 唯一、目标查询非空，19 条 PromQL 均通过独立解析器的语法检查。该检查没有连接 Prometheus，不能证明序列在团队环境中存在。本机只有不可连接的 `kind-venue-lab2-a` context，未安装 Helm；因此未宣称 Dashboard 已在 Grafana 中运行。
