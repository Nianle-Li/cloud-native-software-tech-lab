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

A 的 [实验 A 执行步骤](report-a.md#5-实验-a团队集群执行步骤待实测)已列出集群内发压、四阶段观察和截图要求。当前团队 context、Grafana 数据源及实验时间尚未登记；执行后在上表补入实际配置、证据链接和北京时间，不以准备步骤代替联调结果。

A 已补充[实验 C 的 API Pod 删除、恢复和时间线方案](report-a.md#6-实验-capi-pod-删除与恢复执行方案待实测)。Dashboard 增加按 Pod 的抓取状态面板，故障阶段负载使用只读请求并记录失败数。故障操作须待团队 Lab3 环境与实验 A 正常负载验证后进行；此处尚无故障实测结果。

2026-12-14 08:33:45 +08:00，A 在本机仅找到 `kind-venue-lab2-a`：三个节点 Ready，API 为旧 Lab2 镜像、2/2 就绪，但没有 `monitoring` namespace。[准备检查记录](evidence/E-01-a-local-readiness.txt)仅证明本机可连接 Lab2 集群；团队 Lab3 环境及 Grafana 联调行仍待 C 提供后核对。
