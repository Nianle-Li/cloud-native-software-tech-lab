# Lab 3：Grafana Dashboard 与业务负载、故障观测

## 1. 实验范围与环境

本章报告场地预约系统的 Grafana Dashboard、正常业务负载实验 A 和单个 API Pod 删除实验 C。2026 年 12 月 14 日，实验在 Windows 主机的本地 kind 集群 `kind-venue-lab2-a` 完成；该集群已列入[本组 Lab 2 验收记录](../lab2/acceptance.md)，不是外部或他组集群。系统在实验前已有两个就绪 API 副本；Prometheus 对两个副本分别建立抓取目标。实验 A 验证请求量、业务冲突、响应时间和 Pod 资源使用的变化；实验 C 验证单 Pod 删除时的服务连续性与指标恢复。实验 B 由另一台主机执行，见[工作负载实验记录](report-c.md)；两个集群的证据不混用。

| 项目 | 本次实验配置 |
| --- | --- |
| 集群 | Kubernetes v1.34.11；三个 Ready 节点；`standard` StorageClass；应用命名空间 `venue-booking` |
| 监控 | `monitoring` 命名空间；Helm v4.3.3；`kps` release；kube-prometheus-stack Chart 96.2.1；Prometheus 15 秒抓取间隔 |
| 业务 API | `venue-booking-api:lab3-a-c9c329f-20261214-amd64`；Deployment 2/2；指标端点 `/actuator/prometheus` |
| Dashboard | UID `venue-booking-lab3`；Prometheus 数据源 UID `prometheus`；变量 `namespace=venue-booking` |

[环境与组件快照](evidence/a-local/E-02-a-environment.txt)记录节点、Helm release、监控 Pod、PVC 和 API 镜像；[Grafana 健康与面板配置](evidence/a-local/E-03-a-grafana.json)记录数据源查询成功、15 个面板及错误纵轴设置。监控栈和镜像在本机的安装方式、镜像代理调整与访问命令见[监控环境说明](../../observability/README.md#windows-amd64-本机复现2026-12-14)。

## 2. 指标采集与 Dashboard 设计

API 使用 B 接入的 Spring Boot Actuator 与 Micrometer 指标；指标名称、类型、主要标签与业务含义的完整清单见[指标接入报告](report-b.md)。`monitoring/venue-booking-api` ServiceMonitor 根据 Service 发现两个 API Pod。图 1 显示两个 `/actuator/prometheus` 目标均为 UP，且 Pod 标签不同。[完整 Targets 页面](evidence/a-local/prometheus-targets.png)与[原始目标响应](evidence/a-local/E-03-a-targets.json)保留了查询条件和抓取状态。选图是实验后对同两个 Pod 的复核，原始响应采集于 17:18:07 +08:00。

<img src="附件/图1-API抓取目标.png" width="75%" alt="Prometheus 中两个 API 抓取目标均为 UP">

图 1　API 的两个独立抓取目标均为 UP。

Dashboard 由[构建脚本](../../scripts/build-lab3-dashboard.py)生成，[导入 JSON](../../observability/dashboards/venue-booking-lab3.json)含 15 个面板，覆盖任务书要求的请求量、错误、响应时间、资源使用、工作负载状态和后台任务六类。API 查询限定 `uri=~"/api/.*"`，排除 Actuator 抓取本身。请求速率和错误速率采用 `rate(...[5m])`：5 分钟内含约 20 次抓取，既能形成可计算的斜率，也能保留本次 5 分钟负载阶段的趋势；阶段边界因此会混入前一阶段的样本。平均耗时由请求总耗时增长率除以请求数增长率，P95 则先跨 Pod 合并直方图桶，再用 `histogram_quantile` 估计。5xx 比例在有业务请求时以 5xx 速率除以总请求速率；无业务请求时不将空结果误报为 0%。

表 2 按指标列出导入 JSON 中使用的 PromQL、含义与本机观察结果；一个面板有多条查询时分别列出。`$namespace` 是 Grafana 变量；Pod CPU/内存来自 cAdvisor，工作负载与后台任务来自 kube-state-metrics。实验 A 负载阶段[20 条查询的同一时点响应](evidence/a-local/E-05-a-normal-end.json)均有序列。错误速率面板采用自适应纵轴，5xx 比例面板将 0–1 的计算值显示为 0–100%，避免低速 409 曲线被压平或出现 10000% 刻度。

| 面板 | PromQL | 单位与解释 | 本机观察结果 |
| --- | --- | --- | --- |
| API 请求速率 · 路由/状态 | `sum by (uri, method, status) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))` | req/s；按路由模板、方法、状态码拆分 | GET/POST 与 200/201/409 路由序列均出现，故意冲突可与读请求区分。 |
| API 请求速率 · Pod | `sum by (pod) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))` | req/s；观察 Service 分流 | 正常末两 Pod 0.587/0.671 req/s；较高负载 1.531/1.586 req/s。 |
| HTTP 409 与 5xx | `sum by (status) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*",status=~"409\|5.."}[5m]))` | req/s；409 不等于服务故障 | 正常末 409 为 0.096 req/s，较高负载 0.246 req/s；本次无 5xx。 |
| 预约时段冲突 | `sum(rate(venue_reservation_conflicts_total{namespace="$namespace",service="api",reason="time_conflict"}[5m]))` | 次/s；仅 TIME_CONFLICT | 正常末 0.099 次/s，较高负载 0.246 次/s，与脚本冲突计数一致。 |
| 5xx 比例 | `(sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*",status=~"5.."}[5m])) or 0 * sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) > 0)` | 查询结果为 0–1，Grafana 显示为 0–100%；无业务请求时无样本 | 有业务请求时显示 0%；空闲无样本时不把空结果解释为 0%。 |
| API 响应时间 · 平均 | `sum(rate(http_server_requests_seconds_sum{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) > 0)` | 秒；按请求数加权 | 正常末 18.4 ms，较高负载 13.8 ms；按请求数加权。 |
| API 响应时间 · P95 | `histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])))` | 秒；跨 Pod 合并桶后估算 | 正常末 69.1 ms，较高负载 43.6 ms；是直方图桶估计值。 |
| Pod CPU 使用 | `sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="$namespace",container!="",container!="POD"}[5m]))` | 核；cAdvisor 容器使用量 | API 两 Pod 合计约 0.0505 核增至 0.0883 核。 |
| Pod 内存使用 | `sum by (pod) (container_memory_working_set_bytes{namespace="$namespace",container!="",container!="POD"})` | 字节；working set | API 两 Pod 工作集由约 269/263 MiB 增至 275/271 MiB。 |
| Deployment 副本 | `kube_deployment_spec_replicas{namespace="$namespace"}`；`kube_deployment_status_replicas_available{namespace="$namespace"}` | 期望/可用 | 正常 API 2/2；故障窗口可用副本 1/2，再恢复 2/2。 |
| StatefulSet 副本 | `kube_statefulset_replicas{namespace="$namespace"}`；`kube_statefulset_status_replicas_ready{namespace="$namespace"}` | 期望/就绪 | database StatefulSet 期望/就绪为 1/1。 |
| Pod 容器重启 | `sum by (pod) (kube_pod_container_status_restarts_total{namespace="$namespace"})` | 次；Pod 更替会换时间序列 | 当前 API Pod 重启计数为 0；Pod 删除是更换序列。 |
| 报告 Job 执行 | `kube_job_status_succeeded{namespace="$namespace",job_name=~"venue-report.*"}`；`sum by (job_name) (kube_job_status_failed{namespace="$namespace",job_name=~"venue-report.*"})` | 成功/失败 Pod 数；Job 被清理后无序列 | 既有 venue-report Job 的成功序列为 1；本机未重新运行实验 B。 |
| CronJob 最近调度距今 | `time() - kube_cronjob_status_last_schedule_time{namespace="$namespace"}` | 秒；未调度则无数据，不代表任务成功 | 本机最近调度距今约 3.59 周；不用于证明本轮 CronJob 执行。 |
| DaemonSet 调度/就绪 | `kube_daemonset_status_desired_number_scheduled{namespace="$namespace"}`；`kube_daemonset_status_number_ready{namespace="$namespace"}` | 期望/就绪节点数 | node-check DaemonSet 在两个符合条件的 worker 节点 2/2。 |
| API 抓取状态 · Pod | `up{namespace="$namespace",service="api",endpoint="http"}` | 1 为 UP、0 为失败；旧 Pod 删除后序列会消失 | 正常两 API Pod 均为 1；故障时新 Pod 曾为 0，随后为 1。 |

## 3. 实验 A：正常业务负载

### 3.1 目的与方法

实验比较空闲、正常负载、较高负载和停止发压后的恢复阶段。集群内临时客户端访问 `http://api:8080`，请求经过 Kubernetes Service，因而可以用按 Pod 的速率核对实际分流。选用开放时间为 08:00–22:00 的测试场地 18，以及 2026-12-16 10:00–10:30 的空闲预约时段。客户端每轮读取场地列表和预约列表；每 5 轮创建一笔预约，随后对相同时段提交必然冲突的预约并校验 HTTP 409 与 `TIME_CONFLICT`，最后取消先前创建的预约。[负载脚本](../../scripts/load-test.py)将响应计数写为 JSON；预约取消后数据库仍保留历史记录。

正常阶段持续 300 秒，每 2 秒一轮；较高负载阶段持续 300 秒，每 0.5 秒一轮。两阶段使用同一场地、时段和写请求比例，停止发压后继续观察超过 5 分钟。主要执行命令如下，客户端 Pod 内的 `/tmp/load-test.py` 来自仓库脚本：

```powershell
kubectl --context kind-venue-lab2-a -n venue-booking exec lab3-a-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id 18 --date 2026-12-16 --start 10:00 --end 10:30 --phase normal --duration 300 --interval 2 --write-every 5
kubectl --context kind-venue-lab2-a -n venue-booking exec lab3-a-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id 18 --date 2026-12-16 --start 10:00 --end 10:30 --phase high --duration 300 --interval 0.5 --write-every 5
```

### 3.2 结果与分析

图 2 将 Grafana 固定为北京时间 16:50:00–17:11:30，显示负载前空闲、两档负载和完整恢复期。截图包括请求速率、409/时段冲突、5xx 比例、平均/P95 耗时、CPU/内存及两个 API Pod 的分流。数据库 Pod 的累计重启数在该时段保持不变；其最近一次历史重启发生在本实验前，不属于本次负载故障。右端低流量时的 P95 波动不用于判断性能退化。

<img src="附件/图2-正常负载与恢复.png" width="100%" alt="实验 A 四阶段 Grafana Dashboard">

图 2　实验 A 的空闲、正常负载、较高负载及恢复阶段；时间范围和命名空间显示在截图顶部。

| 阶段 | 北京时间（2026-12-14，+08:00） | 客户端与 Prometheus 证据 | 主要观察 |
| --- | --- | --- | --- |
| 空闲基线 | 16:44:52 取证；16:55 前无负载脚本 | [基线查询](evidence/a-local/E-04-a-baseline.json) | 两个 API 目标 `up=1`；业务 `rate` 无足够样本，空结果不等于 0 req/s。 |
| 正常负载 | 16:55:07–17:00:15 | [客户端计数](evidence/a-local/E-05-a-normal.json)；[17:00:27 查询](evidence/a-local/E-05-a-normal-end.json) | 150 轮，读请求 300 次、创建/预期冲突/取消各 30 次；两个 API Pod 分别为 0.587、0.671 req/s。 |
| 较高负载 | 17:00:29–17:05:37 | [客户端计数](evidence/a-local/E-06-a-high.json)；[17:03:00 查询](evidence/a-local/E-06-a-high-1703.json) | 600 轮，读请求 1200 次、创建/预期冲突/取消各 120 次；两个 API Pod 分别为 1.531、1.586 req/s。 |
| 停止与恢复 | 17:05:37 停止；17:10:16、17:11:00 取证 | [过渡查询](evidence/a-local/E-07-a-recovery.json)；[5 分钟后查询](evidence/a-local/E-07-a-recovery-after-5m.json) | 17:10:16 仍有 0.193 req/s 的窗口尾部流量；17:11:00 两个 Pod 的业务速率均为 0。 |

正常阶段末 API 合计 1.258 req/s，较高负载阶段 17:03:00 合计 3.118 req/s，约为前者的 2.48 倍；两个 Pod 在两阶段都有正速率，证明本次请求确实经过 Service 分流。409 速率从 0.096 升至 0.246 req/s，业务 `TIME_CONFLICT` 速率从 0.099 升至 0.246 次/s，与脚本产生的预期冲突方向一致。409 是特意触发的业务拒绝，不能解释为 5xx 服务故障；两阶段客户端读取失败数为 0，有业务请求时 5xx 比例为 0%。

正常与较高负载取证点的平均响应时间分别为 18.4 ms、13.8 ms，P95 分别为 69.1 ms、43.6 ms；响应时间并未随本次负载增加而升高。两个 API Pod 的 CPU 合计约从 0.0505 增至 0.0883 核，内存工作集分别约从 269/263 MiB 增至 275/271 MiB。资源使用与请求量增长方向相符，但短时、非饱和实验不能推断容量上限，也不能单凭两个快照证明因果关系。临时负载客户端在实验后已删除。

## 4. 实验 C：单个 API Pod 删除与恢复

### 4.1 目的与方法

任务书允许从多种故障或变化场景中至少选择一种。本实验在持续读请求期间删除一个 API Pod，观察 Deployment 可用副本、按 Pod 请求速率及抓取状态，再核对自动补齐与服务恢复。故障前 API 为 2/2，两个 Targets 均 UP。只读负载于 17:12:35 开始、17:22:52 结束，仅发送场地与预约列表读请求，避免在 Pod 更替时留下无法确认的写请求；客户端对 HTTP 非 200、连接和解析失败累计 `read_failures`。主要命令为：

```powershell
kubectl --context kind-venue-lab2-a -n venue-booking exec lab3-a-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id 18 --date 2026-12-16 --start 10:00 --end 10:30 --phase fault --duration 600 --interval 0.5
kubectl --context kind-venue-lab2-a -n venue-booking delete pod api-7858676868-cft2r --wait=false
kubectl --context kind-venue-lab2-a -n venue-booking rollout status deployment/api --timeout=180s
```

### 4.2 时间线与观测结果

图 3 固定北京时间 17:12:00–17:18:30，至少同时呈现可用副本、按 Pod 的请求速率和抓取状态三种独立观测；[完整 10 分钟负载图](evidence/a-local/dashboard-experiment-c-complete.png)延伸至 17:23:00。旧 Pod 的 5 分钟速率在删除后短暂保留，是滑动窗口计算结果，并不表示其仍在处理新请求。

<img src="附件/图3-单Pod故障与恢复.png" width="100%" alt="实验 C 单个 API Pod 删除与恢复">

图 3　API 可用副本短暂从 2 降至 1、替代 Pod 抓取由 0 恢复为 1，存活 Pod 持续处理请求。

| 事件 | 北京时间（2026-12-14，+08:00） | 指标与辅助证据 |
| --- | --- | --- |
| 正常基线 | 17:12:55 | [同一时点查询](evidence/a-local/E-08-a-fault-before.json)：API 2/2，`cft2r` 与 `zhhrv` 两目标均为 `up=1`，两个 Pod 均有请求。 |
| 删除旧 Pod | 17:14:38 | [删除命令与即时状态](evidence/a-local/E-08-a-fault-events.txt)：删除 `api-7858676868-cft2r`，Deployment 即时为 1/2，替代 Pod `api-7858676868-zrtts` 创建。 |
| 指标异常 | 17:14:45；17:15:00 | [15 秒步长时序](evidence/a-local/E-08-a-fault-timeline-full.json)：新 Pod 首次抓取 `up=0`；随后 kube-state-metrics 记录 API 可用副本 1/2。 |
| 指标恢复 | 17:16:00；17:16:15；17:16:30 | 新 Pod `up=1`，可用副本回到 2/2，新 Pod 首次出现正的 5 分钟请求速率，均见[同一时序](evidence/a-local/E-08-a-fault-timeline-full.json)。无需人工扩容。 |
| 负载结束与最终核对 | 17:22:52；17:23 后 | [客户端计数](evidence/a-local/E-08-a-fault-load.json)：1200 轮、2400 次 HTTP 200，`read_failures=0`；[最终查询](evidence/a-local/E-08-a-fault-final.json)与[Pod 状态](evidence/a-local/E-08-a-fault-events.txt)确认 API 2/2、当前两目标 `up=1`。 |

新 Pod 从删除命令到首次被抓取为 UP 约经历 82 秒；其启动探针在此期间出现连接拒绝，随后自行恢复。Prometheus 与 kube-state-metrics 的 15 秒采样使指标时间晚于 kubectl 即时状态。持续读请求未出现客户端失败或 5xx，说明本次单 Pod 删除时 Service 将请求交给存活副本；这个结果不保证其他故障类型或更高负载下也不会中断。旧 Pod 的 `up` 序列消失，新 Pod 先 `up=0` 后 `up=1`，不能把新 Pod 的抓取失败说成旧 Pod 返回了 0。实验后确认 API 2/2、两个当前目标均 UP，监控组件正常。

## 5. 讨论与结论

实验 A 观察到请求速率、预期 409 和业务冲突指标随负载上升，两个 API 副本均承担请求；实验 C 观察到单 Pod 删除引起的短暂副本下降、抓取失败及自动恢复。最有用的单个面板是“API 请求速率 · Pod”：它既能验证 Service 分流，也能显示故障后存活副本承接请求、新副本开始处理请求；判断恢复仍需同时查看 Deployment 副本和 `up`。

指标能说明“何时、多少、是否恢复”，却无法独立确定某次 409 的完整业务上下文、某个请求的慢路径或启动探针失败的代码原因。这些问题需要带请求标识的应用日志及调用追踪。5 分钟 `rate` 窗口平滑了短时变化，低流量时 P95 容易受样本不足影响；本次未进行并发容量上限测试。本机复现中的 Maven 下载、Grafana 镜像代理及 Helm 4 升级问题和解决过程见[监控环境说明](../../observability/README.md#windows-amd64-本机复现2026-12-14)。本次故障注入仅作用于已用于本组 Lab 2 验收的 `kind-venue-lab2-a / venue-booking`；它符合任务书“不要在非本组实验集群上进行故障实验”的操作边界。分工计划原拟在统一集群联调，而 A 的实验 A/C 与 C 主机的实验 B 实际使用不同集群；报告已分别标注 context、镜像、时间范围与证据，复核记录见[联调文档](integration.md)。统一集群复测为团队原计划中的补充验证，本次未执行；任务书未明确要求三组实验必须在同一集群完成。
