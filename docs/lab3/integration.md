# Lab 3 联调与交付

A、B、C 在这里登记成果链接和联调结果，每项信息记录一次。代码、Dashboard、报告章节和截图保存在各自的仓库路径，由交付人随对应 PR 更新链接。需要讨论具体改动时，在对应 PR 留言，带上查询、时间范围和现象。

## 交付入口

| 成员 | 负责内容 | 仓库入口与当前状态 |
| --- | --- | --- |
| A | Grafana Dashboard、负载脚本、实验 A/C | [Dashboard JSON](../../observability/dashboards/venue-booking-lab3.json) · [负载脚本](../../scripts/load-test.py) · [设计、PromQL 与验证记录](report-a.md)。团队 Grafana 导入及实验 A/C 集群结果待后续登记。 |
| B | API 指标、抓取清单、指标验证与报告第 3 章 | [报告与 PromQL](report-b.md) · [ServiceMonitor](../../k8s/monitoring/api-servicemonitor.yaml) · [隔离集群验证记录](evidence/E-03-b-prometheus.json) |
| C | 团队监控环境、实验 B、报告整合 | 部署后填写下表，并在此链接 Helm 配置和实验 B 的结果。总报告引用各成员的实测证据。 |

## 团队环境与联调记录

每条联调记录填写交付时间、发起人和回答人。发起人是提出该项联调的人，回答人是实际提供答复或证据的人。交付时间记录答复或证据提交的北京时间，使用 `YYYY-MM-DD HH:mm:ss +08:00` 格式。新增联调事项时另起一行。

| 核对项 | 交付时间 | 发起人 | 回答人 | 实际配置或证据 |
| --- | --- | --- | --- | --- |
| Kubernetes context、应用 namespace、监控 namespace | — | — | — | 待 C 登记 |
| Helm release、Chart 版本、Prometheus/Grafana 访问命令 | — | — | — | 待 C 登记 |
| API 实际镜像、就绪副本、Prometheus API Targets | — | — | — | 待 C 记录实测时间、UP 目标数和截图或查询输出 |
| Dashboard 数据源、API 查询和实验时间范围 | — | — | — | 待 A 链接 Dashboard 和实测记录 |

B 已在隔离 kind 集群验证两个 API Pod 分别为 UP。团队环境的结果填在上表。C 部署时可按 [报告第 3.4 节](report-b.md#34-servicemonitor-和部署) 的说明核对 namespace 和 release。A 可先用已验证的 PromQL 做面板，团队环境就绪后在同一 context 下采集实验数据。出现指标名称、标签或计算口径问题时，B 在对应 PR 协助核对。
