# Lab 3 实验报告：场地预约系统可观测性

成员：A 李佳凝、B 张玳瑗、C 吴柯蝶。

[项目仓库与实验原始证据](https://github.com/Nianle-Li/cloud-native-software-tech-lab)

<style>
@media print {
  figure { break-inside: avoid; margin: 12px 0; text-align: center; }
  figure img { display: block; max-width: 100%; height: auto; margin: 0 auto; }
  figure.dashboard img { max-height: 235mm; width: auto; }
  figcaption { margin-top: 6px; }
  td code { overflow-wrap: anywhere; }
}
</style>

## 1. 目标与实验范围

在 Lab 2 场地预约系统上接入 API 与 Kubernetes 指标，通过 Prometheus 和 Grafana 观察业务请求、错误、响应时间、资源及工作负载；用正常负载实验 A、工作负载实验 B 和单 Pod 故障实验 C 验证指标与系统行为的一致性。

| 实验批次 | 集群 / 主机 | API 镜像 | 实验时间（2026-12-14，北京时间 +08:00） | 证据目录 |
| --- | --- | --- | --- | --- |
| 实验 A、C | A 的 Windows amd64 / kind-venue-lab2-a | venue-booking-api:lab3-a-c9c329f-20261214-amd64 | A：16:44:52 基线，16:55:07–17:11:00 负载与恢复；C：17:12:35–17:22:52 | lab3/evidence/a-local/ |
| 实验 B、团队冒烟 | C 的 ARM64 / kind-venue-lab2 | venue-booking-api:lab3-c-2707100-20261214 | 10:32:01 基线，10:37 手动任务，10:38:40–10:39:26 自动调度与恢复，10:39:43 最终取证，10:42 截图 | lab3/evidence/c-team/ |
| 指标补充验证 | B 的隔离 kind-venue-lab3-b | lab3-b-20261213-local / lab3-b-20261213-r1 | 12-13 12:02:33–12:23:06；12-14 复查 | lab3/evidence/E-03-b-prometheus.json |

两组正式实验均在本组集群中执行，应用 namespace 均为 `venue-booking`，监控 namespace 均为 `monitoring`；同名 namespace、release 和 Dashboard UID 不代表同一集群。B 的隔离验证不替代 A/C 负载与故障实验，也不替代 C 的实验 B。截图、Pod 名、镜像和查询值只在各自批次内解释。

## 2. 环境部署与架构

### 2.1 C 主机监控平台与实验 B 环境

2026-12-14 在 C 主机沿用 Lab2 集群；本次代码基线为 develop `2707100`，实施分支 `codex/lab3-c-observability`。不修改 `venue-booking-final` 的应用和数据，Lab3 实验使用 `venue-booking`。

| 项目 | 实际配置 |
| --- | --- |
| Docker Desktop Server | 29.2.1，11 CPU，约 7.65 GiB 内存 |
| Kubernetes | kind 集群 venue-lab2；context kind-venue-lab2；v1.34.11；ARM64；1 control-plane + 2 worker |
| 应用 / 监控 namespace | venue-booking / monitoring |
| Helm / Chart | Helm 3.20.0；release kps；kube-prometheus-stack 96.2.1 |
| 主要监控镜像 | Prometheus 3.17.0；Grafana 13.4.0；Operator 0.95.2；node-exporter 1.13.1 |
| 抓取 / 规则周期 | 15s / 15s；API 抓取超时 5s；Dashboard rate 窗口 5m |
| 存储 | standard StorageClass；Prometheus 5Gi PVC、保留 7d；Grafana 1Gi PVC；均 Bound |
| API 镜像 | venue-booking-api:lab3-c-2707100-20261214；仓库标准 api/Dockerfile 从源码构建 |
| Grafana 数据源 | UID prometheus；http://kps-kube-prometheus-stack-prometheus.monitoring:9090/ |

镜像摘要及构建信息见 [API 镜像](lab3/evidence/c-team/api-image.json)，部署版本见 [Helm release](lab3/evidence/c-team/helm-releases.json)。组件实际镜像和状态以 [最终运行快照](lab3/evidence/c-team/experiment-b-final.json) 为准。

使用 [Helm values](../observability/values.yaml) 和 [Lab3 镜像 overlay](../k8s/lab3/kustomization.yaml)，API 与 CronJob 使用同一新镜像。安装、访问及恢复步骤见 [监控 README](../observability/README.md)。Grafana 密码随机生成，保存在集群 Secret，不进入仓库。Prometheus 与 Grafana 的本机端口分别为 9090 与 3000。

为本地资源适配关闭 Alertmanager，关闭绑定 localhost 的 kind controller-manager、scheduler、etcd、kube-proxy 抓取；保留 API、apiserver、kubelet/cAdvisor、kube-state-metrics、node-exporter。该调整不影响必做业务和工作负载观测。Prometheus/Grafana 使用 PVC，但 kind 节点删除后数据不保证保留，故单独保存实验结果。


### 2.2 A 主机实验 A/C 环境

| 项目 | 本次实验配置 |
| --- | --- |
| Docker 资源 | Windows amd64，22 CPU，约 15.42 GiB 内存 |
| 集群 | Kubernetes v1.34.11；三个 Ready 节点；`standard` StorageClass；应用命名空间 `venue-booking` |
| 监控 | `monitoring` 命名空间；Helm v4.3.3；`kps` release；kube-prometheus-stack Chart 96.2.1；Prometheus 15 秒抓取间隔 |
| 业务 API | `venue-booking-api:lab3-a-c9c329f-20261214-amd64`；Deployment 2/2；指标端点 `/actuator/prometheus` |
| Dashboard | UID `venue-booking-lab3`；Prometheus 数据源 UID `prometheus`；变量 `namespace=venue-booking` |

[环境与组件快照](lab3/evidence/a-local/E-02-a-environment.txt)记录节点、Helm release、监控 Pod、PVC 和 API 镜像；[Grafana 健康与面板配置](lab3/evidence/a-local/E-03-a-grafana.json)记录数据源查询成功、15 个面板及错误纵轴设置。监控栈和镜像在本机的安装方式、镜像代理调整与访问命令见[监控环境说明](../observability/README.md#windows-amd64-本机复现2026-12-14)。


### 2.3 采集架构



![团队可观测性架构](lab3/architecture/observability.svg)

[可编辑 Mermaid 架构源](lab3/architecture/observability.mmd)


ServiceMonitor 不代理指标；Operator 根据其 selector 配置服务发现，Prometheus 实际分别访问 API Pod 端点。kube-state-metrics 反映控制器对象状态，cAdvisor 反映容器资源，node-exporter 反映节点资源。业务 `node-check` DaemonSet 与监控 node-exporter 是不同工作负载，需分别解释其调度数量。

## 3. 指标接入与采集

### 3.1 API 指标接入

| 项目 | 配置 |
| --- | --- |
| 指标库 | Spring Boot 3.4.5 Actuator、Micrometer Prometheus Registry |
| 指标端点 | `GET /actuator/prometheus`，复用 API Service 的 `http:8080` |
| 直方图 | `management.metrics.distribution.percentiles-histogram.http.server.requests=true` |
| HTTP 标签 | MVC 为匹配的接口提供路由模板，例如 `/api/venues/{id}`、`/api/reports/{jobId}`。Micrometer 使用模板和状态等有限维度。业务计数的唯一自定义标签是固定枚举值 `reason="time_conflict"`。 |
| 访问链路 | Prometheus 从集群内访问 API Pod。API Service 是 ClusterIP，前端 Nginx 只代理 `/api/`。 |

HTTP 指标依赖与配置由 `8b0f2d5` 引入。`ReservationMetrics` 注册计数器，`ReservationService` 在业务分支触发计数，提交为 `2ca7d6c`。ServiceMonitor 提交为 `e645c14`。[Maven 依赖](../api/pom.xml) · [应用配置](../api/src/main/resources/application.yml) · [计数器](../api/src/main/java/com/example/venuebooking/service/ReservationMetrics.java) · [预约服务](../api/src/main/java/com/example/venuebooking/service/ReservationService.java)

### 3.2 业务语义指标

- `venue_reservation_creations_total` 在预约创建事务提交后加一。
- `venue_reservation_conflicts_total{reason="time_conflict"}` 在现有的 ACTIVE 预约重叠检查拒绝请求时加一。关闭场地（`VENUE_CLOSED`）和预约已开始后取消（`CANCELLATION_CLOSED`）也可能返回 HTTP 409，各有独立错误码，均不计入本指标。
- `venue_reservations_cancelled_total` 在预约首次从 ACTIVE 变为 CANCELLED 且事务提交后加一。重复取消再次返回 200，业务计数保持不变。

三个 Counter 在每个 API 进程启动时从零开始。趋势图先对各时间序列计算 `rate()` 或 `increase()`，再跨 Pod 聚合。历史预约和短暂进程在两次抓取之间发生的事件应从数据库或日志核对。报告 Job 和 CronJob 的执行结果沿用 kube-state-metrics 的 Kubernetes 工作负载指标。

首次抓取测试发现 Prometheus 客户端会处理保留的 `_created` 后缀。创建计数改用 `venue.reservation.creations` 注册，抓取和查询均验证了导出名 `venue_reservation_creations_total`。

### 3.3 指标目录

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

### 3.4 ServiceMonitor 和部署

API 已经有稳定的 Service 标签与命名端口，因此采用 ServiceMonitor 复用 Lab 2 API Service 的 `http:8080`。`monitoring/venue-booking-api` 带有 `release: kps`，根据 `app.kubernetes.io/name=venue-booking` 与 `app.kubernetes.io/component=api` 匹配 `venue-booking` namespace 的 API Service。Prometheus Operator 根据这项配置生成服务发现规则，Prometheus 分别访问该 Service 后端各 Pod 的 `/actuator/prometheus`，间隔 15 秒、超时 5 秒。[API Service](../k8s/base/api-service.yaml) · [ServiceMonitor](../k8s/monitoring/api-servicemonitor.yaml) · [Helm values](../observability/values.yaml)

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

B 在隔离集群 `kind-venue-lab3-b` 使用 Kubernetes v1.34.11、Helm release `kps`、kube-prometheus-stack 96.2.1 和 Prometheus 3.17.0。API Deployment 为 2/2，两个 Pod 分别在两个 worker 上，Prometheus 目标各为 UP 且 `lastError` 为空。[隔离集群 Targets 截图](lab3/evidence/E-02-b-api-targets.png) · [抓取 JSON](lab3/evidence/E-03-b-prometheus.json)

C 在团队集群 `kind-venue-lab2`（应用 `venue-booking`，监控 `monitoring`）从源码 `2707100` 构建镜像 `venue-booking-api:lab3-c-2707100-20261214`，通过 Lab 3 overlay 同步更新 API 与 CronJob。2026-12-14 10:39:00 +08:00，API 就绪 2/2，`api-7cc5874757-6bqm4` 与 `api-7cc5874757-9r66k` 两个独立目标均为 UP，`up=1` 且 `lastError` 为空。B 对照 C 归档的 Kubernetes 和 Prometheus 输出完成复核。[团队部署步骤](../observability/README.md#部署-b-的指标版本) · [镜像信息](lab3/evidence/c-team/api-image.json) · [就绪快照](lab3/evidence/c-team/team-ready.json)

![C 于 2026-12-14 10:42:34 +08:00 在团队集群采集的 Prometheus Targets，两个 API 目标均 UP](lab3/evidence/c-team/prometheus-targets.png)

### 3.5 指标正确性验证

#### B 的本地实测

2026-12-13 北京时间 12:02:33–12:03:50，在隔离集群使用 `venue-booking/lab3-b-client` 发出合成业务请求，实测镜像为 `venue-booking-api:lab3-b-20261213-local`。该镜像将提交 `2ca7d6c` 通过 Maven 构建的 jar 安装到已有 Lab 2 API 运行镜像，复用原 Java 启动入口。集群由一个 control-plane 和两个 worker 组成。

先在测试场地 #4 上完成一轮预约、重叠请求、取消和重复取消。等待两个抓取周期后读取累计计数作为基线。12:03:09 在次日测试窗口重复流程，生成预约 #2。经 Service 发送 `GET /api/instance` 与 `GET /api/venues/{id}`，每次请求都建立新连接。12:03:50 读取累计计数及下方 5 分钟查询结果。[请求、抓取标签、镜像摘要及原始查询结果](lab3/evidence/E-03-b-prometheus.json)

| 核对项 | 实测 |
| --- | --- |
| 创建与冲突 | `POST /api/reservations` 返回 201、409，409 的错误码为 `TIME_CONFLICT`。两个 HTTP 状态计数各增加 1，创建和时段冲突两个业务计数也各增加 1。 |
| 幂等取消 | 两次取消均返回 200 和相同的 `cancelled_at`。`POST /api/reservations/{id}/cancel` 的 HTTP 200 计数增加 2，取消业务计数增加 1。 |
| 双副本分布 | 经 API Service 的 32 次实例查询中，两个 Pod 分别响应 12、20 次。按 Pod 的业务请求速率查询也同时有两条正值序列。 |
| 5xx 比例 | 测量窗口存在业务流量，5xx 比例为 0；HTTP 409 序列有正值。 |
| 平均与 P95 | 同一批 5 分钟查询，平均响应时间约 18.4 ms，P95 约 118.3 ms。这是少量样本的分布估算，性能对比使用实验 A 的负载阶段。 |
| 报告回归 | 同一镜像启动的 `venue-report-lab3-b-20261213` Job 完成 1/1，经报告 API 查询为 `MANUAL / SUCCEEDED`。 |

计数截图使用 `@ 1797134630` 固定至北京时间 12:03:50。201 和 409 各累计 2 次，分别包含预热的一次与正式核对的一次。HTTP 与业务计数的速率会受首次出现时间和抓取对齐影响，核对实际事件数使用请求前后的累计值差。[201/409 查询截图](lab3/evidence/E-03-b-http-counts.png)

同日 12:22:49–12:23:06，对仓库 Dockerfile 从源码构建的 `venue-booking-api:lab3-b-20261213-r1` 单独复验。隔离集群滚动更新中出现探针超时，顺序启动首个副本后恢复至 2/2。两个新 Pod 均为 UP，预约 #3 的 HTTP 响应与计数增量再次匹配，并查询到场地详情接口的耗时直方图。[最终镜像、Pod 和复验结果](lab3/evidence/E-03-b-prometheus.json)

后端使用 PostgreSQL Testcontainers 跑完 22 项测试。新增用例从真实内嵌 Tomcat 抓取指标，核对事务回滚、HTTP 计数与耗时桶、路径模板，以及查询参数、Job ID 和预约文本的测试标记没有进入指标正文。B 在 A/B/C 合入后的 `develop` 基线 `c9c329f` 上复跑同一命令，22 项均通过。[后端测试摘要](lab3/evidence/E-03-b-backend-test-summary.txt)

`E-03-b-prometheus.json` 中的 8 条查询固定在该集群 2026-12-13 12:03:50 +08:00 的采样时刻（含 7 条 Dashboard API 查询与 1 条按 `uri`/`status` 拆分的 409/5xx 排查变体），均有返回，平均 `18.4 ms`、P95 `118.3 ms`；该文件同时记录两个 API 目标均为 UP。

#### 团队集群交叉复核

2026-12-14 10:37:12–10:37:13 +08:00，C 经集群内 `http://api:8080` 对测试场地 #4 的次日 14:00–14:30 时段发起单轮冒烟。创建 201、`TIME_CONFLICT` 409、取消 200 各一次，读请求成功。10:39:00 的 HTTP 累计快照中，三条对应 `POST` 序列的值均为 1，取消使用 `/api/reservations/{id}/cancel` 路由模板。团队记录只发出一次取消，首次取消和重复请求合计只增加一次业务计数的验证见 B 的隔离集群记录。[冒烟输出](lab3/evidence/c-team/metrics-smoke.json) · [HTTP 累计快照](lab3/evidence/c-team/team-ready.json)

B 将已合入的 Dashboard JSON 展开为 `namespace="venue-booking"`，逐项对照 C 在 10:39:00 +08:00 归档的 **7 个 API 面板、8 条 PromQL**。表达式、指标名和过滤标签均匹配，查询均成功且有返回。HTTP 409/5xx 面板按 `status` 汇总，下方排查查询可继续按 `uri` 定位具体接口。数值对应本轮短时冒烟。[Dashboard JSON](../observability/dashboards/venue-booking-lab3.json) · [团队查询响应](lab3/evidence/c-team/dashboard-queries.json) · [Grafana 数据源健康](lab3/evidence/c-team/grafana-datasource-health.json)

按接口和状态码排查 HTTP 409 与 5xx 可使用同一组业务请求和 5 分钟过滤条件。

```promql
sum by (uri, status) (
  rate(http_server_requests_seconds_count{namespace="venue-booking",service="api",uri=~"/api/.*",status=~"409|5.."}[5m])
)
```

| 核对项 | 团队证据与解释 |
| --- | --- |
| HTTP 请求量和分流 | 速率查询返回两个 Pod，其中一个当时约 `0.0719 req/s`，另一个为 `0`。独立的 32 次 Service 请求分别由两个 Pod 响应 20、12 次，分流依据为客户端实例记录。[Service 请求明细](lab3/evidence/c-team/service-distribution.json) |
| HTTP 409 与时段冲突 | HTTP 409 的累计值为 `1`，当时的 5 分钟速率为 `0`。时段冲突业务计数的速率约 `0.00347 次/s`。HTTP 时间序列首次被抓取时可能已经为 `1`，后续样本持平即可产生 `0` 速率。业务 Counter 启动时已注册，可先抓到 `0`。本轮归档提供瞬时值，首样本的具体变化需用原始时间序列确认。 |
| 5xx 比例 | 有可观测的业务流量，5xx 比例为 `0`。查询以 `/api/` 的全部请求速率为分母，409 计入分母。 |
| 平均与 P95 | 两个 Pod 均有 HTTP 耗时桶。同一组 5 分钟过滤条件下平均约 `6.07 ms`、P95 约 `44.66 ms`。负载对比使用实验 A 各阶段，结合请求量解读。 |

实验 A 核对实际事件数时，先采集 Counter 基线和结束值，记录客户端响应计数，并核对测量期间是否有 Pod 重启或替换。新出现的 HTTP 状态序列可结合原始累计值和请求记录判断。实验 C 对照 Deployment 可用副本、`up`、按 Pod 请求速率和客户端失败数。旧 Pod 可能先出现 `up=0`，也可能在服务发现移除后直接从即时查询消失。5 分钟速率仍可能反映窗口内的历史请求。断连或超时可能只有客户端记录，HTTP 5xx 只覆盖被 API 记录的服务端响应。


## 4. Dashboard 设计与 PromQL

API 使用 B 接入的 Spring Boot Actuator 与 Micrometer 指标；指标名称、类型、主要标签与业务含义的完整清单见[第 3 章](#3-指标接入与采集)。`monitoring/venue-booking-api` ServiceMonitor 根据 Service 发现两个 API Pod。图 1 显示两个 `/actuator/prometheus` 目标均为 UP，且 Pod 标签不同。[完整 Targets 页面](lab3/evidence/a-local/prometheus-targets.png)与[原始目标响应](lab3/evidence/a-local/E-03-a-targets.json)保留了查询条件和抓取状态。选图是实验后对同两个 Pod 的复核，原始响应采集于 17:18:07 +08:00。

<figure>
  <img src="lab3/附件/图1-API抓取目标.png" width="75%" alt="Prometheus 中两个 API 抓取目标均为 UP">
  <figcaption>图 1　API 的两个独立抓取目标均为 UP。</figcaption>
</figure>

Dashboard 由[构建脚本](../scripts/build-lab3-dashboard.py)生成，[导入 JSON](../observability/dashboards/venue-booking-lab3.json)含 15 个面板，覆盖任务书要求的请求量、错误、响应时间、资源使用、工作负载状态和后台任务六类。API 查询限定 `uri=~"/api/.*"`，排除 Actuator 抓取本身。请求速率和错误速率采用 `rate(...[5m])`：5 分钟内含约 20 次抓取，既能形成可计算的斜率，也能保留本次 5 分钟负载阶段的趋势；阶段边界因此会混入前一阶段的样本。平均耗时由请求总耗时增长率除以请求数增长率；P95 则先按 `le` 汇总全部 `/api/.*` 请求的直方图桶（同时跨 Pod、路由、方法和状态），再用 `histogram_quantile` 估计。P95 查询未加 `> 0` 过滤，无请求时各桶速率为 0，`histogram_quantile` 会返回 `NaN`（见[恢复期查询](lab3/evidence/a-local/E-07-a-recovery-after-5m.json)），表示样本不足而非 0 ms。5xx 比例在有业务请求时以 5xx 速率除以总请求速率；无业务请求时不将空结果误报为 0%。

表 1 按面板列出实际 PromQL、含义和观察结果，完整查询亦见附录 A。`$namespace` 在本次实验中为 `venue-booking`；Pod CPU/内存来自 cAdvisor，工作负载与后台任务来自 kube-state-metrics。实验 A 负载阶段的[20 条查询响应](lab3/evidence/a-local/E-05-a-normal-end.json)均有序列。错误速率面板采用自适应纵轴，5xx 比例面板将 0–1 的计算值显示为 0–100%。B 的排查查询按 `uri`/`status` 拆分，正式 Dashboard 错误面板按 `status` 汇总。表中数值主要来自 A 集群；实验 B 的本轮任务执行结果来自 C 集群，两者不构成同一集群的连续观测。

表 1　Dashboard 面板、PromQL、含义与实测结果。

| 面板 | PromQL | 单位与解释 | 实测结果及集群 |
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
| 报告 Job 执行 | `kube_job_status_succeeded{namespace="$namespace",job_name=~"venue-report.*"}`；`sum by (job_name) (kube_job_status_failed{namespace="$namespace",job_name=~"venue-report.*"})` | 成功/失败 Pod 数；Job 被清理后无序列 | A 集群既有 Job 成功序列为 1；C 集群本轮手动 Job 与自动子 Job 均成功，见 5.2 节。 |
| CronJob 最近调度距今 | `time() - kube_cronjob_status_last_schedule_time{namespace="$namespace"}` | 秒；未调度则无数据，不代表任务成功 | A 集群最近调度距今约 3.59 周，不用于证明本轮执行；C 集群于 10:39 自动调度，见 5.2 节。 |
| DaemonSet 调度/就绪 | `kube_daemonset_status_desired_number_scheduled{namespace="$namespace"}`；`kube_daemonset_status_number_ready{namespace="$namespace"}` | 期望/就绪节点数 | node-check DaemonSet 在两个符合条件的 worker 节点 2/2。 |
| API 抓取状态 · Pod | `up{namespace="$namespace",service="api",endpoint="http"}` | 1 为 UP、0 为失败；旧 Pod 删除后序列会消失 | 正常两 API Pod 均为 1；故障时新 Pod 曾为 0，随后为 1。 |

## 5. 实验步骤、结果与分析

### 5.1 实验 A：正常业务负载

#### 5.1.1 目的与方法

实验比较空闲、正常负载、较高负载和停止发压后的恢复阶段。集群内临时客户端访问 `http://api:8080`，请求经过 Kubernetes Service，因而可以用按 Pod 的速率核对实际分流。选用开放时间为 08:00–22:00 的测试场地 18，以及 2026-12-16 10:00–10:30 的空闲预约时段。客户端每轮读取场地列表和预约列表；每 5 轮创建一笔预约，随后对相同时段提交必然冲突的预约并校验 HTTP 409 与 `TIME_CONFLICT`，最后取消先前创建的预约。[负载脚本](../scripts/load-test.py)将响应计数写为 JSON；预约取消后数据库仍保留历史记录。

正常阶段持续 300 秒，每 2 秒一轮。较高负载阶段持续 300 秒，每 0.5 秒一轮。两阶段使用同一场地、时段和写请求比例，停止发压后继续观察超过 5 分钟。以下命令记录实测参数。复跑前先创建客户端 Pod、复制脚本，并将预约日期改为北京时间明天或更晚，选用当前集群中开放场地的空闲时段。完整命令见[实验 A/C 复现步骤](../observability/README.md#复现实验-ac)。

```powershell
kubectl --context kind-venue-lab2-a -n venue-booking exec lab3-a-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id 18 --date 2026-12-16 --start 10:00 --end 10:30 --phase normal --duration 300 --interval 2 --write-every 5
kubectl --context kind-venue-lab2-a -n venue-booking exec lab3-a-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id 18 --date 2026-12-16 --start 10:00 --end 10:30 --phase high --duration 300 --interval 0.5 --write-every 5
```

#### 5.1.2 结果与分析

图 2 将 Grafana 固定为北京时间 16:50:00–17:11:30，显示负载前空闲、两档负载和完整恢复期。截图包括请求速率、409/时段冲突、5xx 比例、平均/P95 耗时、CPU/内存及两个 API Pod 的分流。数据库 Pod 的累计重启数在该时段保持不变；其最近一次历史重启发生在本实验前，不属于本次负载故障。右端低流量时的 P95 波动不用于判断性能退化。

<figure class="dashboard">
  <img src="lab3/附件/图2-正常负载与恢复.png" alt="实验 A 四阶段 Grafana Dashboard">
  <figcaption>图 2　实验 A 的空闲、正常负载、较高负载及恢复阶段；时间范围和命名空间显示在截图顶部。</figcaption>
</figure>

| 阶段 | 北京时间（2026-12-14，+08:00） | 客户端与 Prometheus 证据 | 主要观察 |
| --- | --- | --- | --- |
| 空闲基线 | 16:44:52 取证；16:55 前无负载脚本 | [基线查询](lab3/evidence/a-local/E-04-a-baseline.json) | 两个 API 目标 `up=1`；业务 `rate` 无足够样本，空结果不等于 0 req/s。 |
| 正常负载 | 16:55:07–17:00:15 | [客户端计数](lab3/evidence/a-local/E-05-a-normal.json)；[17:00:27 查询](lab3/evidence/a-local/E-05-a-normal-end.json) | 150 轮，读请求 300 次、创建/预期冲突/取消各 30 次；两个 API Pod 分别为 0.587、0.671 req/s。 |
| 较高负载 | 17:00:29–17:05:37 | [客户端计数](lab3/evidence/a-local/E-06-a-high.json) · [17:03:00 计算，17:11:11 补采](lab3/evidence/a-local/E-06-a-high-1703.json) | 600 轮，读请求 1200 次、创建/预期冲突/取消各 120 次。两个 API Pod 分别为 1.531、1.586 req/s。 |
| 停止与恢复 | 17:05:37 停止；17:10:16 即时查询；17:11:00 历史计算时点 | [过渡查询](lab3/evidence/a-local/E-07-a-recovery.json)；[18:11:04 补采的历史查询](lab3/evidence/a-local/E-07-a-recovery-after-5m.json) | 17:10:16 仍有 0.193 req/s 的窗口尾部流量；按 17:11:00 计算，两 Pod 的业务速率均为 0。 |

17:00:27 与 17:03:00 两个观测点的 API 合计速率分别为 1.258 和 3.118 req/s，后者约为前者的 2.48 倍。17:03:00 回看的 5 分钟窗口跨过 17:00:29 的负载切换，包含正常和较高负载的样本。两个观测点均有两个 Pod 的正请求速率，说明 Service 将请求分给了两个副本。HTTP 409 从 0.096 升至 0.246 req/s，业务 `TIME_CONFLICT` 从 0.099 升至 0.246 次/s，与客户端主动触发冲突的变化方向一致。两阶段客户端读取失败均为 0，有业务请求时 5xx 比例为 0%。

相同观测点的 5 分钟平均耗时分别为 18.4 ms、13.8 ms，P95 分别为 69.1 ms、43.6 ms。后一个滑动窗口的耗时估计较低。两个 API Pod 的 CPU 合计约从 0.0505 增至 0.0883 核，内存工作集分别约从 269/263 MiB 增至 275/271 MiB。资源观测限于本次短时、非饱和负载。临时负载客户端在实验后已删除。

### 5.2 实验 B：Kubernetes 工作负载观测

#### 5.2.1 目的、步骤与时间

目的：使用对象状态指标核对 Lab2 已有 Deployment、StatefulSet、Job、CronJob、DaemonSet，并解释 Prometheus 与 kubectl 的时效差异。

实验于北京时间 10:32:01 采集监控基线，10:37:13 左右创建手动报告 Job，10:38:40 开始短周期 CronJob 观测，10:39:26 恢复正式调度。10:39:43 完成最终取证。[最终快照](lab3/evidence/c-team/experiment-b-final.json)

复现时先按监控 README 部署并确认两个 API UP，然后执行：

```sh
evidence_dir=$(mktemp -d "${TMPDIR:-/tmp}/venue-booking-lab3-b.XXXXXX")
python3 scripts/capture-lab3-c.py --label before-experiment --output-dir "$evidence_dir"
python3 scripts/create-report-job.py YYYY-MM-DD YYYY-MM-DD \
  --context kind-venue-lab2 --namespace venue-booking \
  --image venue-booking-api:lab3-c-2707100-20261214
# 使用上一条命令实际返回的 Job ID 进行 wait、logs 和报告 API 核对。
python3 scripts/capture-lab3-c.py --label manual-observation --output-dir "$evidence_dir"
python3 scripts/observe-lab3-cron.py --output-dir "$evidence_dir/cron"
python3 scripts/capture-lab3-c.py --label after-experiment --output-dir "$evidence_dir"
```

手动任务的日期应替换为实际测试日期。CronJob 脚本在本组实验集群中临时将调度改为每分钟一次，通过 CronJob UID 和 ownerReference 识别新自动子 Job，最后恢复原 schedule。脚本要求新的输出目录，复跑证据写入本次临时目录。强制结束进程或断电后应人工核对并恢复 `10 0 * * *`。操作说明见[实验 B 取证](../observability/README.md#实验-b-取证)。

#### 5.2.2 查询与对照结果

图 3 为本次实验的原始全局截图，顶部显示日期、固定范围和 namespace；随后单面板图用于阅读细节。均来自 C 集群；完整来源见 [正式选图索引](lab3/evidence/c-team/report-screenshots.md)。

<figure class="dashboard">
  <img src="lab3/evidence/c-team/dashboard-smoke.png" alt="图 3 实验 B 原始 Dashboard，2026-12-14 10:27:01–10:42:01 +08:00，venue-booking">
  <figcaption>图 3 实验 B 原始 Dashboard，2026-12-14 10:27:01–10:42:01 +08:00，venue-booking。</figcaption>
</figure>

完整图的 HTTP 面板保留纵轴修正前状态，仅用于实验 B 的时间与来源定位，不能作为 A/C 正式图。Job 成功还需核对任务名、ownerReference、日志和业务报告。


以下查询均过滤 `namespace="venue-booking"`，完整可执行表达式及响应保存在最终快照中。

| 对象 | 主要指标 / 含义 | 本次结果与 kubectl 对照 |
| --- | --- | --- |
| API / frontend Deployment | kube_deployment_spec_replicas / kube_deployment_status_replicas_available | API 2/2、frontend 1/1，与 get deploy 一致 |
| database StatefulSet | kube_statefulset_replicas / kube_statefulset_status_replicas_ready | 期望 1、就绪 1，与 get sts 一致；数据库 PVC Bound |
| 手动 Job | kube_job_status_active / succeeded / failed | 10:37:33 捕获 active=1，随后 succeeded=1、failed=0；Job Complete，报告 MANUAL / SUCCEEDED |
| CronJob / 自动 Job | kube_cronjob_status_last_schedule_time、kube_job_owner、Job 状态 | 自动子任务 venue-report-daily-29953599 完成 1/1，报告 SCHEDULED / SUCCEEDED；owner 为原 CronJob |
| node-check DaemonSet | kube_daemonset_status_desired_number_scheduled / number_ready | 期望 2、就绪 2，与 get ds 一致；对应两个可调度 worker，不等于全部三节点 |
| Pod 重启及资源 | kube_pod_container_status_restarts_total、CPU rate、memory working set | 新 API Pod 重启 0；CPU 和内存均有序列；历史 Pod 的重启数不是本轮故障次数 |

<figure>
  <img src="lab3/evidence/c-team/panel-9.png" alt="图 4 Deployment 副本">
  <figcaption>图 4 Deployment 副本。</figcaption>
</figure>

<figure>
  <img src="lab3/evidence/c-team/panel-10.png" alt="图 5 StatefulSet 副本">
  <figcaption>图 5 StatefulSet 副本。</figcaption>
</figure>

<figure>
  <img src="lab3/evidence/c-team/panel-14.png" alt="图 6 DaemonSet 期望与就绪数">
  <figcaption>图 6 DaemonSet 期望与就绪数。</figcaption>
</figure>

控制面节点有 NoSchedule 污点，业务 node-check 没有对应容忍，因此只覆盖两个 worker；node-exporter 有相应容忍并覆盖全部三节点。DaemonSet 的期望值取决于符合调度条件的节点，而不是机械等于集群节点总数。节点污点及两种 DaemonSet 的实际状态见最终快照。

#### 5.2.3 手动 Job 与自动 CronJob 证据

手动任务 `venue-report-manual-lab3-c-20261214` 耗时 24 秒、完成 1/1。10:37:33 的 Prometheus 采样记录 active=1，后续采样 active=0、succeeded=1。Job 日志与 API 均确认业务报告成功。[运行中指标](lab3/evidence/c-team/manual-running.json) · [日志](lab3/evidence/c-team/manual-job.txt) · [报告 API](lab3/evidence/c-team/manual-report.json)

<figure>
  <img src="lab3/evidence/c-team/panel-12.png" alt="图 7 手动和自动任务的成功/失败状态">
  <figcaption>图 7 手动和自动任务的成功/失败状态。</figcaption>
</figure>

CronJob 时间线：

| 北京时间 | 操作或观测 |
| --- | --- |
| 10:38:40.401 | 临时 schedule 改为每分钟一次，保留时区、镜像和 PREVIOUS_DAY 模式 |
| 10:39:00 | 自动调度子 Job venue-report-daily-29953599，非 kubectl create job 手动模拟 |
| 10:39:26.188 | 观察到子 Job 已完成，succeeded=1；实际启动与完成时刻见 Job JSON |
| 10:39:26.410 | 已恢复正式 schedule `10 0 * * *` |

自动报告统计窗口为 2026-12-13，source 为 SCHEDULED、status 为 SUCCEEDED。调度实验验证自动执行链路；此窗口没有新测试预约，不将其零值明细解释成业务负载结果。

[完整采样时间线](lab3/evidence/c-team/cron-timeline.json) · [自动 Job 与 ownerReference](lab3/evidence/c-team/cron-job.json) · [日志](lab3/evidence/c-team/cron-job.txt) · [业务报告](lab3/evidence/c-team/cron-report.json) · [正式配置恢复](lab3/evidence/c-team/cron-restored.json)

<figure>
  <img src="lab3/evidence/c-team/panel-13.png" alt="图 8 最近自动调度距今">
  <figcaption>图 8 最近自动调度距今。</figcaption>
</figure>

#### 5.2.4 结果解释与局限

1. 在稳定状态下，Prometheus 副本值与 kubectl 一致。Prometheus 每 15 秒抓取，而 kubectl 读取当前对象，滚动发布或任务完成边界可能暂时不同；实验中保留了运行中和最终两组快照。
2. `kube_job_status_succeeded` 是 Job 成功 Pod 数，不是累计任务数 Counter；本次值 1 表示完成一个 Pod。Job 清理后相应序列消失，不应简单 rate 此 Gauge 或把历史曲线常驻 1 解释成持续执行。
3. CronJob 最近调度时间只证明发生过调度，需要同时核对 Job owner、成功条件与报告 API。短周期自动调度测试不等价于跨日正式周期实测，正式 schedule 的恢复是另一个独立核对项。
4. 历史 Job 仍可被 kube-state-metrics 展示，新装监控时就会出现其 succeeded=1。通过名称、创建时间与本轮任务 ID 区分旧结果，不能将其全部计为本次新任务。
5. API 在部署过程中旧目标短暂失败；当前两个新目标均正常。Dashboard 的历史时间范围可能仍显示旧目标，不能将图例 Last=0 当成当前 Targets 仍异常。

### 5.3 实验 C：单个 API Pod 删除与恢复

#### 5.3.1 目的与方法

任务书允许从多种故障或变化场景中至少选择一种。本实验在持续读请求期间删除一个 API Pod，观察 Deployment 可用副本、按 Pod 请求速率及抓取状态，再核对自动补齐与服务恢复。故障前 API 为 2/2，两个 Targets 均 UP。只读负载于 17:12:35 开始、17:22:52 结束，仅发送场地与预约列表读请求，避免在 Pod 更替时留下无法确认的写请求；客户端对 HTTP 非 200、连接和解析失败累计 `read_failures`。主要命令为：

```powershell
kubectl --context kind-venue-lab2-a -n venue-booking exec lab3-a-load-client -- python /tmp/load-test.py --base-url http://api:8080 --venue-id 18 --date 2026-12-16 --start 10:00 --end 10:30 --phase fault --duration 600 --interval 0.5
kubectl --context kind-venue-lab2-a -n venue-booking delete pod api-7858676868-cft2r --wait=false
kubectl --context kind-venue-lab2-a -n venue-booking rollout status deployment/api --timeout=180s
```

#### 5.3.2 时间线与观测结果

图 9 固定北京时间 17:12:00–17:18:30，至少同时呈现可用副本、按 Pod 的请求速率和抓取状态三种独立观测；[完整 10 分钟负载图](lab3/evidence/a-local/dashboard-experiment-c-complete.png)延伸至 17:23:00。旧 Pod 的 5 分钟速率在删除后短暂保留，是滑动窗口计算结果，并不表示其仍在处理新请求。

<figure class="dashboard">
  <img src="lab3/附件/图3-单Pod故障与恢复.png" alt="实验 C 单个 API Pod 删除与恢复">
  <figcaption>图 9　API 可用副本短暂从 2 降至 1、替代 Pod 抓取由 0 恢复为 1，存活 Pod 持续处理请求。</figcaption>
</figure>

| 事件 | 北京时间（2026-12-14，+08:00） | 指标与辅助证据 |
| --- | --- | --- |
| 正常基线 | 17:12:55 | [同一时点查询](lab3/evidence/a-local/E-08-a-fault-before.json)：API 2/2，`cft2r` 与 `zhhrv` 两目标均为 `up=1`，两个 Pod 均有请求。 |
| 删除旧 Pod | 17:14:38 | [删除命令与即时状态](lab3/evidence/a-local/E-08-a-fault-events.txt)：删除 `api-7858676868-cft2r`，Deployment 即时为 1/2，替代 Pod `api-7858676868-zrtts` 创建。 |
| 指标异常 | 17:14:45；17:15:00 | [15 秒步长时序](lab3/evidence/a-local/E-08-a-fault-timeline-full.json)：新 Pod 首次抓取 `up=0`；随后 kube-state-metrics 记录 API 可用副本 1/2。 |
| 指标恢复 | 17:16:00；17:16:15；17:16:30 | 新 Pod `up=1`，可用副本回到 2/2，新 Pod 首次出现正的 5 分钟请求速率，均见[同一时序](lab3/evidence/a-local/E-08-a-fault-timeline-full.json)。无需人工扩容。 |
| 负载结束与最终核对 | 17:22:52；17:23 后 | [客户端计数](lab3/evidence/a-local/E-08-a-fault-load.json)：1200 轮、2400 次 HTTP 200，`read_failures=0`；[最终查询](lab3/evidence/a-local/E-08-a-fault-final.json)与[Pod 状态](lab3/evidence/a-local/E-08-a-fault-events.txt)确认 API 2/2、当前两目标 `up=1`。 |

新 Pod 从删除命令到首次被抓取为 UP 约经历 82 秒；其启动探针在此期间出现连接拒绝，随后自行恢复。Prometheus 与 kube-state-metrics 的 15 秒采样使指标时间晚于 kubectl 即时状态。持续读请求未出现客户端失败或 5xx，说明本次单 Pod 删除时 Service 将请求交给存活副本；这个结果不保证其他故障类型或更高负载下也不会中断。旧 Pod 的 `up` 序列消失，新 Pod 先 `up=0` 后 `up=1`，不能把新 Pod 的抓取失败说成旧 Pod 返回了 0。实验后确认 API 2/2、两个当前目标均 UP，监控组件正常。


## 6. 总结与反思

实验 A 观察到请求速率、预期 409 和业务冲突指标随负载上升，两个 API 副本均承担请求；实验 C 观察到单 Pod 删除引起的短暂副本下降、抓取失败及自动恢复。最有用的单个面板是“API 请求速率 · Pod”：它既能验证 Service 分流，也能显示故障后存活副本承接请求、新副本开始处理请求；判断恢复仍需同时查看 Deployment 副本和 `up`。

指标能说明“何时、多少、是否恢复”，却无法独立确定某次 409 的完整业务上下文、某个请求的慢路径或启动探针失败的代码原因。这些问题需要带请求标识的应用日志及调用追踪。5 分钟 `rate` 窗口平滑了短时变化，低流量时 P95 容易受样本不足影响；本次未进行并发容量上限测试。本机复现中的 Maven 下载、Grafana 镜像代理及 Helm 4 升级问题和解决过程见[监控环境说明](../observability/README.md#windows-amd64-本机复现2026-12-14)。本次故障注入仅作用于已用于本组 Lab 2 验收的 `kind-venue-lab2-a / venue-booking`；它符合任务书“不要在非本组实验集群上进行故障实验”的操作边界。实验 A/C 与实验 B 分别在两台本组主机的独立集群执行；报告按 context、镜像、时间范围和证据目录区分实验批次，结果仅在对应环境内解释。

**总结与反思（B）**。最有用的组合是按 Pod 的请求速率与抓取状态。前者帮助判断哪些副本处理了业务流量，后者显示 Prometheus 能否抓取各目标。15 秒采样、5 分钟窗口和单机 kind 环境会影响短时变化的解读。定位某次拒绝应查看 API 错误码和该时间点的日志。定位单次慢请求可结合请求日志或追踪进一步区分应用处理、锁等待与数据库访问。


实验 B 表明对象状态指标可以对应 Deployment、StatefulSet、Job、CronJob 和 DaemonSet 的真实运行状态，但任务成功不能仅凭调度时间或单条曲线判定。新装监控已有历史 Job，必须以任务名、创建时间和 ownerReference 排除旧任务。node-check 的 2/2 来源于两个符合调度条件的 worker；node-exporter 的 3 个节点覆盖是不同调度策略。

当前证据覆盖两台本组主机的独立实验批次，尚未证明同一集群下三组实验的连续结果。采样间隔、窗口平滑、低流量分位值和进程重启均限制结论范围；不能据此推断系统容量上限或所有故障下均无中断。

## 7. 小组分工与问题解决

| 成员 | 负责内容 | 对应提交与记录 |
| --- | --- | --- |
| A 李佳凝 | Dashboard、负载脚本、实验 A/C、截图和恢复时间线 | Dashboard `3217fd4`、负载脚本 `a6700a4`、报告修订 `ce1a2ac`、复核记录 `ac0f043` |
| B 张玳瑗 | API 指标、ServiceMonitor、指标测试、API PromQL 语义核对 | HTTP 指标 `8b0f2d5`、业务计数 `2ca7d6c`、ServiceMonitor `e645c14`、报告修订 `4eb500c`（PR #22） |
| C 吴柯蝶 | 监控环境、架构、实验 B、证据归档、Markdown 报告整合 | 监控部署与实验 B `d1d100b`、总报告整合 `33bf317`（PR #21） |

### 7.1 主要问题与处理

- B 初次注册创建计数时遇到 `_created` 保留后缀，改用 `venue.reservation.creations` 后验证导出名。HTTP 409 累计值与速率的差异通过累计快照、业务计数和客户端输出交叉解释，具体口径见第 3 章。
- A 已校正 Dashboard 纵轴：错误速率从 0 起自适应，软上限为 0.01 req/s；5xx 查询返回 0–1，面板上限为 1，显示 0–100%。Windows 镜像代理、Maven 下载和 Helm 升级处理见 [部署说明](../observability/README.md#windows-amd64-本机复现2026-12-14)。
- C 将 Prometheus namespace selector 修正为标签选择器并应用 Helm revision 2；本机 502 通过绕过 localhost 代理解决。标准 Dockerfile 构建完成，客户端镜像导入的缺失平台提示以实际节点 Ready 和请求验证处理，未宣称所有节点导入成功。
- C 采用真实 headless Chromium 界面取证，原图未重绘。A 与 C 的集群不能凭同名 context 跨机器连接，独立批次分别归档；未进行跨主机连接或统一集群复测。

### 7.2 原始证据入口

- A 的 [实验 A](#51-实验-a正常业务负载)与[实验 C](#53-实验-c单个-api-pod-删除与恢复)、[环境快照](lab3/evidence/a-local/E-02-a-environment.txt)、[故障原始时序](lab3/evidence/a-local/E-08-a-fault-timeline-full.json)。
- B 的 [指标验证](#35-指标正确性验证)、[22 项测试摘要](lab3/evidence/E-03-b-backend-test-summary.txt)、[隔离集群查询](lab3/evidence/E-03-b-prometheus.json)。
- C 的 [实验 B](#52-实验-bkubernetes-工作负载观测)、[最终快照](lab3/evidence/c-team/experiment-b-final.json)、[原始截图索引](lab3/evidence/c-team/screenshots.json)、[正式选图说明](lab3/evidence/c-team/report-screenshots.md)。

## 附录 A. 最终 Dashboard 查询目录

以下从 `observability/dashboards/venue-booking-lab3.json` 原样列出，每个 target 单列；`$namespace` 在正式实验中为 `venue-booking`。指标定义见第 3 章，实验值和解释见第 5 章。各实验的实际查询值与分析见第 5 章，按对应集群和实验批次解释。

### 面板 1 · API 请求速率 · 路由/状态 · 查询 A

```promql
sum by (uri, method, status) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))
```

### 面板 2 · API 请求速率 · Pod · 查询 A

```promql
sum by (pod) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))
```

### 面板 3 · HTTP 409 与 5xx · 查询 A

```promql
sum by (status) (rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*",status=~"409|5.."}[5m]))
```

### 面板 4 · 预约时段冲突 · 查询 A

```promql
sum(rate(venue_reservation_conflicts_total{namespace="$namespace",service="api",reason="time_conflict"}[5m]))
```

### 面板 5 · 5xx 比例 · 查询 A

```promql
(sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*",status=~"5.."}[5m])) or 0 * sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m]))) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) > 0)
```

### 面板 6 · API 响应时间 · 平均/P95 · 查询 A

```promql
sum(rate(http_server_requests_seconds_sum{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])) > 0)
```

### 面板 6 · API 响应时间 · 平均/P95 · 查询 B

```promql
histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{namespace="$namespace",service="api",uri=~"/api/.*"}[5m])))
```

### 面板 7 · Pod CPU 使用 · 查询 A

```promql
sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="$namespace",container!="",container!="POD"}[5m]))
```

### 面板 8 · Pod 内存使用 · 查询 A

```promql
sum by (pod) (container_memory_working_set_bytes{namespace="$namespace",container!="",container!="POD"})
```

### 面板 9 · Deployment 副本 · 查询 A

```promql
kube_deployment_spec_replicas{namespace="$namespace"}
```

### 面板 9 · Deployment 副本 · 查询 B

```promql
kube_deployment_status_replicas_available{namespace="$namespace"}
```

### 面板 10 · StatefulSet 副本 · 查询 A

```promql
kube_statefulset_replicas{namespace="$namespace"}
```

### 面板 10 · StatefulSet 副本 · 查询 B

```promql
kube_statefulset_status_replicas_ready{namespace="$namespace"}
```

### 面板 11 · Pod 容器重启 · 查询 A

```promql
sum by (pod) (kube_pod_container_status_restarts_total{namespace="$namespace"})
```

### 面板 12 · 报告 Job 执行 · 查询 A

```promql
kube_job_status_succeeded{namespace="$namespace",job_name=~"venue-report.*"}
```

### 面板 12 · 报告 Job 执行 · 查询 B

```promql
sum by (job_name) (kube_job_status_failed{namespace="$namespace",job_name=~"venue-report.*"})
```

### 面板 13 · CronJob 最近调度距今 · 查询 A

```promql
time() - kube_cronjob_status_last_schedule_time{namespace="$namespace"}
```

### 面板 14 · DaemonSet 调度/就绪 · 查询 A

```promql
kube_daemonset_status_desired_number_scheduled{namespace="$namespace"}
```

### 面板 14 · DaemonSet 调度/就绪 · 查询 B

```promql
kube_daemonset_status_number_ready{namespace="$namespace"}
```

### 面板 15 · API 抓取状态 · Pod · 查询 A

```promql
up{namespace="$namespace",service="api",endpoint="http"}
```
