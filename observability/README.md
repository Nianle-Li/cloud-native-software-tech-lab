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

应有两个不同 Pod 的 `up=1`，并与 API 两个就绪副本对应。产生业务请求并等待多次抓取后再核对请求和耗时指标；稳定速率面板需等待至少 5 分钟。实验 B 的查询、证据和结果见 `docs/lab3/report-c.md`；A 的负载与故障步骤见 `docs/lab3/report-a.md`。

A 在另一台电脑上的 `kind-venue-lab2-a` 与此集群不同。默认在 C 主机运行已合并的实验脚本并共享证据、核对结果；本地 context 名称及 localhost 转发不能提供跨机器访问。远程访问需另行明确并实测，本配置不向公网开放监控或 Kubernetes API。

## 实验 B 取证

`python3 scripts/capture-lab3-c.py --label <唯一标签>` 保存同一时间点的 PromQL、原始响应和 kubectl 对象（不读取 Secret）。输出目录为 `docs/lab3/evidence/c-team/`；标签重复会覆盖对应文件，正式实验应使用新标签。

`python3 scripts/observe-lab3-cron.py` 会临时改为每分钟调度并等待一个新自动子 Job 成功，最后恢复原 schedule；它保留时区、PREVIOUS_DAY 模式和镜像，输出 cron-before / cron-job / cron-restored / cron-timeline 证据。该脚本只适用于本文的团队 context 和 namespace，不要并发运行，也不要在纯展示时运行。进程异常可走 finally 恢复；强制杀进程或断电后应人工恢复并确认：

```sh
kubectl --context kind-venue-lab2 -n venue-booking patch cronjob venue-report-daily --type=merge -p '{"spec":{"schedule":"10 0 * * *"}}'
kubectl --context kind-venue-lab2 -n venue-booking get cronjob venue-report-daily -o yaml
```

确认 `schedule=10 0 * * *`、`timeZone=Asia/Shanghai`、`concurrencyPolicy=Forbid`、`REPORT_WINDOW_MODE=PREVIOUS_DAY` 及新 API 镜像。最终实验结论及截图索引见 C 报告；完整实验 A/C 由 A 补充，不能将短周期调度测试描述成正式跨日实测。
