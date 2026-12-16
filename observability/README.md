# Lab3 团队监控环境

团队环境位于 C 的主机：context `kind-venue-lab2`，应用 namespace `venue-booking`，监控 namespace `monitoring`，Helm release `kps`。`venue-booking-final` 继续保留 Lab2 展示环境，Lab3 不修改其业务部署或 PVC。

使用 Helm 3.20.0、kube-prometheus-stack 96.2.1。首次安装前核查 Docker 资源、节点、StorageClass `standard` 和业务状态。Helm 可从 https://get.helm.sh 下载对应架构发行包并校验同版本 SHA256。本次 CLI 放在 `/tmp/lab3-tools/darwin-arm64/helm`，重启清理临时目录后须重新准备 CLI；下面用 `helm` 表示可执行文件。

```sh
kubectl --context kind-venue-lab2 get nodes
kubectl --context kind-venue-lab2 -n venue-booking get deploy,sts,ds,pvc
kubectl --context kind-venue-lab2 create namespace monitoring --dry-run=client -o yaml | kubectl --context kind-venue-lab2 apply -f -
python3 observability/create-grafana-secret.py
helm upgrade --install kps oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack \
  --version 96.2.1 --kube-context kind-venue-lab2 --namespace monitoring \
  -f observability/values.yaml --wait --timeout 10m
```

`create-grafana-secret.py` 只在不存在时生成随机凭据并直接写入集群，不打印密码；不会重置已存在的密码。`values.yaml` 将 Prometheus 与 Grafana 数据分别保存在 5Gi/1Gi PVC，Prometheus 保留 7 天。kind 节点本地 PVC 不保证删除集群后的数据恢复，重要证据需另存仓库。

本地资源适配：关闭未用于必做实验的 Alertmanager；关闭绑定 localhost、无法从常规 Pod 抓取的 kind controller-manager、scheduler、etcd 和 kube-proxy 抓取。保留 API、kubelet/cAdvisor、kube-state-metrics、node-exporter 和 apiserver。资源请求与上限见 values，不关闭必做的容器和工作负载指标。

## 部署 B 的指标版本

仓库继续使用 `k8s/` 存放任务书示例 `deploy/k8s/` 的资源。Lab3 通过独立 Kustomize overlay 复用 Lab2 的应用资源，只更新 API/CronJob 镜像，不搬动基础清单。

```sh
docker build --platform linux/arm64 --provenance=false --load -t venue-booking-api:lab3-c-2707100-20261214 api
kind load docker-image venue-booking-api:lab3-c-2707100-20261214 --name venue-lab2
kubectl kustomize --load-restrictor LoadRestrictionsNone k8s/lab3 > /tmp/venue-lab3-app.yaml
# 仅在渲染成功后继续
kubectl --context kind-venue-lab2 apply --dry-run=server -f /tmp/venue-lab3-app.yaml
kubectl --context kind-venue-lab2 apply -f /tmp/venue-lab3-app.yaml
kubectl --context kind-venue-lab2 -n venue-booking rollout status deployment/api --timeout=300s
kubectl --context kind-venue-lab2 apply -f k8s/monitoring/api-servicemonitor.yaml
```

如果使用其他架构/源码版本，必须更换唯一镜像标签并同步 overlay、手动报告 Job 命令。操作前确认 `venue-booking` 已有数据库 Secret 与 PVC，不能重新初始化旧数据。

## 访问和联调

分别在两个终端运行，只绑定本机地址：

```sh
kubectl --context kind-venue-lab2 -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090:9090
kubectl --context kind-venue-lab2 -n monitoring port-forward svc/kps-grafana 3000:80
```

浏览器打开 http://127.0.0.1:9090 和 http://127.0.0.1:3000 。Grafana 用户名 `admin`；在本机终端读取密码，勿提交或截图：

```sh
kubectl --context kind-venue-lab2 -n monitoring get secret lab3-grafana-admin -o jsonpath='{.data.admin-password}' | base64 --decode
```

Prometheus 数据源 UID `prometheus`，内部 URL `http://kps-kube-prometheus-stack-prometheus.monitoring:9090/`。在 Grafana 导入 `observability/dashboards/venue-booking-lab3.json`，输入 `DS_PROMETHEUS` 选择该数据源，namespace 选 `venue-booking`。Dashboard 属于 A 的交付；C 的导入冒烟核查不替代 A 的实验 A/C。

交接前检查：

```promql
up{namespace="venue-booking",service="api",endpoint="http"}
http_server_requests_seconds_count{namespace="venue-booking",service="api",uri=~"/api/.*"}
kube_deployment_status_replicas_available{namespace="venue-booking"}
container_memory_working_set_bytes{namespace="venue-booking",container!="",container!="POD"}
```

应有两个不同 Pod 的 `up=1`，并与 API 两个就绪副本对应。产生业务请求并等待多次抓取后再核对请求和耗时指标；稳定速率面板需等待至少 5 分钟。总报告保留[实验 B 的查询和原始证据](../docs/lab3-report.md#52-实验-bkubernetes-工作负载观测)。本页的[实验 A/C 复现步骤](#复现实验-ac)包含负载客户端准备和运行命令。

A 在另一台电脑上的 `kind-venue-lab2-a` 与此集群不同；A 已按下文步骤在本机独立复现，并完成实验 A/C。本地 context 名称及 localhost 转发不能提供跨机器访问，两个集群的时间线和截图不能混用。本配置不向公网开放监控或 Kubernetes API。

## 实验 B 取证

`python3 scripts/capture-lab3-c.py --label <阶段名> --output-dir <本次取证目录>` 保存同一时点的 PromQL、原始响应和 kubectl 对象。每次复现使用新目录。脚本会拒绝覆盖同名文件。

`python3 scripts/observe-lab3-cron.py --output-dir <尚不存在的子目录>` 会临时改为每分钟调度并等待一个新自动子 Job 成功，最后恢复原 schedule。脚本保留时区、`PREVIOUS_DAY` 模式和镜像，把 `cron-before`、`cron-job`、`cron-restored`、`cron-timeline` 写入新目录。先启动 Prometheus 端口转发，再在本文的团队 context 和 namespace 串行运行。强制结束进程或断电后，按下列命令恢复并核对正式调度。

```sh
kubectl --context kind-venue-lab2 -n venue-booking patch cronjob venue-report-daily --type=merge -p '{"spec":{"schedule":"10 0 * * *"}}'
kubectl --context kind-venue-lab2 -n venue-booking get cronjob venue-report-daily -o yaml
```

确认 `schedule=10 0 * * *`、`timeZone=Asia/Shanghai`、`concurrencyPolicy=Forbid`、`REPORT_WINDOW_MODE=PREVIOUS_DAY` 及新 API 镜像。总报告记录了短周期自动调度的结果和截图。正式调度已在实验后恢复。

## Windows amd64 本机复现（2026-12-14）

另一台本机 kind 集群使用 context `kind-venue-lab2-a`、集群名 `venue-lab2-a`、应用命名空间 `venue-booking`、监控命名空间 `monitoring`、`standard` StorageClass 和 `linux/amd64` 镜像。与上文 C 主机的 context、架构、镜像标签及本地端口不同。先确认三个节点 Ready、原有数据库 Secret/PVC 正常，再执行以下命令；不要删除或重建原有数据库。

```powershell
$ctx = 'kind-venue-lab2-a'
kubectl --context $ctx get nodes
kubectl --context $ctx get storageclass
$env:LAB3_KUBE_CONTEXT = $ctx
kubectl --context $ctx create namespace monitoring --dry-run=client -o yaml | kubectl --context $ctx apply -f -
python observability/create-grafana-secret.py
helm upgrade --install kps oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack --version 96.2.1 --kube-context $ctx --namespace monitoring -f observability/values.yaml -f observability/values-a-local.yaml --wait --timeout 10m
```

本机使用 Helm 4.3.3。若通过 `winget install Helm.Helm` 安装后当前 PowerShell 仍找不到 `helm`，新开终端并运行 `helm version`，或使用 winget 安装目录中的 `helm.exe` 全路径。Docker Hub 配置的首选镜像代理曾无法提供 Grafana 镜像，因此 [本机 values 覆盖](values-a-local.yaml)将 Grafana 13.4.0-distroless 的仓库指向 `mirror.gcr.io`；其他组件继续使用团队共享 [values](values.yaml)。首次安装已创建 CRD 和 webhook 后，遇到 webhook Job 镜像拉取失败或 Helm 4 字段冲突时，曾通过 `helm upgrade ... --no-hooks --force-conflicts --wait` 完成**已存在 release** 的升级；此恢复命令不用于全新安装。最终 release `kps` revision 7 为 deployed，Prometheus 5Gi 与 Grafana 1Gi PVC 均 Bound。

本机原始 `api/Dockerfile` 在 `dependency:go-offline` 阶段受 Maven 网络影响。可用本机 Maven 缓存先生成同一 API JAR，再用 [预构建镜像 Dockerfile](../api/Dockerfile.prebuilt)封装非 root Java 17 运行时；2026-12-14 的实测镜像标签为 `venue-booking-api:lab3-a-c9c329f-20261214-amd64`。`target/` 下的 JAR 是构建产物，不提交仓库。

```powershell
$repo = (Get-Location).Path
docker run --rm -v "${repo}\api:/workspace" -v "$env:USERPROFILE\.m2:/root/.m2" -w /workspace maven:3.9.9-eclipse-temurin-17 mvn -B '-DskipTests' package
docker build --platform linux/amd64 -f api/Dockerfile.prebuilt -t venue-booking-api:lab3-a-c9c329f-20261214-amd64 api
kind load docker-image venue-booking-api:lab3-a-c9c329f-20261214-amd64 --name venue-lab2-a
kubectl kustomize --load-restrictor LoadRestrictionsNone k8s/lab3-local-a > $env:TEMP\lab3-a-app.yaml
kubectl --context $ctx apply --dry-run=server -f $env:TEMP\lab3-a-app.yaml
kubectl --context $ctx apply -f $env:TEMP\lab3-a-app.yaml
kubectl --context $ctx -n venue-booking rollout status deployment/api --timeout=300s
kubectl --context $ctx apply -f k8s/monitoring/api-servicemonitor.yaml
```

在两个终端分别转发 `19090:9090`（Prometheus）和 `13000:80`（Grafana），避免与其他本地端口冲突。Grafana 数据源 UID 为 `prometheus`；导入 [Dashboard](dashboards/venue-booking-lab3.json)时选择该数据源，命名空间变量取 `venue-booking`。本机导入后 20 条 PromQL 在负载阶段均有序列，两个 API Targets 均 UP；[实验 A/C 结果与截图](../docs/lab3-report.md#5-实验步骤结果与分析)和[联调记录](../docs/lab3/integration.md)使用这一集群。登录密码只从本机 `monitoring/lab3-grafana-admin` Secret 读取，不写入文档。

### 复现实验 A/C

在仓库根目录运行。将 `$venueId` 设为当前集群中的开放测试场地，并选择该场地开放时段内可独占的空闲区间。脚本使用北京时间明天作为预约日期，按需改为更晚的日期。

```powershell
$lab3Args = @('--context', 'kind-venue-lab2-a', '-n', 'venue-booking')
$client = 'lab3-a-load-client'
$venueId = 18
$bookingDate = [DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(8)).AddDays(1).ToString('yyyy-MM-dd')
kubectl @lab3Args run $client --image=python:3.12-slim --restart=Never --command -- python -c 'import time; time.sleep(3600)'
kubectl @lab3Args wait --for=condition=Ready "pod/$client" --timeout=180s
kubectl @lab3Args cp scripts/load-test.py "${client}:/tmp/load-test.py"

$loadArgs = @('--base-url', 'http://api:8080', '--venue-id', $venueId,
              '--date', $bookingDate, '--start', '10:00', '--end', '10:30')
kubectl @lab3Args exec $client -- python /tmp/load-test.py @loadArgs --phase normal --duration 300 --interval 2 --write-every 5
kubectl @lab3Args exec $client -- python /tmp/load-test.py @loadArgs --phase high --duration 300 --interval 0.5 --write-every 5
```

实验 A 发压结束后继续观察至少 5 分钟。实验 C 沿用同样的客户端准备，在一个终端运行只读负载，在另一个终端核对当前 API Pod 名后按[实验 C](../docs/lab3-report.md#53-实验-c单个-api-pod-删除与恢复)步骤操作。若新开 PowerShell，先在该终端重新设置 `$lab3Args`。

```powershell
kubectl @lab3Args exec $client -- python /tmp/load-test.py @loadArgs --phase fault --duration 600 --interval 0.5
```

负载和恢复确认结束后，执行 `kubectl @lab3Args delete pod $client` 清理临时客户端。

若需重新采集同一绝对时间范围的 Prometheus 查询或 Grafana 截图，可使用 `python scripts/capture-lab3-a.py --at <含时区的 ISO 时间> --output <新文件>`、`python scripts/capture-lab3-range.py --start <时间> --end <时间> --output <新文件>` 和 `node scripts/capture-lab3-dashboard.cjs --from <时间> --to <时间> --output <新 PNG>`。截图脚本使用 `frontend/node_modules/playwright` 和本机 Secret，首次运行前须在 `frontend` 目录安装项目 npm 依赖；输出文件名必须未使用。所有截图与查询均应注明实际查询时间，历史查询的 `captured_at` 与 `evaluated_at` 分别表示采集和指标计算时间。
