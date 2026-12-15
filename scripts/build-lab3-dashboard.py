#!/usr/bin/env python3
"""Build the importable Grafana dashboard from reviewed PromQL expressions."""

import json
from pathlib import Path


N = 'namespace="$namespace"'
API = f'{N},service="api",uri=~"/api/.*"'
SOURCE = {"type": "prometheus", "uid": "${DS_PROMETHEUS}"}
PANELS = []


def panel(title, description, queries, unit="short", minimum=0, kind="timeseries",
          maximum=None, soft_maximum=None):
    number = len(PANELS)
    targets = [{"refId": chr(65 + i), "expr": expression, "legendFormat": legend,
                "range": True, "editorMode": "code"}
               for i, (expression, legend) in enumerate(queries)]
    result = {"id": number + 1, "title": title, "description": description,
              "type": kind, "datasource": SOURCE, "targets": targets,
              "gridPos": {"h": 8, "w": 12, "x": (number % 2) * 12, "y": (number // 2) * 8},
              "fieldConfig": {"defaults": {"unit": unit, "min": minimum}, "overrides": []},
              "options": {"legend": {"displayMode": "table", "placement": "bottom",
                                     "calcs": ["lastNotNull"]},
                          "tooltip": {"mode": "multi", "sort": "desc"}}}
    if maximum is not None:
        result["fieldConfig"]["defaults"]["max"] = maximum
    if soft_maximum is not None:
        result["fieldConfig"]["defaults"]["custom"] = {"axisSoftMax": soft_maximum}
    PANELS.append(result)


panel("API 请求速率 · 路由/状态", "只计入 /api 路由，单位为每秒请求数。",
      [(f'sum by (uri, method, status) (rate(http_server_requests_seconds_count{{{API}}}[5m]))',
        "{{method}} {{uri}} · {{status}}")], "reqps")
panel("API 请求速率 · Pod", "比较两个 API Pod 是否实际接收请求；需从集群内经过 Service 发起请求。",
      [(f'sum by (pod) (rate(http_server_requests_seconds_count{{{API}}}[5m]))', "{{pod}}")], "reqps")
panel("HTTP 409 与 5xx", "409 包含多种业务冲突，不能全部视为预约时段冲突；5xx 才表示服务端错误。",
      [(f'sum by (status) (rate(http_server_requests_seconds_count{{{API},status=~"409|5.."}}[5m]))',
        "HTTP {{status}}")], "reqps", soft_maximum=0.01)
panel("预约时段冲突", "业务 Counter 只记录 TIME_CONFLICT，进程重启后使用 rate 再跨 Pod 聚合。",
      [(f'sum(rate(venue_reservation_conflicts_total{{{N},service="api",reason="time_conflict"}}[5m]))',
        "TIME_CONFLICT")], "ops")
panel("5xx 比例", "只有存在业务请求时才显示比例；没有 5xx 序列时显示 0。",
      [(f'(sum(rate(http_server_requests_seconds_count{{{API},status=~"5.."}}[5m])) '
        f'or 0 * sum(rate(http_server_requests_seconds_count{{{API}}}[5m]))) '
        f'/ (sum(rate(http_server_requests_seconds_count{{{API}}}[5m])) > 0)', "5xx / API")], "percentunit", maximum=1)
panel("API 响应时间 · 平均/P95", "跨 Pod 累计桶求 P95；低流量时结合 QPS 判断估计稳定性。",
      [(f'sum(rate(http_server_requests_seconds_sum{{{API}}}[5m])) '
        f'/ (sum(rate(http_server_requests_seconds_count{{{API}}}[5m])) > 0)', "平均"),
       (f'histogram_quantile(0.95, sum by (le) '
        f'(rate(http_server_requests_seconds_bucket{{{API}}}[5m])))', "P95")], "s")
panel("Pod CPU 使用", "cAdvisor 容器 CPU 使用率，按 Pod 求和；单位核秒/秒。",
      [(f'sum by (pod) (rate(container_cpu_usage_seconds_total{{{N},container!="",container!="POD"}}[5m]))',
        "{{pod}}")], "cores")
panel("Pod 内存使用", "cAdvisor working set，按 Pod 求和。",
      [(f'sum by (pod) (container_memory_working_set_bytes{{{N},container!="",container!="POD"}})',
        "{{pod}}")], "bytes")
panel("Deployment 副本", "期望副本与可用副本，滚动更新期间可能短暂不同。",
      [(f'kube_deployment_spec_replicas{{{N}}}', "{{deployment}} · 期望"),
       (f'kube_deployment_status_replicas_available{{{N}}}', "{{deployment}} · 可用")])
panel("StatefulSet 副本", "期望副本与就绪副本；当前 Lab 2 数据库应为单副本。",
      [(f'kube_statefulset_replicas{{{N}}}', "{{statefulset}} · 期望"),
       (f'kube_statefulset_status_replicas_ready{{{N}}}', "{{statefulset}} · 就绪")])
panel("Pod 容器重启", "Pod 被替换后旧时间序列可能消失；结合副本与目标状态分析。",
      [(f'sum by (pod) (kube_pod_container_status_restarts_total{{{N}}})', "{{pod}}")])
panel("报告 Job 执行", "成功/失败是 Job Pod 计数；Job 被清理后不再显示。",
      [(f'kube_job_status_succeeded{{{N},job_name=~"venue-report.*"}}', "{{job_name}} · 成功"),
       (f'sum by (job_name) (kube_job_status_failed{{{N},job_name=~"venue-report.*"}})',
        "{{job_name}} · 失败")])
panel("CronJob 最近调度距今", "无调度记录时无数据；此面板不表示任务已经成功。",
      [(f'time() - kube_cronjob_status_last_schedule_time{{{N}}}', "{{cronjob}}")], "s")
panel("DaemonSet 调度/就绪", "比较本组 DaemonSet 期望节点数与就绪数。",
      [(f'kube_daemonset_status_desired_number_scheduled{{{N}}}', "{{daemonset}} · 期望"),
       (f'kube_daemonset_status_number_ready{{{N}}}', "{{daemonset}} · 就绪")])
panel("API 抓取状态 · Pod", "每个 API Pod 对应一个目标；1 为 UP，0 为抓取失败，消失的旧 Pod 不再显示。",
      [(f'up{{{N},service="api",endpoint="http"}}', "{{pod}}")])


dashboard = {
    "__inputs": [{"name": "DS_PROMETHEUS", "label": "Prometheus", "type": "datasource",
                  "pluginId": "prometheus", "pluginName": "Prometheus"}],
    "__requires": [{"type": "datasource", "id": "prometheus", "name": "Prometheus", "version": "1.0.0"},
                   {"type": "grafana", "id": "grafana", "name": "Grafana", "version": "10.0.0"}],
    "id": None, "uid": "venue-booking-lab3", "title": "场地预约系统 · Lab 3 可观测性",
    "tags": ["lab3", "venue-booking"], "timezone": "browser", "schemaVersion": 39,
    "version": 1, "refresh": "15s", "time": {"from": "now-1h", "to": "now"},
    "templating": {"list": [{"name": "namespace", "label": "应用命名空间", "type": "textbox",
                             "query": "venue-booking", "current": {"text": "venue-booking", "value": "venue-booking"}}]},
    "panels": PANELS,
}

output = Path(__file__).resolve().parents[1] / "observability/dashboards/venue-booking-lab3.json"
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(dashboard, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(output)
