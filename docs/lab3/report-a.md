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

Dashboard 由 [构建脚本](../../scripts/build-lab3-dashboard.py)生成，共 15 个面板：请求量 2 个、错误 3 个、响应时间 1 个、资源使用 2 个、工作负载与抓取状态 4 个、后台任务 3 个。默认时间范围为最近一小时，15 秒刷新。导入 Grafana 时选择 Prometheus 数据源；顶部文本变量 `namespace` 默认 `venue-booking`，若团队使用其他应用命名空间需修改。建议将实验前、负载期和恢复期固定到同一绝对时间范围截图。

下表是 JSON 中的完整 PromQL。API 查询沿用 [B 已验证的指标口径](report-b.md#给-dashboard-的-promql)，始终排除 Actuator 抓取流量；`rate(...[5m])` 先按时间序列计算再聚合，抓取间隔为 15 秒。`$namespace` 由 Grafana 文本变量替换。Kubernetes 指标名参照 kube-state-metrics 的 [Deployment](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/deployment-metrics.md)、[StatefulSet](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/statefulset-metrics.md)、[Job](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/job-metrics.md) 与 [DaemonSet](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/daemonset-metrics.md) 指标目录；团队环境的实际存在性仍需查询确认。

| 面板 | PromQL | 单位与解释  本组观察结果 |
| --- | --- | ---  --- |
| API 请求速率 · 路由/状态 | `sum by (uri, method, status) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))` | req/s；按路由模板、方法、状态码拆分  待团队实测 |
| API 请求速率 · Pod | `sum by (pod) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))` | req/s；观察 Service 分流  待团队实测 |
| HTTP 409 与 5xx | `sum by (status) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*",status=~"409|5.."}[5m]))` | req/s；409 不等于服务故障  待团队实测 |
| 预约时段冲突 | `sum(rate(venue_reservation_conflicts_total{namespace="$namespace",service="api",reason="time_conflict"}[5m]))` | 次/s；仅 TIME_CONFLICT  待团队实测 |
| 5xx 比例 | `(sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*",status=~"5.."}[5m])) or 0 * sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) > 0)` | 0–1 百分比；没有业务请求时无样本  待团队实测 |
| API 响应时间 · 平均 | `sum(rate(http_server_requests_seconds_sum{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) > 0)` | 秒；按请求数加权  待团队实测 |
| API 响应时间 · P95 | `histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])))` | 秒；跨 Pod 合并桶后估算  待团队实测 |
| Pod CPU 使用 | `sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="$namespace",container!="",container!="POD"}[5m]))` | 核；cAdvisor 容器使用量  待团队实测 |
| Pod 内存使用 | `sum by (pod) (container_memory_working_set_bytes{namespace="$namespace",container!="",container!="POD"})` | 字节；working set  待团队实测 |
| Deployment 副本 | `kube_deployment_spec_replicas{namespace="$namespace"}`；`kube_deployment_status_replicas_available{namespace="$namespace"}` | 期望/可用  待团队实测 |
| StatefulSet 副本 | `kube_statefulset_replicas{namespace="$namespace"}`；`kube_statefulset_status_replicas_ready{namespace="$namespace"}` | 期望/就绪  待团队实测 |
| Pod 容器重启 | `sum by (pod) (kube_pod_container_status_restarts_total{namespace="$namespace"})` | 次；Pod 更替会换时间序列  待团队实测 |
| 报告 Job 执行 | `kube_job_status_succeeded{namespace="$namespace",job_name=~"venue-report.*"}`；`sum by (job_name) (kube_job_status_failed{namespace="$namespace",job_name=~"venue-report.*"})` | 成功/失败 Pod 数；Job 被清理后无序列  待团队实测 |
| CronJob 最近调度距今 | `time() - kube_cronjob_status_last_schedule_time{namespace="$namespace"}` | 秒；未调度则无数据，不代表任务成功  待团队实测 |
| DaemonSet 调度/就绪 | `kube_daemonset_status_desired_number_scheduled{namespace="$namespace"}`；`kube_daemonset_status_number_ready{namespace="$namespace"}` | 期望/就绪节点数  待团队实测 |
| API 抓取状态 · Pod | `up{namespace="$namespace",service="api",endpoint="http"}` | 1 为 UP、0 为失败；旧 Pod 删除后序列会消失  待团队实测 |

Dashboard 使用 Grafana 的 JSON 导入流程。导入后需在团队环境逐项核对数据源、命名空间、各查询是否返回本组实际工作负载，并将 Job、CronJob、DaemonSet 与 `kubectl get` 对照。Grafana 导入方式见 [官方文档](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/import-dashboards/)。本地 JSON 可解析、重复生成一致；15 个面板 ID 唯一，20 条 PromQL 与本表逐条一致且通过语法解析。该检查没有连接 Prometheus，不能证明序列在团队环境中存在。2026-12-14 本机的 `kind-venue-lab2-a` 已恢复连接，但没有监控组件且仍运行旧 API 镜像；因此未宣称 Dashboard 已在 Grafana 中运行。

<!-- 待补截图：团队 Grafana 中完整 Dashboard，应显示数据源、namespace、时间范围和六类面板；建议文件：附件/lab3-dashboard-overview.png -->

## 5. 实验 A：团队集群执行步骤（待实测）

目的：在同一套部署中比较空闲、正常负载、较高负载和恢复阶段的请求速率、409 与 5xx、平均/P95 耗时及 Pod CPU/内存，并确认两个 API Pod 各自处理请求。只有 C 登记团队 context、命名空间、Grafana 数据源、API 镜像及两个 UP 抓取目标后开始。实验场地必须开放且预约窗口无人占用；应使用测试数据。

从仓库根目录打开 PowerShell，填入团队实际配置并检查工作负载。`$date` 必须是北京时间明天或更晚，`$venueId`、`$start`、`$end` 必须与场地实际开放时间一致。

```powershell
$ctx = '填入团队 Kubernetes context'
$ns = 'venue-booking'
$venueId = 4
$date = '填入未来日期 YYYY-MM-DD'
$start = '10:00'
$end = '10:30'
kubectl --context $ctx -n $ns get deployment api
kubectl --context $ctx -n $ns get pods -l 'app.kubernetes.io/component=api' -o wide
kubectl --context $ctx -n $ns get service api
```

先在 Grafana 导入 [Dashboard JSON](../../observability/dashboards/venue-booking-lab3.json)，选择团队 Prometheus 数据源，设置 `namespace=$ns`。检查 API 请求速率、Deployment、StatefulSet 及 Pod 资源面板是否有数据。以团队环境的 `up{namespace="venue-booking",service="api",endpoint="http"}` 核对两个独立 API 目标均为 1；若应用 namespace 不同，同步修改查询。记录当前北京时间和 API 两副本的就绪状态。等待至少 5 分钟作为空闲基线。

使用集群内的临时 Python Pod 发压，确保请求实际经过 Service。临时 Pod 与 API 同处应用 namespace；镜像若无法拉取，应由团队按实际可用镜像替换，不要把失败当成负载结果。

```powershell
kubectl --context $ctx -n $ns run lab3-load-client --image=python:3.12-alpine --restart=Never --command -- sleep 7200
kubectl --context $ctx -n $ns wait --for=condition=Ready pod/lab3-load-client --timeout=120s
kubectl --context $ctx -n $ns cp scripts/load-test.py lab3-load-client:/tmp/load-test.py
kubectl --context $ctx -n $ns exec lab3-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id $venueId --date $date --start $start --end $end --phase normal --duration 300 --interval 2 --write-every 5 | Tee-Object docs/lab3/evidence/E-04-a-normal.json
if ($LASTEXITCODE -ne 0) { throw '正常负载阶段失败，停止实验并检查控制台错误' }
kubectl --context $ctx -n $ns exec lab3-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id $venueId --date $date --start $start --end $end --phase high --duration 300 --interval 0.5 --write-every 5 | Tee-Object docs/lab3/evidence/E-05-a-high.json
if ($LASTEXITCODE -ne 0) { throw '较高负载阶段失败，停止实验并检查控制台错误' }
```

两阶段结束后停止发压，继续观察至少 5 分钟作为恢复期。较高负载阶段的周期仅为设计值；若 CPU、内存或响应错误表明本地集群资源不足，应停止并记录当时配置，不应继续加压。脚本输出的每项响应计数用于核对 HTTP 与业务语义指标；若脚本报错，必须保留错误输出并分析，不能只用最后的成功截图替代。

Grafana 中将时间范围设为覆盖四阶段的**绝对北京时间范围**。保存一张完整 Dashboard 截图，以及请求速率（路由/Pod）、409 与时段冲突、平均/P95、CPU/内存面板的清晰截图；截图需显示查询条件、时间轴和图例。另保存 `kubectl get deployment api`、API Pod 列表和两个 `up=1` 的查询输出。按阶段记录开始/结束时间、脚本参数与 JSON 计数、各面板观察值和原因，重点核对两个 Pod 的请求速率均出现正值。若某面板无数据，先核对实际指标名、标签、namespace 和抓取窗口，再记录原因。

<!-- 待补截图：实验 A 同一绝对时间范围内的请求速率、按 Pod 分流、409/时段冲突、平均/P95、CPU/内存；建议文件：附件/lab3-a-request-and-latency.png、附件/lab3-a-pod-and-resources.png -->

| 阶段 | 北京时间起止 | 脚本参数与请求计数 | Dashboard/PromQL 证据 | 结果解释 |
| --- | --- | --- | --- | --- |
| 空闲基线 | 待实测 | 无脚本请求 | 待截图 | 待实测 |
| 正常负载 | 待实测 | `E-04-a-normal.json` 待生成 | 待截图 | 待实测 |
| 较高负载 | 待实测 | `E-05-a-high.json` 待生成 | 待截图 | 待实测 |
| 停止与恢复 | 待实测 | 停止发压 | 待截图 | 待实测 |

最后清理临时客户端：

```powershell
kubectl --context $ctx -n $ns delete pod lab3-load-client
```

本节是执行步骤，**尚无团队集群实测结果**。2026-12-14 的[本机只读检查](evidence/E-01-a-local-readiness.txt)确认 Lab2 集群可连接、API 恢复至 2/2，但该集群仍使用 Lab2 镜像且没有监控 namespace，不能据此完成 Lab3 实验。实验完成后将实际 context、镜像、时间、截图及分析写回本节，并在 [联调文档](integration.md)登记对应证据。实验 C 的 Pod 删除与恢复时间线需在实验 A 的正常负载验证后另行实施。

## 6. 实验 C：API Pod 删除与恢复（执行方案，待实测）

目的：在持续请求中删除本组的一个 API Pod，观察可用副本、按 Pod 的请求速率及 API 抓取目标的变化，并核对 Deployment 自动补齐副本后的恢复。选用任务书 5.3 的“API Pod 被删除”场景。只在团队确认的 Lab3 实验集群操作；实验前必须已完成实验 A 的正常负载验证、API 两副本 2/2 就绪、两个抓取目标 UP，且 Grafana 的三个对应面板有数据。不要在 `kind-venue-lab2-a` 上执行以下故障操作。

实验 C 的 `--phase fault` 仅发送读请求。遇到 HTTP 非 200、连接或 JSON 解析失败时计入 `read_failures` 并继续；`http_503` 等字段记录实际状态码。这样可以观察故障过程，同时避免故障时创建预约后无法确认其 ID。实验目的不是制造 5xx；如果没有 5xx，应如实解释 Service 和双副本的作用。提前记录 API 镜像、两 Pod 名称与节点、Deployment 可用副本、两个 `up=1`、Grafana 绝对时间范围和本地时区。

在终端一中使用实验 A 已创建的 `lab3-load-client`，连续运行 10 分钟；保留终端窗口和 JSON 输出。若客户端 Pod 已删除，可按第 5 节的 `kubectl run`、`wait`、`cp` 重新创建。故障阶段无需预约时段，但脚本仍用场地、未来日期和时段完成启动前检查。

```powershell
# 沿用实验 A 已核对的 $ctx、$ns、$venueId、$date、$start、$end
Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'
kubectl --context $ctx -n $ns exec lab3-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id $venueId --date $date --start $start --end $end --phase fault --duration 600 --interval 0.5 | Tee-Object docs/lab3/evidence/E-06-a-fault-load.json
if ($LASTEXITCODE -ne 0) { throw '故障负载脚本异常退出，保留错误并停止实验' }
```

终端二重新设置相同的 `$ctx` 和 `$ns`。确认终端一已开始发压并运行约 2 分钟，记录下方基线，然后**显式选取一个当前 Ready 的 API Pod**。检查变量输出，确保名称以 `api-` 开头且属于本组应用 namespace，再删除。不要删除数据库、监控组件或整个 Deployment。

```powershell
$ctx = '填入已核对的团队 Kubernetes context'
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

<!-- 待补截图：实验 C 故障前后同一时间范围的 Deployment 副本、API 按 Pod 请求速率、API 抓取状态；建议文件：附件/lab3-c-fault-timeline.png -->

| 时间点 | 北京时间 `+08:00` | 对应证据 | 观察与解释 |
| --- | --- | --- | --- |
| 故障前基线 | 待实测 | 2/2、两个 UP、请求分布截图 | 待实测 |
| 删除 Pod | 待实测 | 命令输出、Pod 名称 | 待实测 |
| 首次指标异常 | 待实测 | 至少两个 Dashboard 面板 | 待实测 |
| 替代 Pod 就绪 | 待实测 | Deployment/Pod 输出 | 待实测 |
| 指标恢复 | 待实测 | 副本、抓取状态、请求速率截图 | 待实测 |

只有确认最终 API 2/2、两个当前 API Pod 的 `up=1`、业务请求恢复正常后才填写恢复结论。异常或未恢复时原样记录，通知团队处理。实验 C 的最终截图和时间线在团队环境实测后补入本节及[联调文档](integration.md)。
