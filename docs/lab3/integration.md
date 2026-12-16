# Lab 3 联调与交付

A、B、C 在这里登记成果链接和联调结果，每项信息记录一次。代码、Dashboard、报告章节和截图保存在各自的仓库路径，由交付人随对应 PR 更新链接。需要讨论具体改动时，在对应 PR 留言，带上查询、时间范围和现象。

## 交付入口

| 成员 | 负责内容 | 仓库入口与当前状态 |
| --- | --- | --- |
| A | Grafana Dashboard、负载脚本、实验 A/C | [Dashboard JSON](../../observability/dashboards/venue-booking-lab3.json) · [负载脚本](../../scripts/load-test.py) · [PromQL、实验结果与分析](../lab3-report.md#4-dashboard-设计与-promql) · [本机截图与原始证据](evidence/a-local/)。A 本机集群的实验 A/C 已实测；C 主机为独立集群。 |
| B | API 指标、抓取清单、指标验证与报告第 3 章 | [报告与 PromQL](../lab3-report.md#3-指标接入与采集) · [ServiceMonitor](../../k8s/monitoring/api-servicemonitor.yaml) · [隔离集群验证记录](evidence/E-03-b-prometheus.json) · [团队证据复核](../lab3-report.md#团队集群交叉复核) |
| C | 团队监控环境、实验 B、报告整合 | [安装与访问](../../observability/README.md) · [Helm values](../../observability/values.yaml) · [实验 B 与环境实测](../lab3-report.md#52-实验-bkubernetes-工作负载观测) · [证据](evidence/c-team/experiment-b-final.json)。总报告按两个集群的实际批次记录实验结果。 |

## 团队环境与联调记录

每条联调记录填写交付时间、发起人和回答人。发起人是提出该项联调的人，回答人是实际提供答复或证据的人。交付时间记录答复或证据提交的北京时间，使用 `YYYY-MM-DD HH:mm:ss +08:00` 格式。新增联调事项时另起一行。

| 核对项 | 交付时间 | 发起人 | 回答人 | 实际配置或证据 |
| --- | --- | --- | --- | --- |
| Kubernetes context、应用 namespace、监控 namespace | 2026-12-14 10:39:00 +08:00 | A | C（kodia） | C 主机 `kind-venue-lab2`；应用 `venue-booking`；监控 `monitoring`。跨主机不能仅凭 context 名称连接，执行边界见下文。 |
| Helm release、Chart 版本、Prometheus/Grafana 访问命令 | 2026-12-14 10:39:00 +08:00 | A | C（kodia） | `kps` / Chart `96.2.1`；本机 9090/3000；完整 port-forward 命令见[监控说明](../../observability/README.md#访问和联调)。 |
| API 实际镜像、就绪副本、Prometheus API Targets | 2026-12-14 10:39:00 +08:00 | A | C（kodia） | `venue-booking-api:lab3-c-2707100-20261214`；API 2/2；两个不同 Pod `up=1`、lastError 为空。[就绪快照](evidence/c-team/team-ready.json) · [Targets 截图](evidence/c-team/prometheus-targets.png)。 |
| Dashboard 数据源、API 查询和实验时间范围 | 2026-12-14 10:39:00 +08:00 | A | C（kodia） | 数据源 UID `prometheus`；健康查询通过；A Dashboard 已导入，20 条 PromQL 有数据。[查询核查](evidence/c-team/dashboard-queries.json)。C 冒烟不替代 A/C；A 的独立集群正式实验时间与结论见下节。 |
| B 复核团队 Targets 与 API 面板口径 | 2026-12-14 11:56:51 +08:00 | C（kodia） | B | 对照 C 在 `kind-venue-lab2` 的实际快照与已合入的 Dashboard JSON，确认两个 UP 目标、7 个 API 面板的 8 条 PromQL、201/409/取消 200 累计值及平均/P95 查询。隔离集群另有重复取消证据。A 可按报告的采样说明核对正式实验数据。[复核结果](../lab3-report.md#团队集群交叉复核) |

B 已在隔离 kind 集群验证两个 API Pod 分别为 UP。C 主机的实测由 C 采集，B 已复核归档中的 Targets 和 Dashboard 查询；A 本机复现与实验见下节。核对业务事件时结合原始计数与客户端输出，各阶段趋势采用固定 5 分钟窗口。Grafana 错误速率和 5xx 比例的纵轴已由 A 修正，见下方交接说明。C 部署时可按 [报告第 3.4 节](../lab3-report.md#34-servicemonitor-和部署) 核对 namespace 和 release；指标语义与查询见 [第 3.5 节](../lab3-report.md#35-指标正确性验证)。

A 的[实验 A 记录](../lab3-report.md#51-实验-a正常业务负载)包含集群内发压、四阶段时间与结果。此前准备阶段的“待实测”状态已由本机实测记录取代。

A 的[实验 C 记录](../lab3-report.md#53-实验-c单个-api-pod-删除与恢复)包含 API Pod 删除、抓取异常、替代 Pod 恢复时间线。故障阶段使用持续只读请求并记录失败数，操作仅针对 A 本机实验集群。

2026-12-14 08:33:45 +08:00，A 在本机仅找到 `kind-venue-lab2-a`：三个节点 Ready，API 为旧 Lab2 镜像、2/2 就绪，但没有 `monitoring` namespace。[准备检查记录](evidence/E-01-a-local-readiness.txt)仅证明本机可连接 Lab2 集群；该记录早于 C 本轮部署；最新团队环境见上表及下方交接说明。

## C 的团队环境交接（2026-12-14）

环境已经满足 A 开展实测的前提。Grafana Dashboard UID `venue-booking-lab3`，namespace `venue-booking`，本机入口 `http://127.0.0.1:3000/d/venue-booking-lab3`，Prometheus `http://127.0.0.1:9090`。密码由本机 Secret 读取，不在文档中传递。组件版本、安装及访问命令见监控 README。

A 的 `kind-venue-lab2-a` 与 C 的 `kind-venue-lab2` 是不同机器上的集群；上述 localhost 入口只适用于 C 主机。未配置或验证远程连接。A 的集群已列入[本组 Lab 2 验收记录](../lab2/acceptance.md)，属于本组实际使用的实验集群；C 的交接反馈允许 A 在本机部署监控和 B 的指标镜像后完成实验 A/C。A 据此在本机部署同版 Chart、指标镜像与 Dashboard，故障注入只作用于 `kind-venue-lab2-a / venue-booking` 的一个 API Pod。A 的镜像标签、截图和时间线均对应本机集群，不能混用 C 的截图或时间。

C 已完成实验 B：手动报告 Job 完成；10:39 自动 CronJob 子任务完成；10:39:26 已恢复正式调度 `10 0 * * *`，保留 `Asia/Shanghai`、`PREVIOUS_DAY`、`Forbid`。本轮联调记录回答人是 C，不代表 A/B 已共同签署验收。

联调中发现的展示改进项已修正：HTTP 错误速率使用从 0 起的自适应纵轴和 `0.01 req/s` 软上限；5xx 比例查询仍返回 0–1，面板纵轴上限改为 `1`，即显示 0–100%。[修正后实验 A 截图](evidence/a-local/dashboard-experiment-a.png)显示 409 曲线和 0–100% 的 5xx 纵轴；C 原截图仍保留原交付效果，不替换为 A 本机截图。

## A 本机部署与实验 A/C 结果（2026-12-14）

本节由 A 在自己的 Windows amd64 主机实测；它不是对 C 主机的远程操作或三人共同签署的验收。复现步骤与本机镜像代理差异见[监控说明](../../observability/README.md#windows-amd64-本机复现2026-12-14)。

| 核对项 | 北京时间 `+08:00` | 本机配置或结果 | 证据 |
| --- | --- | --- | --- |
| 集群与监控 | 17:16:54 | context `kind-venue-lab2-a`；Kubernetes `v1.34.11`、三个 Ready 节点、`standard` StorageClass；Helm `v4.3.3`，release `kps` revision 7 / Chart `96.2.1` deployed；Prometheus 5Gi、Grafana 1Gi PVC Bound。 | [环境快照](evidence/a-local/E-02-a-environment.txt) |
| API 与抓取 | 17:18:07 原始查询；实验后复核截图 | `venue-booking-api:lab3-a-c9c329f-20261214-amd64`；API 2/2；`monitoring/venue-booking-api` ServiceMonitor 的 `release=kps`；两个不同 API Pod 的 `/actuator/prometheus` Targets 均 UP，`lastError` 为空。报告选图是实验后对同两个 Pod 的再次核查。 | [Targets 原始响应](evidence/a-local/E-03-a-targets.json) · [报告选图](evidence/a-local/prometheus-api-targets-report.png) · [完整页面](evidence/a-local/prometheus-targets.png) |
| Grafana 与 Dashboard | 17:10–17:24 | 本机 `127.0.0.1:13000`、数据源 UID `prometheus` 健康查询成功、Dashboard UID `venue-booking-lab3`；正常负载末 20 条 PromQL 均有序列，错误速率与 5xx 纵轴已修正。 | [数据源健康与面板配置](evidence/a-local/E-03-a-grafana.json) · [Dashboard 全景](evidence/a-local/dashboard-experiment-a-full.png) · [20 条原始查询](evidence/a-local/E-05-a-normal-end.json) |
| 实验 A 正常/较高负载与恢复 | 16:55:07–17:11:00 | 集群内客户端经 `http://api:8080` 发压；正常 150 轮、较高 600 轮，创建/预期冲突/取消分别为 30/30/30 和 120/120/120；两个 API Pod 均有正请求速率，无读取失败、无 5xx。停止超过 5 分钟后，两 Pod 业务速率均为 0。 | [正常负载计数](evidence/a-local/E-05-a-normal.json) · [较高负载计数](evidence/a-local/E-06-a-high.json) · [恢复期查询](evidence/a-local/E-07-a-recovery-after-5m.json) · [报告选图](附件/图2-正常负载与恢复.png) · [报告分析](../lab3-report.md#51-实验-a正常业务负载) |
| 实验 C Pod 删除与恢复 | 17:12:35–17:22:52 | 17:14:38 删除 `api-7858676868-cft2r`；17:14:45 新 Pod 抓取 `up=0`；17:15:00 API 可用副本 1/2；17:16:00 新 Pod `up=1`；17:16:15 可用副本 2/2。1200 轮持续读请求全部成功，`read_failures=0`；最终两个当前 Targets UP。 | [事件与最终状态](evidence/a-local/E-08-a-fault-events.txt) · [15 秒时序](evidence/a-local/E-08-a-fault-timeline-full.json) · [客户端计数](evidence/a-local/E-08-a-fault-load.json) · [故障截图](附件/图3-单Pod故障与恢复.png) · [报告分析](../lab3-report.md#53-实验-c单个-api-pod-删除与恢复) |

任务书禁止在非本组实验集群进行故障实验；本次 A 集群是本组 Lab 2 已验收的集群，因此未触及该禁止边界。分工计划提出“统一集群”指标联调与最终共同复现，当前 A 的实测结果尚未在 C 主机同场复测。最终团队报告须明确这是两个本组实验集群上的独立批次，分别标注 context、镜像和时间范围；如要宣称单一统一集群完成三组实验，应先在同一集群重新取证。

## 总报告整合状态（2026-12-15，历史记录）

[Markdown 总报告](../lab3-report.md)已整理为待共同核准稿，实验 B 正式选图见[索引](evidence/c-team/report-screenshots.md)。本次只整理现有归档，未执行集群实验。A/B/C 尚未共同签署最终核准；统一集群复核、最终标签与 elearning 提交仍待完成。

## Dashboard 与实验 A/C 章节复核交接（2026-12-16）

已按 A 本机归档的客户端计数、Prometheus 查询和 15 秒故障时序复核[总报告](../lab3-report.md)中的 Dashboard 与实验 A/C 内容。图 1、图 2、图 9 的引用有效；15 个面板、20 条 PromQL 与导出 JSON 一致；正常和较高负载的请求速率、409、平均/P95 耗时及资源数值与原始查询一致。故障记录中的 17:14:38 删除、17:14:45 新 Pod `up=0`、17:15:00 可用副本 1/2、17:16:00 新 Pod `up=1`、17:16:15 可用副本 2/2、17:16:30 新 Pod 出现请求速率，以及 2400 次成功读取和零读取失败，均与归档证据对应。

总报告补全逐面板 PromQL、含义与结果表，并将 17:11:00 明确标为历史查询计算时点；该结果于 18:11:04 补采。修订提交为 `ce1a2ac`，已合入远程 `develop`。A 范围的证据与文字已具备交由 C 进行报告收尾的条件；本次复核未重新运行集群实验，也不代表 A/B/C 已完成共同验收。

## C 收尾复核（2026-12-16，合并前记录）

远程 `develop` 的 `ac0f043` 已包含 A 的修订与复核记录，以及 B 的 `4eb500c` 修订。PR #22 已合入 C 分支（`5645762`），PR #21 再合入 develop（`295c24b`），无需重复合并。B（NinaZ65）于 2026-12-15 19:20:05 +08:00 核准 PR #21 的 B 负责范围，审批及修订分别见 [PR #21](https://github.com/Nianle-Li/cloud-native-software-tech-lab/pull/21)、[PR #22](https://github.com/Nianle-Li/cloud-native-software-tech-lab/pull/22)。A 的复核记录见上节；这些是各自范围的复核，不代表三人共同验收。

C 对照 `E-06-a-high-1703.json` 核实 B 留下的舍入问题：两个 API Pod 的 CPU 合计为 0.0882915963 核，保留四位小数为 **0.0883 核**；内存为 287875072 和 283693056 字节，换算为 274.5390625 和 270.55078125 MiB，取整为 **275/271 MiB**。总报告和 A 分报告据此修正原来的 0.0882 和 274/271，未改查询或原始证据。

本次收尾仅复核版本、文档和归档，未重新执行集群实验。总报告保留两台主机独立实验批次的边界；收尾修改尚待合入，最终 `lab3` 标签与 elearning 提交尚未执行。

## 任务书核对与当前交付状态（2026-12-16）

已核对《云原生软件技术-Lab3-可观测性实践》任务书全文。第 1–2 页要求沿用本组 Lab 2 本地 Kubernetes 环境和实际部署的组件；第 7–8 页要求三组实验分别记录操作、时间、截图和解释，故障实验不得在非本组集群执行；第 8–10 页要求配置、查询、截图和时间点相互对应。任务书未明确要求三组实验必须在同一个集群执行，也未要求三人同场复测或共同签署验收。

因此，统一集群复测归为团队原计划中的补充验证，不作为课程交付的前置条件。上文历史记录中的“统一集群复核待完成”和“待共同核准”反映当时的内部计划，当前状态以本节为准。A/B 已完成各自范围复核，C 已完成归档与 Markdown 文档收尾；这些工作不代表实际执行过同一集群下的三组实验。

GitHub 的 `main` 已合入 Lab 3 实现和初版总报告，远端 `lab3` 标签指向合并提交 `d5ed9a4`。交付修订更新了[Markdown 总报告](../lab3-report.md)和复现说明，原始实验数据可从上文证据入口核对。正式 PDF 由团队使用 VS Code 的 Markdown PDF 扩展从修订后的总报告导出，输出路径为 `docs/lab3-report.pdf`。

任务书要求在 2026-12-20 前提交 elearning。课程平台的提交状态以团队实际提交记录为准。
