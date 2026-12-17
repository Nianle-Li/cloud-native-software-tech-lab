# Lab 3 图表与实验依据

[实验报告](../lab3-report.md)是结果、解释与截图的正式入口；本目录保存报告引用的架构图和原始依据。不同主机上的 kind 集群互不共享本地端口、镜像和实验时间线，引用证据时应同时核对 context、namespace 与时间范围。

| 目录或文件 | 内容与用途 |
| --- | --- |
| [`architecture/observability.svg`](architecture/observability.svg) | 报告使用的矢量架构图；[生成源](architecture/render-observability.py)和[Mermaid 逻辑源](architecture/observability.mmd)同目录保存。 |
| [`附件/`](附件/) | 报告中实验 A/C 的三张正式选图：API Targets、正常负载与恢复、单 Pod 故障与恢复。 |
| [`evidence/a-local/`](evidence/a-local/) | A 主机 `kind-venue-lab2-a` 的环境、Prometheus/Grafana 原始响应、负载与故障时间线，以及界面截图。 |
| [`evidence/c-team/`](evidence/c-team/) | C 主机 `kind-venue-lab2` 的部署、实验 B、面板与任务状态记录；[证据说明](evidence/c-team/README.md)和[正式选图索引](evidence/c-team/report-screenshots.md)解释截图来源。 |
| [`evidence/E-02-b-api-targets.png`](evidence/E-02-b-api-targets.png)、[`evidence/E-03-b-prometheus.json`](evidence/E-03-b-prometheus.json) | B 的 API 指标抓取与查询复核；同级还保留测试摘要和 HTTP 指标截图。 |

任务书要求的可复现配置位于仓库根目录的 [`k8s/`](../../k8s/)、[`observability/`](../../observability/) 和 [`scripts/load-test.py`](../../scripts/load-test.py)。本目录中的实验截图均为实测界面；架构图是说明采集关系的示意图，不作为运行状态证据。
