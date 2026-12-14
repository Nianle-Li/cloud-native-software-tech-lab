# Lab 3 角色 A：Dashboard 与观测实验

## 1. 工作范围与当前进度

按本组 ABC 分工计划，A 负责 Grafana Dashboard、正常业务负载实验 A、故障观测实验 C。本章只记录已实现或已验证的内容；B 的指标接入及隔离集群验证见 [报告 B](report-b.md)。

已实现 [负载脚本](../../scripts/load-test.py) 和 [Grafana Dashboard JSON](../../observability/dashboards/venue-booking-lab3.json)。2026-12-14 在本机 `kind-venue-lab2-a` 完成实验 A/C；本机实测与 C 主机的团队集群相互独立，下文记录本机可复核的时间、指标和截图。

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

实验按空闲、正常负载、较高负载、恢复四个阶段记录北京时间起止、相同的 PromQL 查询窗口、负载参数、请求计数及对应截图。较高负载阶段缩短 `--interval`，恢复阶段停止脚本并继续观测；实际参数和结果见第 5 节。

## 3. 本步验证

本地执行 `python -m unittest discover -s scripts -p test_load_test.py -v`，3 项测试通过：完整创建→冲突→取消流程、非 `TIME_CONFLICT` 的 409 报错后尝试取消、故障阶段遇 503 后继续只读。Python 编译检查和 Dashboard 截图脚本的 Node 语法检查通过。单元测试仅覆盖脚本逻辑；本机集群中的 API 响应、Prometheus 和 Grafana 实测见第 5–6 节。

## 4. Dashboard 设计与导入

Dashboard 由 [构建脚本](../../scripts/build-lab3-dashboard.py)生成，共 15 个面板：请求量 2 个、错误 3 个、响应时间 1 个、资源使用 2 个、工作负载与抓取状态 4 个、后台任务 3 个。默认时间范围为最近一小时，15 秒刷新。导入 Grafana 时选择 Prometheus 数据源；顶部文本变量 `namespace` 默认 `venue-booking`，若团队使用其他应用命名空间需修改。建议将实验前、负载期和恢复期固定到同一绝对时间范围截图。

下表是 JSON 中的完整 PromQL。API 查询沿用 [B 已验证的指标口径](report-b.md#给-dashboard-的-promql)，始终排除 Actuator 抓取流量；`rate(...[5m])` 先按时间序列计算再聚合，抓取间隔为 15 秒。`$namespace` 由 Grafana 文本变量替换。Kubernetes 指标名参照 kube-state-metrics 的 [Deployment](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/deployment-metrics.md)、[StatefulSet](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/statefulset-metrics.md)、[Job](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/job-metrics.md) 与 [DaemonSet](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/daemonset-metrics.md) 指标目录。观察值均来自本机 `kind-venue-lab2-a`，时间点与原始序列见第 5–6 节。

| 面板 | PromQL | 单位与解释 | 本机观察结果 |
| --- | --- | --- | --- |
| API 请求速率 · 路由/状态 | `sum by (uri, method, status) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))` | req/s；按路由模板、方法、状态码拆分 | GET/POST 与 200/201/409 路由序列均出现，故意冲突可与读请求区分。 |
| API 请求速率 · Pod | `sum by (pod) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))` | req/s；观察 Service 分流 | 正常末两 Pod 0.587/0.671 req/s；较高负载 1.531/1.586 req/s。 |
| HTTP 409 与 5xx | `sum by (status) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*",status=~"409|5.."}[5m]))` | req/s；409 不等于服务故障 | 正常末 409 为 0.096 req/s，较高负载 0.246 req/s；本次无 5xx。 |
| 预约时段冲突 | `sum(rate(venue_reservation_conflicts_total{namespace="$namespace",service="api",reason="time_conflict"}[5m]))` | 次/s；仅 TIME_CONFLICT | 正常末 0.099 次/s，较高负载 0.246 次/s，与脚本冲突计数一致。 |
| 5xx 比例 | `(sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*",status=~"5.."}[5m])) or 0 * sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) > 0)` | 0–1 百分比；没有业务请求时无样本 | 有业务请求时返回 0%；空闲无样本时不把空结果解释为 0%。 |
| API 响应时间 · 平均 | `sum(rate(http_server_requests_seconds_sum{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) > 0)` | 秒；按请求数加权 | 正常末 18.4 ms，较高负载 13.8 ms；按请求数加权。 |
| API 响应时间 · P95 | `histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])))` | 秒；跨 Pod 合并桶后估算 | 正常末 69.1 ms，较高负载 43.6 ms；是直方图桶估计值。 |
| Pod CPU 使用 | `sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="$namespace",container!="",container!="POD"}[5m]))` | 核；cAdvisor 容器使用量 | API 两 Pod 合计约 0.0505 核增至 0.0882 核。 |
| Pod 内存使用 | `sum by (pod) (container_memory_working_set_bytes{namespace="$namespace",container!="",container!="POD"})` | 字节；working set | API 两 Pod 工作集由约 269/263 MiB 增至 274/271 MiB。 |
| Deployment 副本 | `kube_deployment_spec_replicas{namespace="$namespace"}`；`kube_deployment_status_replicas_available{namespace="$namespace"}` | 期望/可用 | 正常 API 2/2；故障窗口可用副本 1/2，再恢复 2/2。 |
| StatefulSet 副本 | `kube_statefulset_replicas{namespace="$namespace"}`；`kube_statefulset_status_replicas_ready{namespace="$namespace"}` | 期望/就绪 | database StatefulSet 期望/就绪为 1/1。 |
| Pod 容器重启 | `sum by (pod) (kube_pod_container_status_restarts_total{namespace="$namespace"})` | 次；Pod 更替会换时间序列 | 当前 API Pod 重启计数为 0；Pod 删除是更换序列。 |
| 报告 Job 执行 | `kube_job_status_succeeded{namespace="$namespace",job_name=~"venue-report.*"}`；`sum by (job_name) (kube_job_status_failed{namespace="$namespace",job_name=~"venue-report.*"})` | 成功/失败 Pod 数；Job 被清理后无序列 | 既有 venue-report Job 的成功序列为 1；本机未重新运行实验 B。 |
| CronJob 最近调度距今 | `time() - kube_cronjob_status_last_schedule_time{namespace="$namespace"}` | 秒；未调度则无数据，不代表任务成功 | 本机最近调度距今约 3.59 周；不用于证明本轮 CronJob 执行。 |
| DaemonSet 调度/就绪 | `kube_daemonset_status_desired_number_scheduled{namespace="$namespace"}`；`kube_daemonset_status_number_ready{namespace="$namespace"}` | 期望/就绪节点数 | node-check DaemonSet 在两个符合条件的 worker 节点 2/2。 |
| API 抓取状态 · Pod | `up{namespace="$namespace",service="api",endpoint="http"}` | 1 为 UP、0 为失败；旧 Pod 删除后序列会消失 | 正常两 API Pod 均为 1；故障时新 Pod 曾为 0，随后为 1。 |

Dashboard 使用 Grafana 的 JSON 导入流程。导入后需核对数据源、命名空间、各查询是否返回实际工作负载，并将 Job、CronJob、DaemonSet 与 `kubectl get` 对照。Grafana 导入方式见 [官方文档](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/import-dashboards/)。本地 JSON 可解析、重复生成一致；15 个面板 ID 唯一，20 条 PromQL 与本表逐条一致且通过语法解析。2026-12-14 本机已安装监控栈、导入修正后的 Dashboard，Prometheus 数据源健康检查通过；实验 A 负载阶段的 20 条查询均有返回序列，见[同一时点原始查询](evidence/a-local/E-05-a-normal-end.json)。

下图截取 Prometheus Targets 页面中的本组 API 抓取池：`monitoring/venue-booking-api` 下两个不同 Pod 均为 UP，端点均为 `/actuator/prometheus`。[完整页面原图](evidence/a-local/prometheus-targets.png)保留了页面导航和搜索条件；原图顶部的蓝色提示仅表示搜索过滤后隐藏了其他抓取池。

![图 1：Prometheus 中两个 API 抓取目标均为 UP](evidence/a-local/prometheus-api-targets-report.png)

实验 A 的[完整 Dashboard 图](evidence/a-local/dashboard-experiment-a-report.png)放在第 5 节，包含六类面板；截图固定在指标镜像切换完成后的时间范围内，避免将切换前旧 Pod 的历史序列误认为本次实验故障。

## 5. 实验 A：业务负载观察

目的：在同一套部署中比较空闲、正常负载、较高负载和恢复阶段的请求速率、409 与 5xx、平均/P95 耗时及 Pod CPU/内存，并确认两个 API Pod 各自处理请求。本机实验在 `kind-venue-lab2-a` 执行；实验场地 18 开放 08:00–22:00，使用 2026-12-16 10:00–10:30 测试时段，启动前确认无活动预约。

从仓库根目录打开 PowerShell，使用本机已核对的配置检查工作负载。`$date` 必须是北京时间明天或更晚，`$venueId`、`$start`、`$end` 必须与场地实际开放时间一致。

```powershell
$ctx = 'kind-venue-lab2-a'
$ns = 'venue-booking'
$venueId = 18
$date = '2026-12-16'
$start = '10:00'
$end = '10:30'
kubectl --context $ctx -n $ns get deployment api
kubectl --context $ctx -n $ns get pods -l 'app.kubernetes.io/component=api' -o wide
kubectl --context $ctx -n $ns get service api
```

在 Grafana 导入 [Dashboard JSON](../../observability/dashboards/venue-booking-lab3.json)，选择 UID 为 `prometheus` 的数据源，设置 `namespace=$ns`。检查 API 请求速率、Deployment、StatefulSet 及 Pod 资源面板。以 `up{namespace="venue-booking",service="api",endpoint="http"}` 核对两个独立 API 目标均为 1。记录北京时间和 API 两副本的就绪状态；空闲基线在 16:44:52 取证，正常负载于 16:55:07 开始，间隔超过 10 分钟。

使用集群内的临时 Python Pod 发压，确保请求实际经过 Service。临时 Pod 与 API 同处应用 namespace；镜像若无法拉取，应由团队按实际可用镜像替换，不要把失败当成负载结果。

```powershell
kubectl --context $ctx -n $ns run lab3-a-load-client --image=mirror.gcr.io/library/python:3.12-alpine --restart=Never --command -- sleep 7200
kubectl --context $ctx -n $ns wait --for=condition=Ready pod/lab3-a-load-client --timeout=120s
kubectl --context $ctx -n $ns cp scripts/load-test.py lab3-a-load-client:/tmp/load-test.py
kubectl --context $ctx -n $ns exec lab3-a-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id $venueId --date $date --start $start --end $end --phase normal --duration 300 --interval 2 --write-every 5 | Tee-Object docs/lab3/evidence/a-local/E-05-a-normal.json
if ($LASTEXITCODE -ne 0) { throw '正常负载阶段失败，停止实验并检查控制台错误' }
kubectl --context $ctx -n $ns exec lab3-a-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id $venueId --date $date --start $start --end $end --phase high --duration 300 --interval 0.5 --write-every 5 | Tee-Object docs/lab3/evidence/a-local/E-06-a-high.json
if ($LASTEXITCODE -ne 0) { throw '较高负载阶段失败，停止实验并检查控制台错误' }
```

两阶段结束后停止发压，继续观察至少 5 分钟作为恢复期。较高负载阶段的周期仅为设计值；若 CPU、内存或响应错误表明本地集群资源不足，应停止并记录当时配置，不应继续加压。脚本输出的每项响应计数用于核对 HTTP 与业务语义指标；若脚本报错，必须保留错误输出并分析，不能只用最后的成功截图替代。

Grafana 中将时间范围设为覆盖四阶段的**绝对北京时间范围**。保存一张完整 Dashboard 截图，以及请求速率（路由/Pod）、409 与时段冲突、平均/P95、CPU/内存面板的清晰截图；截图需显示查询条件、时间轴和图例。另保存 `kubectl get deployment api`、API Pod 列表和两个 `up=1` 的查询输出。按阶段记录开始/结束时间、脚本参数与 JSON 计数、各面板观察值和原因，重点核对两个 Pod 的请求速率均出现正值。若某面板无数据，先核对实际指标名、标签、namespace 和抓取窗口，再记录原因。

图 2 使用固定范围 `2026-12-14 16:50:00–17:11:30 +08:00`：正常负载前有约 5 分钟空闲窗口，结束后覆盖超过 5 分钟恢复期。图中同时显示请求速率、409/业务冲突、5xx、平均/P95、CPU、内存和 Pod 分流。最右端的 P95 受低流量与 5 分钟窗口影响，不用于判断恢复期系统性能退化。Pod 重启面板中的数据库累计值 7 在整个截图时段保持不变；`database-0` 当前为 Running/Ready，最近一次历史重启发生在本实验开始前。较早的[全景原图](evidence/a-local/dashboard-experiment-a-recovery.png)含指标镜像切换前的旧 Pod 历史序列，不作为本次结果图。

![图 2：实验 A 空闲、正常负载、较高负载及恢复阶段的 Grafana Dashboard](evidence/a-local/dashboard-experiment-a-report.png)

| 阶段 | 北京时间起止 | 脚本参数与请求计数 | Dashboard/PromQL 证据 | 结果解释 |
| --- | --- | --- | --- | --- |
| 空闲基线 | 16:44:52 取证；正常负载前超过 10 分钟 | 未运行负载脚本 | [原始查询](evidence/a-local/E-04-a-baseline.json) | 业务 `rate` 尚无足够请求样本，两个 API 抓取目标均为 1；空结果不记作 0 req/s。 |
| 正常负载 | 16:55:07–17:00:15 | 2 秒/轮、150 轮；读 300、创建 30、预期冲突 30、取消 30；[客户端计数](evidence/a-local/E-05-a-normal.json) | [17:00:27 查询](evidence/a-local/E-05-a-normal-end.json) | API 两 Pod 分别为 0.587、0.671 req/s；409 为 0.096 req/s，业务冲突为 0.099 次/s；5xx 比例为 0。 |
| 较高负载 | 17:00:29–17:05:37 | 0.5 秒/轮、600 轮；读 1200、创建 120、预期冲突 120、取消 120；[客户端计数](evidence/a-local/E-06-a-high.json) | [17:03:00 历史查询](evidence/a-local/E-06-a-high-1703.json) | API 两 Pod 分别为 1.531、1.586 req/s；合计 3.118 req/s，约为正常阶段末 1.258 req/s 的 2.48 倍。 |
| 停止与恢复 | 17:05:37 停止；17:10:16、17:11:00 取证 | 停止发压、继续观察超过 5 分钟 | [过渡快照](evidence/a-local/E-07-a-recovery.json) · [5 分钟后查询](evidence/a-local/E-07-a-recovery-after-5m.json) | 17:10:16 合计仍为 0.193 req/s，是 5 分钟 `rate` 窗口中的尾部请求；17:11:00 两 Pod 的业务速率均为 0。 |

最后清理临时客户端：

```powershell
kubectl --context $ctx -n $ns delete pod lab3-a-load-client
```

前述[本机只读检查](evidence/E-01-a-local-readiness.txt)是部署前状态；部署后的环境与实测证据见本节和[联调文档](integration.md)。

正常与较高负载阶段的 409 都是脚本刻意发送的同一时段冲突，客户端逐次校验 `TIME_CONFLICT`；它不是服务端 5xx。两阶段均无读取失败，5xx 比例查询为 0。17:00:27 与 17:03:00 的加权平均响应时间分别为 18.4 ms、13.8 ms，P95 分别为 69.1 ms、43.6 ms；较高负载期间耗时没有升高，不能将“负载增加必然导致变慢”写成结论。API 两 Pod 的 CPU 使用合计约从 0.0505 增至 0.0882 核，内存工作集分别约从 269/263 MiB 增至 274/271 MiB。CPU、内存的变化与请求量增长方向一致，但两次快照不足以单独证明因果关系。上述耗时是 5 分钟窗口的观测值，阶段边界有混合流量。

## 6. 实验 C：API Pod 删除与恢复

目的：在持续请求中删除一个 API Pod，观察可用副本、按 Pod 的请求速率及 API 抓取目标的变化，并核对 Deployment 自动补齐副本后的恢复。选用任务书 5.3 的“API Pod 被删除”场景。本次仅在本机已部署 Lab3 监控的实验集群 `kind-venue-lab2-a` 执行，启动前确认实验 A 已完成、API 2/2 就绪、两个抓取目标 UP，且 Grafana 对应面板有数据。

实验 C 的 `--phase fault` 仅发送读请求。遇到 HTTP 非 200、连接或 JSON 解析失败时计入 `read_failures` 并继续；`http_503` 等字段记录实际状态码。这样可以观察故障过程，同时避免故障时创建预约后无法确认其 ID。实验目的不是制造 5xx；如果没有 5xx，应如实解释 Service 和双副本的作用。提前记录 API 镜像、两 Pod 名称与节点、Deployment 可用副本、两个 `up=1`、Grafana 绝对时间范围和本地时区。

在终端一中使用实验 A 已创建的 `lab3-a-load-client`，连续运行 10 分钟；保留终端窗口和 JSON 输出。若客户端 Pod 已删除，可按第 5 节的 `kubectl run`、`wait`、`cp` 重新创建。故障阶段无需预约时段，但脚本仍用场地、未来日期和时段完成启动前检查。

```powershell
# 沿用实验 A 已核对的 $ctx、$ns、$venueId、$date、$start、$end
Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'
kubectl --context $ctx -n $ns exec lab3-a-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id $venueId --date $date --start $start --end $end --phase fault --duration 600 --interval 0.5 | Tee-Object docs/lab3/evidence/a-local/E-08-a-fault-load.json
if ($LASTEXITCODE -ne 0) { throw '故障负载脚本异常退出，保留错误并停止实验' }
```

终端二重新设置相同的 `$ctx` 和 `$ns`。确认终端一已开始发压并运行约 2 分钟，记录下方基线，然后**显式选取一个当前 Ready 的 API Pod**。检查变量输出，确保名称以 `api-` 开头且属于本组应用 namespace，再删除。不要删除数据库、监控组件或整个 Deployment。

```powershell
$ctx = 'kind-venue-lab2-a'
$ns = 'venue-booking'
Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'
kubectl --context $ctx -n $ns get deployment api
kubectl --context $ctx -n $ns get pods -l 'app.kubernetes.io/component=api' -o wide
$target = '填入上方一个 Ready 的 API Pod 完整名称'
Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'
kubectl --context $ctx -n $ns delete pod $target --wait=false
kubectl --context $ctx -n $ns get pods -l 'app.kubernetes.io/component=api' -w
```

观察到替代 Pod 就绪后，使用 `Ctrl+C` 结束 `get pods -w`，再执行以下只读核对。若 Deployment 未自动恢复，不要把异常状态当作实验结束；保留事件与描述供团队排查，直到服务和抓取目标恢复正常。故障实验结束后删除临时负载客户端。

```powershell
Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'
kubectl --context $ctx -n $ns rollout status deployment/api --timeout=180s
kubectl --context $ctx -n $ns get deployment api
kubectl --context $ctx -n $ns get pods -l 'app.kubernetes.io/component=api' -o wide
kubectl --context $ctx -n $ns get events --sort-by=.metadata.creationTimestamp
```

Grafana 至少保存以下**同一绝对时间范围**的截图：① Deployment 期望/可用副本；② 按 Pod 的 API 请求速率；③ API 抓取状态。可补充 HTTP 5xx、平均/P95、Pod CPU 和重启计数。Prometheus 抓取每 15 秒一次、请求速率采用 5 分钟窗口，因此指标出现变化和恢复的时间可能滞后于 `kubectl` 事件；短暂故障也可能未落入抓取样本。旧 Pod 的 `up` 序列最终会消失，新 Pod 会以新标签出现，不能要求原 Pod 必然出现 `up=0`。结论须主要依据这些指标，`kubectl` 输出作为辅助证据。

图 3 使用固定范围 `2026-12-14 17:12:00–17:18:30 +08:00`，同时显示 Deployment 可用副本降至 1 后恢复至 2、存活 Pod 承接请求及替代 Pod 抓取状态从 0 变为 1。[完整负载时段截图](evidence/a-local/dashboard-experiment-c-complete.png)延伸至 17:23:00；旧 Pod 的请求速率因 5 分钟计算窗口暂留，不表示它删除后继续处理新请求。

![图 3：实验 C 单个 API Pod 删除及自动恢复的 Grafana Dashboard](evidence/a-local/dashboard-experiment-c-full.png)

| 时间点 | 北京时间 `+08:00` | 对应证据 | 观察与解释 |
| --- | --- | --- | --- |
| 故障前基线 | 17:12:55 | [同一时点查询](evidence/a-local/E-08-a-fault-before.json) | API 2/2；`cft2r`、`zhhrv` 两个抓取目标均为 1，两个 Pod 都有请求速率。 |
| 删除 Pod | 17:14:38 | [删除命令及状态](evidence/a-local/E-08-a-fault-events.txt) | 删除 `api-7858676868-cft2r`；命令后 Deployment 即时为 1/2，新 Pod `api-7858676868-zrtts` 创建。 |
| 首次指标异常 | 17:14:45；17:15:00 | [15 秒步长的原始时序](evidence/a-local/E-08-a-fault-timeline-full.json) | 17:14:45 新 Pod 首次被抓取为 `up=0`；17:15:00 kube-state-metrics 显示 API 可用副本 1/2。监控采样滞后于 kubectl 事件。 |
| 替代 Pod 就绪与抓取恢复 | 17:16:00 | [原始时序](evidence/a-local/E-08-a-fault-timeline-full.json) | 新 Pod `up=1`；17:16:15 可用副本恢复 2/2；17:16:30 新 Pod 首次出现正的 5 分钟请求速率。 |
| 完整负载结束并复核 | 17:22:52；17:23 后复核 | [客户端计数](evidence/a-local/E-08-a-fault-load.json) · [最终查询](evidence/a-local/E-08-a-fault-final.json) · [Targets 截图](evidence/a-local/prometheus-targets.png) | 10 分钟持续读请求共 2400 次 HTTP 200、`read_failures=0`；最终 API 2/2，当前两 Pod `up=1`。 |

本次删除的直接影响是 API 可用副本短暂降为 1，并触发替代 Pod 启动；Service 将持续读请求交给存活副本，客户端未观察到失败或 5xx。新 Pod 启动约需 82 秒，期间启动探针报告连接拒绝，随后恢复就绪与抓取。旧 Pod 的请求速率因 `rate(...[5m])` 窗口仍保留一段时间，不能据此认定它还在处理新请求。`up=0` 记录的是新 Pod 尚未准备好的抓取失败，并非旧 Pod 必然先变为 DOWN。该结果只证明本次单 Pod 删除场景下服务连续可用，不能外推为任意故障下都无中断。最终状态由[当前 Targets](evidence/a-local/E-03-a-targets.json)、Deployment 与客户端计数共同核对，并已在[联调文档](integration.md)登记。

## 7. 结论、局限与交接

实验 A 的预期是提高请求频率后，API 请求速率、预期 409 和业务冲突指标同步上升，两个副本都实际处理请求；实测与此一致。响应时间没有随负载单调上升，故不能仅凭两段短时实验判断系统容量上限。实验 C 的预期是单 Pod 删除会造成短暂的副本与抓取目标变化，并由 Deployment 自动补齐；实测中 Prometheus 记录了 1/2、随后 2/2，以及新 Pod `up=0`、随后 `up=1`，客户端在本次故障中没有失败。

最有助于解释本次行为的是“API 请求速率 · Pod”面板：它证明 Service 流量确实分配到两个副本，并显示故障后存活副本承接流量、新副本开始处理请求。判断故障和恢复仍须结合 Deployment 可用副本与 API 抓取状态。Dashboard 可回答速率、错误、延迟及副本是否变化；它不能指出某一具体请求为何慢、某次 409 的完整业务上下文，也不能独自解释启动探针连接拒绝的代码路径。这些问题需要带请求标识的应用日志和跨服务调用追踪。Prometheus 15 秒抓取与 5 分钟 `rate` 窗口使短暂变化存在采样与平滑延迟；本实验也未进行并发容量上限测试。

本机复现遇到 Maven 依赖下载缓慢、Grafana 镜像代理不可用和 Helm 4 升级字段冲突；处理过程及可复现配置见[监控说明](../../observability/README.md#windows-amd64-本机复现2026-12-14)。C 主机的实验 B 与本机实验 A/C 属于不同集群，最终小组报告由 C 整合时应分别标注 context、镜像与时间，并在[联调文档](integration.md)确认共同复核结果；本章不代称跨主机联合验收已经完成。
