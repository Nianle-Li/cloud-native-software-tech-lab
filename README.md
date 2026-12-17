# 场地预约系统｜云原生软件技术 Lab 3

本阶段在 Lab 2 的 Kubernetes 场地预约系统上接入 Prometheus 指标，部署 Grafana Dashboard，并完成业务负载、Kubernetes 工作负载和单 Pod 故障观测。最终提交使用 Git 标签 `lab3` 标识对应的仓库版本。

**交付入口：**[实验报告](docs/lab3-report.md) · [报告 PDF](docs/lab3-report.pdf) · [监控安装与实验复现说明](observability/README.md) · [Dashboard JSON](observability/dashboards/venue-booking-lab3.json) · [负载脚本](scripts/load-test.py)。报告中的截图、时间线和原始查询按[证据目录说明](docs/lab3/README.md)归档；源码及部署清单在本仓库。PDF 由 Markdown 报告导出，提交前应使二者内容一致。

## Lab 3：环境与仓库结构

实验使用本组 Lab 2 的本地 kind 集群，无需云资源。应用位于 `venue-booking`，监控组件位于独立的 `monitoring` 命名空间。C 主机的 context 为 `kind-venue-lab2`（ARM64），用于监控部署和实验 B；A 主机的 context 为 `kind-venue-lab2-a`（AMD64），用于实验 A/C。B 另在隔离集群 `kind-venue-lab3-b` 核对指标。三处 `localhost`、镜像标签和实验截图分别属于各自主机，结果按[报告中的实验批次](docs/lab3-report.md)解读。

| 任务书交付项 | 本仓库位置 |
| --- | --- |
| Lab 2 源码及本次 API 指标修改 | [`api/`](api/)、[`frontend/`](frontend/) |
| Kubernetes 部署与 API 抓取清单 | [`k8s/base/`](k8s/base/)、[`k8s/lab3/`](k8s/lab3/)、[`k8s/monitoring/api-servicemonitor.yaml`](k8s/monitoring/api-servicemonitor.yaml) |
| Helm values 与监控安装说明 | [`observability/values.yaml`](observability/values.yaml)、[`observability/README.md`](observability/README.md) |
| 可重新导入的 Dashboard | [`observability/dashboards/venue-booking-lab3.json`](observability/dashboards/venue-booking-lab3.json) |
| 实验 A 负载脚本 | [`scripts/load-test.py`](scripts/load-test.py) |
| 实验报告、架构图及证据 | [`docs/lab3-report.md`](docs/lab3-report.md)、[`docs/lab3-report.pdf`](docs/lab3-report.pdf)、[证据目录说明](docs/lab3/README.md) |

任务书示例中的 `deploy/k8s/` 对应本仓库的 `k8s/`。告警规则属于选做项，本次没有单独的 `observability/rules/`。报告第 3–5 章列出指标名称、PromQL、六类 Dashboard 面板、实验步骤、时间范围及分析。

## 安装、访问与验证

准备 Docker Engine、kind、kubectl、Helm 和 Python 3；先确认 Lab 2 的场地查询、预约创建、冲突拒绝及取消功能正常，并核对集群节点、数据库 PVC 和 API 副本。已实测的团队环境使用 Kubernetes v1.34.11、Helm 3.20.0、kube-prometheus-stack 96.2.1；本机 AMD64 环境的 Helm 为 v4.3.3。具体镜像架构、StorageClass、构建及本地适配见[监控安装说明](observability/README.md)。

在 C 主机的仓库根目录执行监控安装；首次安装前按说明创建 Grafana 管理员 Secret：

```sh
kubectl --context kind-venue-lab2 get nodes
kubectl --context kind-venue-lab2 -n venue-booking get deploy,sts,ds,cronjob,pvc,pods
kubectl --context kind-venue-lab2 create namespace monitoring --dry-run=client -o yaml | kubectl --context kind-venue-lab2 apply -f -
python3 observability/create-grafana-secret.py
helm upgrade --install kps oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack --version 96.2.1 --kube-context kind-venue-lab2 --namespace monitoring -f observability/values.yaml --wait --timeout 10m
kubectl --context kind-venue-lab2 -n monitoring get pods,svc
```

按[监控安装说明](observability/README.md)构建与装载对应节点架构的 API 镜像，应用 `k8s/lab3/` overlay，再应用 [`ServiceMonitor`](k8s/monitoring/api-servicemonitor.yaml)。它使用 `release=kps`，经 API Service 的命名端口抓取各 API Pod 的 `/actuator/prometheus`；指标端点只需在集群内可达。Prometheus 和 Grafana 可分别通过以下端口转发访问：

```sh
kubectl --context kind-venue-lab2 -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090:9090
kubectl --context kind-venue-lab2 -n monitoring port-forward svc/kps-grafana 3000:80
```

分别打开 `http://127.0.0.1:9090` 和 `http://127.0.0.1:3000`。Grafana 用户名为 `admin`，密码从本机 `monitoring/lab3-grafana-admin` Secret 读取，**不写入仓库、报告或截图**。在 Grafana 导入上述 Dashboard JSON，为 `DS_PROMETHEUS` 选择 UID 为 `prometheus` 的数据源，并将 namespace 变量设为 `venue-booking`。

验证时检查监控 Pod 正常、Grafana 数据源可查询，Prometheus Targets 中两个不同 API Pod 均为 UP，且请求计数、耗时、Pod CPU/内存与 kube-state-metrics 工作负载指标有数据。可先查询：

```promql
up{namespace="venue-booking",service="api",endpoint="http"}
http_server_requests_seconds_count{namespace="venue-booking",service="api",uri=~"/api/.*"}
kube_deployment_status_replicas_available{namespace="venue-booking"}
container_memory_working_set_bytes{namespace="venue-booking",container!="",container!="POD"}
```

业务请求需先实际发出；`rate(...[5m])` 需要窗口内多个抓取样本。Dashboard 的具体查询、单位和本组结果见[报告第 4 章](docs/lab3-report.md)。

## 三组实验复现

- **实验 A：业务负载。**在 A 主机按[Windows AMD64 环境和实验 A/C 复现步骤](observability/README.md)部署监控与 API，从集群内临时客户端访问 `http://api:8080`。依次观察空闲、正常负载、较高负载及停止后的恢复阶段；负载脚本包括读取场地/预约、创建预约、必然冲突的 409 请求和取消预约。通过两个 API Pod 的请求速率确认 Service 分流，并对照错误、平均/P95 耗时、CPU 和内存。不要用普通 `kubectl port-forward svc/...` 的连接分配代替多副本分流证据。
- **实验 B：工作负载。**在 C 主机观察 Deployment、StatefulSet、Job、CronJob、DaemonSet 及 Pod 重启。按[实验 B 取证说明](observability/README.md)手动创建报告 Job，等待并核对一次 CronJob 自动子任务；实验中的短周期调度结束后恢复正式 `10 0 * * *`。将 Prometheus 指标与 `kubectl get`、Job owner、日志及报告 API 对照。
- **实验 C：故障与恢复。**仅在本组已用于 Lab 2 的 A 实验集群中，持续只读负载期间删除一个 API Pod；记录删除、可用副本下降、抓取状态、替代 Pod 接流和最终恢复时间。完成后核对 API 2/2、两个当前抓取目标 UP 及客户端失败数。**不要在非本组实验集群上进行故障实验。**

实测参数、完整命令、截图和结果解释见[实验报告第 5 章](docs/lab3-report.md)。复现时应选择实际开放且空闲的测试场地与未来预约日期；不同主机需分别使用其已验证的 context、镜像架构和端口。

## 提交核对

任务书允许提交 Git 仓库地址或压缩包；压缩包名称为 `venue-booking-lab3-group-<组号>.zip`。提交前从最新 Markdown 重新导出 PDF，检查架构图和截图均完整显示；确认 `lab3` 标签指向包含最终报告、Dashboard JSON、部署配置和负载脚本的同一提交，并于 **2026 年 12 月 20 日**前提交至 elearning。

## Lab 2：归档

Lab 2 的场地预约、报告 Job/CronJob、数据库 StatefulSet、API Deployment 和节点检查 DaemonSet 构成 Lab 3 的观测对象。[Lab 2 报告](docs/lab2-report.md)、[验收记录](docs/lab2/acceptance.md)及[部署说明](k8s/final/README.md)保留原有设计与证据。C 主机的固定展示环境使用 `venue-booking-final`，Lab 3 实验使用 `venue-booking`；两者的数据库、PVC、Job ID 和截图分别核对。Lab 2 完成版标签为 `lab2`。

## Lab 1：归档

Docker Compose 版本及其复现方式见[Lab 1 报告](docs/lab1-report.md)；完成版标签为 `lab1`。本阶段提交请使用 `lab3` 标签对应的仓库版本及 `docs/lab3-report.pdf`。
