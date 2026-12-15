# 3. 指标接入与采集

## 3.1 API 指标接入

| 项目 | 配置 |
| --- | --- |
| 指标库 | Spring Boot 3.4.5 Actuator、Micrometer Prometheus Registry |
| 指标端点 | `GET /actuator/prometheus`，复用 API Service 的 `http:8080` |
| 直方图 | `management.metrics.distribution.percentiles-histogram.http.server.requests=true` |
| HTTP 标签 | MVC 为匹配的接口提供路由模板，例如 `/api/venues/{id}`、`/api/reports/{jobId}`。Micrometer 使用模板和状态等有限维度。业务计数的唯一自定义标签是固定枚举值 `reason="time_conflict"`。 |
| 访问链路 | Prometheus 从集群内访问 API Pod。API Service 是 ClusterIP，前端 Nginx 只代理 `/api/`。 |

HTTP 指标依赖与配置由 `8b0f2d5` 引入。`ReservationMetrics` 注册计数器，`ReservationService` 在业务分支触发计数，提交为 `2ca7d6c`。ServiceMonitor 提交为 `e645c14`。[Maven 依赖](../../api/pom.xml) · [应用配置](../../api/src/main/resources/application.yml) · [计数器](../../api/src/main/java/com/example/venuebooking/service/ReservationMetrics.java) · [预约服务](../../api/src/main/java/com/example/venuebooking/service/ReservationService.java)

## 3.2 业务语义指标

- `venue_reservation_creations_total` 在预约创建事务提交后加一。
- `venue_reservation_conflicts_total{reason="time_conflict"}` 在现有的 ACTIVE 预约重叠检查拒绝请求时加一。关闭场地（`VENUE_CLOSED`）和预约已开始后取消（`CANCELLATION_CLOSED`）也可能返回 HTTP 409，各有独立错误码，均不计入本指标。
- `venue_reservations_cancelled_total` 在预约首次从 ACTIVE 变为 CANCELLED 且事务提交后加一。重复取消再次返回 200，业务计数保持不变。

三个 Counter 在每个 API 进程启动时从零开始。趋势图先对各时间序列计算 `rate()` 或 `increase()`，再跨 Pod 聚合。历史预约和短暂进程在两次抓取之间发生的事件应从数据库或日志核对。报告 Job 和 CronJob 的执行结果沿用 kube-state-metrics 的 Kubernetes 工作负载指标。

首次抓取测试发现 Prometheus 客户端会处理保留的 `_created` 后缀。创建计数改用 `venue.reservation.creations` 注册，抓取和查询均验证了导出名 `venue_reservation_creations_total`。

## 3.3 指标目录

| 指标 | 来源组件 | 类型 | 主要标签 | 含义 |
| --- | --- | --- | --- | --- |
| `http_server_requests_seconds_count` | API（Micrometer Timer） | Counter（Timer 累计计数） | `method`、`uri`、`status`、`outcome`、`error`、`exception` | 请求次数、QPS、HTTP 409 和 5xx |
| `http_server_requests_seconds_sum` | API（Micrometer Timer） | Counter（Timer 累计耗时） | 同上 | 平均响应耗时，单位秒 |
| `http_server_requests_seconds_bucket` | API（Micrometer Timer） | Histogram（累计桶） | 同上及 `le` | 估算 P95（按 `le` 合并全部 `/api/.*` 请求桶），单位秒 |
| `venue_reservation_creations_total`、`venue_reservations_cancelled_total` | API（Micrometer Counter） | Counter | Kubernetes 目标标签（`namespace`、`service`、`pod` 等） | 验证提交后业务动作数 |
| `venue_reservation_conflicts_total` | API（Micrometer Counter） | Counter | Kubernetes 目标标签及 `reason` | 单独统计预约时段冲突 |
| `up` | Prometheus | Gauge | `namespace`、`service`、`pod`、`instance` | 核对每个 API Pod 的抓取状态 |
| `container_cpu_usage_seconds_total` | cAdvisor | Counter | `namespace`、`pod`、`container` | Pod CPU 使用（`rate` 后为核） |
| `container_memory_working_set_bytes` | cAdvisor | Gauge | `namespace`、`pod`、`container` | Pod 内存工作集 |
| `kube_deployment_spec_replicas`、`kube_deployment_status_replicas_available` | kube-state-metrics | Gauge | `namespace`、`deployment` | Deployment 期望/可用副本 |
| `kube_statefulset_replicas`、`kube_statefulset_status_replicas_ready` | kube-state-metrics | Gauge | `namespace`、`statefulset` | StatefulSet 期望/就绪副本 |
| `kube_pod_container_status_restarts_total` | kube-state-metrics | Counter | `namespace`、`pod`、`container` | Pod 容器重启次数 |
| `kube_job_status_active`、`kube_job_status_succeeded`、`kube_job_status_failed` | kube-state-metrics | Gauge | `namespace`、`job_name` | Job 运行中、成功/失败的 Pod 数（不是累计任务 Counter） |
| `kube_job_owner` | kube-state-metrics | Gauge | `namespace`、`job_name`、`owner_name`、`owner_kind` | 识别 Job 所属 CronJob |
| `kube_cronjob_status_last_schedule_time` | kube-state-metrics | Gauge | `namespace`、`cronjob` | 最近调度时间，配合 `time()` 计算距今秒数 |
| `kube_daemonset_status_desired_number_scheduled`、`kube_daemonset_status_number_ready` | kube-state-metrics | Gauge | `namespace`、`daemonset` | DaemonSet 期望/就绪节点数 |

抓取结果中的 `pod`、`namespace`、`service` 等目标标签来自 Kubernetes 服务发现。

## 3.4 ServiceMonitor 和部署

API 已经有稳定的 Service 标签与命名端口，因此采用 ServiceMonitor 复用 Lab 2 API Service 的 `http:8080`。`monitoring/venue-booking-api` 带有 `release: kps`，根据 `app.kubernetes.io/name=venue-booking` 与 `app.kubernetes.io/component=api` 匹配 `venue-booking` namespace 的 API Service。Prometheus Operator 根据这项配置生成服务发现规则，Prometheus 分别访问该 Service 后端各 Pod 的 `/actuator/prometheus`，间隔 15 秒、超时 5 秒。[API Service](../../k8s/base/api-service.yaml) · [ServiceMonitor](../../k8s/monitoring/api-servicemonitor.yaml) · [Helm values](../../observability/values.yaml)

在已有 Lab 2 工作负载和 C 安装的监控栈就绪后，从仓库根目录执行。用实际团队 context 替换示例值，kind 镜像名和集群名也按实际部署方式取值。

```sh
context=kind-venue-lab3
namespace=venue-booking
image=venue-booking-api:lab3-b-20261213-r1

docker build -t "$image" api
kind load docker-image "$image" --name venue-lab3
kubectl --context "$context" -n "$namespace" set image deployment/api api="$image"
kubectl --context "$context" -n "$namespace" rollout status deployment/api --timeout=180s
kubectl --context "$context" get prometheus -A \
  -o custom-columns=NAMESPACE:.metadata.namespace,NAME:.metadata.name,MONITOR_SELECTOR:.spec.serviceMonitorSelector,NAMESPACE_SELECTOR:.spec.serviceMonitorNamespaceSelector
kubectl --context "$context" apply --dry-run=server -f k8s/monitoring/api-servicemonitor.yaml
kubectl --context "$context" apply -f k8s/monitoring/api-servicemonitor.yaml
kubectl --context "$context" -n monitoring get svc
```

清单按 Helm release `kps`、监控 namespace `monitoring` 和应用 namespace `venue-booking` 提供默认值。其他环境分别核对或调整 `metadata.labels.release`、`metadata.namespace`、`spec.namespaceSelector.matchNames`。使用 `venue-booking-final` 时，下面 PromQL 的 `namespace` 也要同步切换。创建手动报告时通过触发脚本的 `--image` 指定同一 API 镜像，团队统一部署时由 A/C 同步 CronJob 的镜像标签。

若 Docker Desktop 导出的镜像索引包含其他平台，可按节点架构用 `docker image save --platform linux/arm64 -o /tmp/venue-lab3-api.tar "$image"` 导出，再用 `kind load image-archive /tmp/venue-lab3-api.tar --name venue-lab3` 导入。AMD64 节点使用 `linux/amd64`。

通过 `kubectl -n monitoring port-forward svc/<实际 Prometheus Service> 9090:9090` 本地访问 Prometheus，打开 **Status → Targets**，筛选 `serviceMonitor/monitoring/venue-booking-api/0`。对照 API Deployment 的就绪副本数、Targets 的 distinct `pod` 和 `up=1`。单 Pod 指标可通过 `kubectl -n venue-booking port-forward pod/<实际 API Pod> 18080:8080` 和 `curl http://127.0.0.1:18080/actuator/prometheus` 检查。多副本请求分布从集群内客户端经 `http://api:8080` 建立独立连接来验证。

B 在隔离集群 `kind-venue-lab3-b` 使用 Kubernetes v1.34.11、Helm release `kps`、kube-prometheus-stack 96.2.1 和 Prometheus 3.17.0。API Deployment 为 2/2，两个 Pod 分别在两个 worker 上，Prometheus 目标各为 UP 且 `lastError` 为空。[隔离集群 Targets 截图](evidence/E-02-b-api-targets.png) · [抓取 JSON](evidence/E-03-b-prometheus.json)

C 在团队集群 `kind-venue-lab2`（应用 `venue-booking`，监控 `monitoring`）从源码 `2707100` 构建镜像 `venue-booking-api:lab3-c-2707100-20261214`，通过 Lab 3 overlay 同步更新 API 与 CronJob。2026-12-14 10:39:00 +08:00，API 就绪 2/2，`api-7cc5874757-6bqm4` 与 `api-7cc5874757-9r66k` 两个独立目标均为 UP，`up=1` 且 `lastError` 为空。B 对照 C 归档的 Kubernetes 和 Prometheus 输出完成复核。[团队部署步骤](../../observability/README.md#部署-b-的指标版本) · [镜像信息](evidence/c-team/api-image.json) · [就绪快照](evidence/c-team/team-ready.json)

![C 于 2026-12-14 10:42:34 +08:00 在团队集群采集的 Prometheus Targets，两个 API 目标均 UP](evidence/c-team/prometheus-targets.png)

## 3.5 指标正确性验证

### B 的本地实测

2026-12-13 北京时间 12:02:33–12:03:50，在隔离集群使用 `venue-booking/lab3-b-client` 发出合成业务请求，实测镜像为 `venue-booking-api:lab3-b-20261213-local`。该镜像将提交 `2ca7d6c` 通过 Maven 构建的 jar 安装到已有 Lab 2 API 运行镜像，复用原 Java 启动入口。集群由一个 control-plane 和两个 worker 组成。

先在测试场地 #4 上完成一轮预约、重叠请求、取消和重复取消。等待两个抓取周期后读取累计计数作为基线。12:03:09 在次日测试窗口重复流程，生成预约 #2。经 Service 发送 `GET /api/instance` 与 `GET /api/venues/{id}`，每次请求都建立新连接。12:03:50 读取累计计数及下方 5 分钟查询结果。[请求、抓取标签、镜像摘要及原始查询结果](evidence/E-03-b-prometheus.json)

| 核对项 | 实测 |
| --- | --- |
| 创建与冲突 | `POST /api/reservations` 返回 201、409，409 的错误码为 `TIME_CONFLICT`。两个 HTTP 状态计数各增加 1，创建和时段冲突两个业务计数也各增加 1。 |
| 幂等取消 | 两次取消均返回 200 和相同的 `cancelled_at`。`POST /api/reservations/{id}/cancel` 的 HTTP 200 计数增加 2，取消业务计数增加 1。 |
| 双副本分布 | 经 API Service 的 32 次实例查询中，两个 Pod 分别响应 12、20 次。按 Pod 的业务请求速率查询也同时有两条正值序列。 |
| 5xx 比例 | 测量窗口存在业务流量，5xx 比例为 0；HTTP 409 序列有正值。 |
| 平均与 P95 | 同一批 5 分钟查询，平均响应时间约 18.4 ms，P95 约 118.3 ms。这是少量样本的分布估算，性能对比使用实验 A 的负载阶段。 |
| 报告回归 | 同一镜像启动的 `venue-report-lab3-b-20261213` Job 完成 1/1，经报告 API 查询为 `MANUAL / SUCCEEDED`。 |

计数截图使用 `@ 1797134630` 固定至北京时间 12:03:50。201 和 409 各累计 2 次，分别包含预热的一次与正式核对的一次。HTTP 与业务计数的速率会受首次出现时间和抓取对齐影响，核对实际事件数使用请求前后的累计值差。[201/409 查询截图](evidence/E-03-b-http-counts.png)

同日 12:22:49–12:23:06，对仓库 Dockerfile 从源码构建的 `venue-booking-api:lab3-b-20261213-r1` 单独复验。隔离集群滚动更新中出现探针超时，顺序启动首个副本后恢复至 2/2。两个新 Pod 均为 UP，预约 #3 的 HTTP 响应与计数增量再次匹配，并查询到场地详情接口的耗时直方图。[最终镜像、Pod 和复验结果](evidence/E-03-b-prometheus.json)

后端使用 PostgreSQL Testcontainers 跑完 22 项测试。新增用例从真实内嵌 Tomcat 抓取指标，核对事务回滚、HTTP 计数与耗时桶、路径模板，以及查询参数、Job ID 和预约文本的测试标记没有进入指标正文。B 在 A/B/C 合入后的 `develop` 基线 `c9c329f` 上复跑同一命令，22 项均通过。[后端测试摘要](evidence/E-03-b-backend-test-summary.txt)

`E-03-b-prometheus.json` 中的 8 条查询固定在该集群 2026-12-13 12:03:50 +08:00 的采样时刻（含 7 条 Dashboard API 查询与 1 条按 `uri`/`status` 拆分的 409/5xx 排查变体），均有返回，平均 `18.4 ms`、P95 `118.3 ms`；该文件同时记录两个 API 目标均为 UP。

### 团队集群交叉复核

2026-12-14 10:37:12–10:37:13 +08:00，C 经集群内 `http://api:8080` 对测试场地 #4 的次日 14:00–14:30 时段发起单轮冒烟。创建 201、`TIME_CONFLICT` 409、取消 200 各一次，读请求成功。10:39:00 的 HTTP 累计快照中，三条对应 `POST` 序列的值均为 1，取消使用 `/api/reservations/{id}/cancel` 路由模板。团队记录只发出一次取消，首次取消和重复请求合计只增加一次业务计数的验证见 B 的隔离集群记录。[冒烟输出](evidence/c-team/metrics-smoke.json) · [HTTP 累计快照](evidence/c-team/team-ready.json)

B 将已合入的 Dashboard JSON 展开为 `namespace="venue-booking"`，逐项对照 C 在 10:39:00 +08:00 归档的 **7 个 API 面板、8 条 PromQL**。表达式、指标名和过滤标签均匹配，查询均成功且有返回。HTTP 409/5xx 面板按状态汇总，下文的排查查询额外按路由拆分。数值对应本轮短时冒烟。[Dashboard JSON](../../observability/dashboards/venue-booking-lab3.json) · [团队查询响应](evidence/c-team/dashboard-queries.json) · [Grafana 数据源健康](evidence/c-team/grafana-datasource-health.json)

| 核对项 | 团队证据与解释 |
| --- | --- |
| HTTP 请求量和分流 | 速率查询返回两个 Pod，其中一个当时约 `0.0719 req/s`，另一个为 `0`。独立的 32 次 Service 请求分别由两个 Pod 响应 20、12 次，分流依据为客户端实例记录。[Service 请求明细](evidence/c-team/service-distribution.json) |
| HTTP 409 与时段冲突 | HTTP 409 的累计值为 `1`，当时的 5 分钟速率为 `0`。时段冲突业务计数的速率约 `0.00347 次/s`。HTTP 时间序列首次被抓取时可能已经为 `1`，后续样本持平即可产生 `0` 速率。业务 Counter 启动时已注册，可先抓到 `0`。本轮归档提供瞬时值，首样本的具体变化需用原始时间序列确认。 |
| 5xx 比例 | 有可观测的业务流量，5xx 比例为 `0`。查询以 `/api/` 的全部请求速率为分母，409 计入分母。 |
| 平均与 P95 | 两个 Pod 均有 HTTP 耗时桶。同一组 5 分钟过滤条件下平均约 `6.07 ms`、P95 约 `44.66 ms`。负载对比使用实验 A 各阶段，结合请求量解读。 |

实验 A 核对实际事件数时，先采集 Counter 基线和结束值，记录客户端响应计数，并核对测量期间是否有 Pod 重启或替换。新出现的 HTTP 状态序列可结合原始累计值和请求记录判断。实验 C 对照 Deployment 可用副本、`up`、按 Pod 请求速率和客户端失败数。旧 Pod 可能先出现 `up=0`，也可能在服务发现移除后直接从即时查询消失。5 分钟速率仍可能反映窗口内的历史请求。断连或超时可能只有客户端记录，HTTP 5xx 只覆盖被 API 记录的服务端响应。

### 给 Dashboard 的 PromQL

应用窗口取 `5m`，在 15 秒抓取间隔下约覆盖 20 个样本。短时检查可在已有至少两次抓取的条件下使用较短窗口。查询按业务路由模板过滤，避开 Actuator 探针和自抓取流量。进行实验对比时固定查询过滤器和窗口。

**抓取状态，按 Pod**

```promql
up{namespace="venue-booking",service="api",endpoint="http"}
```

**每秒请求数，按接口、方法、状态码**

```promql
sum by (uri, method, status) (
  rate(http_server_requests_seconds_count{namespace="venue-booking",service="api",uri=~"/api/.*"}[5m])
)
```

**每秒请求数，按 Pod**

```promql
sum by (pod) (
  rate(http_server_requests_seconds_count{namespace="venue-booking",service="api",uri=~"/api/.*"}[5m])
)
```

**HTTP 409 与 5xx，按路径和状态码**

```promql
sum by (uri, status) (
  rate(http_server_requests_seconds_count{namespace="venue-booking",service="api",uri=~"/api/.*",status=~"409|5.."}[5m])
)
```

**预约时段冲突速率**

```promql
sum(rate(venue_reservation_conflicts_total{namespace="venue-booking",service="api",reason="time_conflict"}[5m]))
```

**5xx 请求比例**

```promql
(
  sum(rate(http_server_requests_seconds_count{namespace="venue-booking",service="api",uri=~"/api/.*",status=~"5.."}[5m]))
  or
  0 * sum(rate(http_server_requests_seconds_count{namespace="venue-booking",service="api",uri=~"/api/.*"}[5m]))
)
/
(
  sum(rate(http_server_requests_seconds_count{namespace="venue-booking",service="api",uri=~"/api/.*"}[5m])) > 0
)
```

有业务流量且 5xx 序列尚未出现时比例为 0。业务流量为零时没有比例样本。Grafana 使用 0–1 百分比单位。

**平均响应时间，秒**

```promql
sum(rate(http_server_requests_seconds_sum{namespace="venue-booking",service="api",uri=~"/api/.*"}[5m]))
/
(
  sum(rate(http_server_requests_seconds_count{namespace="venue-booking",service="api",uri=~"/api/.*"}[5m])) > 0
)
```

用累计耗时增速除以请求数增速，按请求量自然加权。

**P95 响应时间，秒**

```promql
histogram_quantile(
  0.95,
  sum by (le) (
    rate(http_server_requests_seconds_bucket{namespace="venue-booking",service="api",uri=~"/api/.*"}[5m])
  )
)
```

按 `le` 汇总全部 `/api/.*` 请求的桶（同时跨 Pod、路由、方法和状态）以后，由 `histogram_quantile` 在目标桶内估算分位点。P95 查询未加 `> 0` 过滤，无请求时各桶速率为 0，`histogram_quantile` 会返回 `NaN`（见[恢复期查询](evidence/a-local/E-07-a-recovery-after-5m.json)），表示样本不足而非 0 ms。与平均耗时一起读取时，两条查询采用同一组路由和窗口。低请求量时可结合 QPS 判断样本是否足够。

## 总报告第 6、7 章供稿

**总结与反思（B）**。最有用的组合是按 Pod 的请求速率与抓取状态。前者帮助判断哪些副本处理了业务流量，后者显示 Prometheus 能否抓取各目标。15 秒采样、5 分钟窗口和单机 kind 环境会影响短时变化的解读。定位某次拒绝应查看 API 错误码和该时间点的日志。定位单次慢请求可结合请求日志或追踪进一步区分应用处理、锁等待与数据库访问。

**分工与问题解决（B）**。B 负责 API 指标、三项预约计数、ServiceMonitor、指标测试与 API 面板查询复核。创建计数初次导出时遇到 `_created` 保留后缀，改用 `venue.reservation.creations` 注册后验证导出名 `venue_reservation_creations_total`。团队冒烟发现 HTTP 409 瞬时速率与累计值表象不同，通过累计快照、业务计数速率和同批客户端输出核对。实现提交和证据见 3.1、3.4、3.5 节。
