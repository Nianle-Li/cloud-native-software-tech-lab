# Lab3 角色 C：团队环境、架构与工作负载实验 B

## 1. 环境与部署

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

镜像摘要及构建信息见 [API 镜像](evidence/c-team/api-image.json)，部署版本见 [Helm release](evidence/c-team/helm-releases.json)。组件实际镜像和状态以 [最终运行快照](evidence/c-team/experiment-b-final.json) 为准。

使用 [Helm values](../../observability/values.yaml) 和 [Lab3 镜像 overlay](../../k8s/lab3/kustomization.yaml)，API 与 CronJob 使用同一新镜像。安装、访问及恢复步骤见 [监控 README](../../observability/README.md)。Grafana 密码随机生成，保存在集群 Secret，不进入仓库。Prometheus 与 Grafana 的本机端口分别为 9090 与 3000。

为本地资源适配关闭 Alertmanager，关闭绑定 localhost 的 kind controller-manager、scheduler、etcd、kube-proxy 抓取；保留 API、apiserver、kubelet/cAdvisor、kube-state-metrics、node-exporter。该调整不影响必做业务和工作负载观测。Prometheus/Grafana 使用 PVC，但 kind 节点删除后数据不保证保留，故单独保存实验结果。

## 2. 可观测性架构

![团队可观测性架构](architecture/observability.svg)

[可编辑 Mermaid 架构源](architecture/observability.mmd)

```mermaid
flowchart LR
  U[浏览器与负载客户端] --> S[Frontend / API Service]
  S --> A[API Pods × 2]
  A --> D[PostgreSQL StatefulSet / PVC]
  J[手动 Job / CronJob 子任务] --> D
  M[ServiceMonitor] -.服务发现配置.-> P[Prometheus / PVC]
  P -->|逐 Pod 抓取 /actuator/prometheus| A
  P -->|抓取对象状态| K[kube-state-metrics]
  K -->|读取 Kubernetes API| C[Kubernetes API]
  P -->|抓取容器资源| L[kubelet / cAdvisor]
  P -->|抓取节点资源| N[node-exporter]
  G[Grafana / Dashboard / PVC] -->|PromQL| P
```

ServiceMonitor 不代理指标；Operator 根据其 selector 配置服务发现，Prometheus 实际分别访问 API Pod 端点。kube-state-metrics 反映控制器对象状态，cAdvisor 反映容器资源，node-exporter 反映节点资源。业务 `node-check` DaemonSet 与监控 node-exporter 是不同工作负载，需分别解释其调度数量。

## 3. 团队联调与冒烟验证

- 10:32:01 保存监控基线：工作负载和资源指标已存在，API 尚未接入抓取，`api_up` 为空。[基线](evidence/c-team/monitoring-baseline.json)
- 10:36:10 滚动更新后两个新 API Pod 均 UP；旧 Pod 的 `up=0` 曾短暂留在查询窗口，而 Targets 已只剩新 Pod。这是滚动发布和采样时效的现象，不是实验 C 故障结论。[更新快照](evidence/c-team/api-rollout.json)
- 10:37:12—10:37:13 经集群内 Service 执行单轮冒烟：创建 201、时段冲突 409、取消 200 各一次，读请求成功，失败数 0。[冒烟输出](evidence/c-team/metrics-smoke.json)
- 32 次独立连接的实例请求中，`api-7cc5874757-6bqm4` 响应 20 次，`api-7cc5874757-9r66k` 响应 12 次，证明实际经过 Service 分发；不据此推断长期均衡或吞吐性能。[客户端明细](evidence/c-team/service-distribution.json)
- 10:39:00 两个新 Pod 的即时 `up` 均为 1，Targets 的 lastError 为空，业务 HTTP 指标和耗时桶可查。[团队就绪快照](evidence/c-team/team-ready.json)
- Grafana 数据源健康检查成功，代理查询返回两个 Deployment 的数据帧；A 的 Dashboard 已在团队环境导入，20 条 PromQL 均返回成功且非空。[数据源健康](evidence/c-team/grafana-datasource-health.json) · [Grafana 查询](evidence/c-team/grafana-query.json) · [Dashboard 查询核查](evidence/c-team/dashboard-queries.json)

![Prometheus Targets，含 API 两个独立 UP 目标](evidence/c-team/prometheus-targets.png)

C 的短时冒烟用于验证采集链路，不替代 A 的空闲/正常/较高负载/恢复四阶段实验，也没有执行 A 的故障注入。[Dashboard 冒烟截图](evidence/c-team/dashboard-smoke.png)与工作负载面板截图记录部署后的真实查询；截图的绝对范围与采集时刻见 [截图索引](evidence/c-team/screenshots.json)。

## 4. 实验 B：Kubernetes 工作负载观测

### 4.1 目的、步骤与时间

目的：使用对象状态指标核对 Lab2 已有 Deployment、StatefulSet、Job、CronJob、DaemonSet，并解释 Prometheus 与 kubectl 的时效差异。

实验从 10:32:01 监控基线开始；10:37:13 左右创建手动报告 Job，10:38:40 开始短周期 CronJob 观测，10:39:26 恢复正式调度，最终状态见带实际采集时间的 [最终快照](evidence/c-team/experiment-b-final.json)。全部时间为北京时间 +08:00。

复现时先按监控 README 部署并确认两个 API UP，然后执行：

```sh
python3 scripts/capture-lab3-c.py --label before-experiment
python3 scripts/create-report-job.py YYYY-MM-DD YYYY-MM-DD \
  --context kind-venue-lab2 --namespace venue-booking \
  --image venue-booking-api:lab3-c-2707100-20261214
# 使用上一条命令实际返回的 Job ID 进行 wait、logs 和报告 API 核对。
python3 scripts/capture-lab3-c.py --label manual-observation
python3 scripts/observe-lab3-cron.py
python3 scripts/capture-lab3-c.py --label after-experiment
```

手动脚本会新建业务报告，日期应替换为实际测试日期。CronJob 脚本仅在本团队环境使用：保存原配置，将 schedule 临时改为每分钟一次，按 CronJob UID/ownerReference 区分新自动子 Job，等待成功，在 finally 中恢复原 schedule。正常执行和 Python 异常可恢复；若进程被强制终止或主机断电，需人工核对并恢复 `10 0 * * *`，不能假定 finally 必然执行。其他配置不变，仍用 `PREVIOUS_DAY`。不要并发运行两次该脚本。

### 4.2 查询与对照结果

以下原始完整截图顶部显示 2026-12-14 的绝对时间范围与应用 namespace；单面板图与它配套阅读。图中错误纵轴是修正前历史状态，不用于 A/C 正式实验结论。[正式选图索引](evidence/c-team/report-screenshots.md)记录截图来源与任务核对方式。

![实验 B 完整 Dashboard，2026-12-14 10:27:01–10:42:01 +08:00，venue-booking](evidence/c-team/dashboard-smoke.png)

以下查询均过滤 `namespace="venue-booking"`，完整可执行表达式及响应保存在最终快照中。

| 对象 | 主要指标 / 含义 | 本次结果与 kubectl 对照 |
| --- | --- | --- |
| API / frontend Deployment | kube_deployment_spec_replicas / kube_deployment_status_replicas_available | API 2/2、frontend 1/1，与 get deploy 一致 |
| database StatefulSet | kube_statefulset_replicas / kube_statefulset_status_replicas_ready | 期望 1、就绪 1，与 get sts 一致；数据库 PVC Bound |
| 手动 Job | kube_job_status_active / succeeded / failed | 10:37:33 捕获 active=1，随后 succeeded=1、failed=0；Job Complete，报告 MANUAL / SUCCEEDED |
| CronJob / 自动 Job | kube_cronjob_status_last_schedule_time、kube_job_owner、Job 状态 | 自动子任务 venue-report-daily-29953599 完成 1/1，报告 SCHEDULED / SUCCEEDED；owner 为原 CronJob |
| node-check DaemonSet | kube_daemonset_status_desired_number_scheduled / number_ready | 期望 2、就绪 2，与 get ds 一致；对应两个可调度 worker，不等于全部三节点 |
| Pod 重启及资源 | kube_pod_container_status_restarts_total、CPU rate、memory working set | 新 API Pod 重启 0；CPU 和内存均有序列；历史 Pod 的重启数不是本轮故障次数 |

![Deployment 副本](evidence/c-team/panel-9.png)

![StatefulSet 副本](evidence/c-team/panel-10.png)

![DaemonSet 期望与就绪数](evidence/c-team/panel-14.png)

控制面节点有 NoSchedule 污点，业务 node-check 没有对应容忍，因此只覆盖两个 worker；node-exporter 有相应容忍并覆盖全部三节点。DaemonSet 的期望值取决于符合调度条件的节点，而不是机械等于集群节点总数。节点污点及两种 DaemonSet 的实际状态见最终快照。

### 4.3 手动 Job 与自动 CronJob 证据

手动任务 `venue-report-manual-lab3-c-20261214` 耗时 24 秒、完成 1/1。10:37:33 的 Prometheus 采样记录 active=1，后续采样 active=0、succeeded=1。Job 日志与 API 均确认业务报告成功。[运行中指标](evidence/c-team/manual-running.json) · [日志](evidence/c-team/manual-job.txt) · [报告 API](evidence/c-team/manual-report.json)

![手动和自动任务的成功/失败状态](evidence/c-team/panel-12.png)

CronJob 时间线：

| 北京时间 | 操作或观测 |
| --- | --- |
| 10:38:40.401 | 临时 schedule 改为每分钟一次，保留时区、镜像和 PREVIOUS_DAY 模式 |
| 10:39:00 | 自动调度子 Job venue-report-daily-29953599，非 kubectl create job 手动模拟 |
| 10:39:26.188 | 观察到子 Job 已完成，succeeded=1；实际启动与完成时刻见 Job JSON |
| 10:39:26.410 | 已恢复正式 schedule `10 0 * * *` |

自动报告统计窗口为 2026-12-13，source 为 SCHEDULED、status 为 SUCCEEDED。调度实验验证自动执行链路；此窗口没有新测试预约，不将其零值明细解释成业务负载结果。

[完整采样时间线](evidence/c-team/cron-timeline.json) · [自动 Job 与 ownerReference](evidence/c-team/cron-job.json) · [日志](evidence/c-team/cron-job.txt) · [业务报告](evidence/c-team/cron-report.json) · [正式配置恢复](evidence/c-team/cron-restored.json)

![最近自动调度距今](evidence/c-team/panel-13.png)

### 4.4 结果解释与局限

1. 在稳定状态下，Prometheus 副本值与 kubectl 一致。Prometheus 每 15 秒抓取，而 kubectl 读取当前对象，滚动发布或任务完成边界可能暂时不同；实验中保留了运行中和最终两组快照。
2. `kube_job_status_succeeded` 是 Job 成功 Pod 数，不是累计任务数 Counter；本次值 1 表示完成一个 Pod。Job 清理后相应序列消失，不应简单 rate 此 Gauge 或把历史曲线常驻 1 解释成持续执行。
3. CronJob 最近调度时间只证明发生过调度，需要同时核对 Job owner、成功条件与报告 API。短周期自动调度测试不等价于跨日正式周期实测，正式 schedule 的恢复是另一个独立核对项。
4. 历史 Job 仍可被 kube-state-metrics 展示，新装监控时就会出现其 succeeded=1。通过名称、创建时间与本轮任务 ID 区分旧结果，不能将其全部计为本次新任务。
5. API 在部署过程中旧目标短暂失败；当前两个新目标均正常。Dashboard 的历史时间范围可能仍显示旧目标，不能将图例 Last=0 当成当前 Targets 仍异常。

## 5. 问题解决与交接边界

- 首次 Helm values 将 Prometheus 的 namespace selector 写为 matchNames，服务端提示未知字段；修正为 namespace 标签选择器 `matchLabels: kubernetes.io/metadata.name=monitoring`，Helm revision 2 已应用，并重新核对 API 目标。
- 宿主机 HTTP 代理让 localhost 请求返回 502；取证脚本明确绕过代理访问本机端口。
- 通用浏览器控制工具超时，改用本地已安装 headless Chromium 获取真实界面截图；未把重绘图表当作截图。
- API 的 Maven 首次依赖下载较慢，仍完成标准 Dockerfile 构建；Python 客户端镜像索引导入有缺失平台摘要提示，客户端实际调度节点已有可运行镜像并通过 Ready/请求验证，不把失败输出说成全节点导入成功。
- A/B 的历史隔离集群不是 C 的团队集群。已交接的环境位于 C 主机，A 的本地 context 不能直接连接；A 已在本机本组集群完成实验 A/C；其证据须独立标注，不能当作 C 主机的复测。本次未验证跨机器访问或执行统一集群复测，证据按主机分别解释。

## 6. 报告整合与交付状态

A 的正式实验 A/C、完整 Dashboard 截图、阶段分析与恢复时间线已合入 develop；B 的团队指标复核和第 6、7 章供稿已随 PR #20 合入。整合报告见 [Lab 3 总报告](../lab3-report.md)。A 已登记本人范围复核，B 已核准 PR #21 的 B 范围，修订 PR #22 已合入 develop；C 的文档收尾与资源舍入核查见 [联调记录](integration.md)。Markdown 报告已完成整合与归档复核，收尾修改尚待合入，尚未建立 `lab3` 标签或提交 elearning。

实验 A/C 来自 A 的 `kind-venue-lab2-a`，实验 B 来自 C 的 `kind-venue-lab2`，报告分别标注镜像和时间范围。两个集群均属于本组 Lab 2 环境；任务书未明确要求全部实验使用同一集群。统一集群复测属于补充验证，不作为本次交付的前置条件，现有证据按各自批次解释。

Dashboard 的错误速率纵轴与 5xx 百分比上限已由 A 修正，正式 A/C 证据使用修正后的界面。C 原始截图保留历史效果，不用于评价修正后的错误面板。实验 B 选用原始完整 [Dashboard 总览](evidence/c-team/dashboard-smoke.png) 配合工作负载单面板图；总览可直接读出日期、绝对时间范围和 namespace，详见 [正式选图索引](evidence/c-team/report-screenshots.md)。
