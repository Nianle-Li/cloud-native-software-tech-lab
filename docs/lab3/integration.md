# Lab 3 联调与交付

A、B、C 在这里登记成果链接和联调结果，每项信息记录一次。代码、Dashboard、报告章节和截图保存在各自的仓库路径，由交付人随对应 PR 更新链接。需要讨论具体改动时，在对应 PR 留言，带上查询、时间范围和现象。

## 交付入口

| 成员 | 负责内容 | 仓库入口与当前状态 |
| --- | --- | --- |
| A | Grafana Dashboard、负载脚本、实验 A/C | C 已在团队 Grafana 导入 Dashboard 并完成冒烟，正式实验 A/C 结果待 A 登记。[Dashboard JSON](../../observability/dashboards/venue-booking-lab3.json) · [负载脚本](../../scripts/load-test.py) · [设计、PromQL 与验证记录](report-a.md) |
| B | API 指标、抓取清单、指标验证与报告第 3 章 | [报告与 PromQL](report-b.md) · [ServiceMonitor](../../k8s/monitoring/api-servicemonitor.yaml) · [隔离集群验证记录](evidence/E-03-b-prometheus.json) · [团队证据复核](report-b.md#团队集群交叉复核) |
| C | 团队监控环境、实验 B、报告整合 | [安装与访问](../../observability/README.md) · [Helm values](../../observability/values.yaml) · [实验 B 与环境实测](report-c.md) · [证据](evidence/c-team/experiment-b-final.json)。报告整合等待 A 的完整实验 A/C。 |

## 团队环境与联调记录

每条联调记录填写交付时间、发起人和回答人。发起人是提出该项联调的人，回答人是实际提供答复或证据的人。交付时间记录答复或证据提交的北京时间，使用 `YYYY-MM-DD HH:mm:ss +08:00` 格式。新增联调事项时另起一行。

| 核对项 | 交付时间 | 发起人 | 回答人 | 实际配置或证据 |
| --- | --- | --- | --- | --- |
| Kubernetes context、应用 namespace、监控 namespace | 2026-12-14 10:39:00 +08:00 | A | C（kodia） | C 主机 `kind-venue-lab2`；应用 `venue-booking`；监控 `monitoring`。跨主机不能仅凭 context 名称连接，执行边界见下文。 |
| Helm release、Chart 版本、Prometheus/Grafana 访问命令 | 2026-12-14 10:39:00 +08:00 | A | C（kodia） | `kps` / Chart `96.2.1`；本机 9090/3000；完整 port-forward 命令见[监控说明](../../observability/README.md#访问和联调)。 |
| API 实际镜像、就绪副本、Prometheus API Targets | 2026-12-14 10:39:00 +08:00 | A | C（kodia） | `venue-booking-api:lab3-c-2707100-20261214`；API 2/2；两个不同 Pod `up=1`、lastError 为空。[就绪快照](evidence/c-team/team-ready.json) · [Targets 截图](evidence/c-team/prometheus-targets.png)。 |
| Dashboard 数据源、API 查询和实验时间范围 | 2026-12-14 10:39:00 +08:00 | A | C（kodia） | 数据源 UID `prometheus`；健康查询通过；A Dashboard 已导入，20 条 PromQL 有数据。[查询核查](evidence/c-team/dashboard-queries.json)。C 冒烟不替代 A/C，正式实验时间与结论仍待 A。 |
| B 复核团队 Targets 与 API 面板口径 | 2026-12-14 11:56:51 +08:00 | C（kodia） | B | 对照 C 在 `kind-venue-lab2` 的实际快照与已合入的 Dashboard JSON，确认两个 UP 目标、7 个 API 面板的 8 条 PromQL、201/409/取消 200 累计值及平均/P95 查询。隔离集群另有重复取消证据。A 可按报告的采样说明核对正式实验数据。[复核结果](report-b.md#团队集群交叉复核) |

B 已在隔离 kind 集群验证两个 API Pod 分别为 UP。团队集群的实测由 C 采集，B 已复核归档中的 Targets 和 Dashboard 查询。A 开展正式实验时可用原始计数与客户端输出核对业务事件，并用固定 5 分钟窗口比较各阶段趋势。Grafana 错误速率和 5xx 比例的纵轴调整见下方 C 的交接事项。[指标解释与查询](report-b.md#35-指标正确性验证)

A 的 [实验 A 执行步骤](report-a.md#5-实验-a团队集群执行步骤待实测)已列出集群内发压、四阶段观察和截图要求。该准备记录编写时团队 context、Grafana 数据源尚未登记；C 的本轮环境登记见上表，A 正式实验时间仍待实测后补入，不以准备步骤代替实验结果。

A 已补充[实验 C 的 API Pod 删除、恢复和时间线方案](report-a.md#6-实验-capi-pod-删除与恢复执行方案待实测)。Dashboard 增加按 Pod 的抓取状态面板，故障阶段负载使用只读请求并记录失败数。故障操作须待团队 Lab3 环境与实验 A 正常负载验证后进行；此处尚无故障实测结果。

2026-12-14 08:33:45 +08:00，A 在本机仅找到 `kind-venue-lab2-a`：三个节点 Ready，API 为旧 Lab2 镜像、2/2 就绪，但没有 `monitoring` namespace。[准备检查记录](evidence/E-01-a-local-readiness.txt)仅证明本机可连接 Lab2 集群；该记录早于 C 本轮部署；最新团队环境见上表及下方交接说明。

## C 的团队环境交接（2026-12-14）

环境已经满足 A 开展实测的前提。Grafana Dashboard UID `venue-booking-lab3`，namespace `venue-booking`，本机入口 `http://127.0.0.1:3000/d/venue-booking-lab3`，Prometheus `http://127.0.0.1:9090`。密码由本机 Secret 读取，不在文档中传递。组件版本、安装及访问命令见监控 README。

A 的 `kind-venue-lab2-a` 与 C 的 `kind-venue-lab2` 是不同机器上的集群；上述 localhost 入口只适用于 C 主机。默认在 C 主机运行已合入的 A 脚本、共同核对结果，未配置或验证远程连接。下一步先运行正式实验 A、确认正常负载后再做实验 C；取得真实截图和时间线后由 A 更新其报告章节。C 未代填 A 的实验结论。

C 已完成实验 B：手动报告 Job 完成；10:39 自动 CronJob 子任务完成；10:39:26 已恢复正式调度 `10 0 * * *`，保留 `Asia/Shanghai`、`PREVIOUS_DAY`、`Forbid`。本轮联调记录回答人是 C，不代表 A/B 已共同签署验收。

联调中发现的展示改进项（交给 A）：当前 JSON 的 HTTP 错误速率与 5xx 比例面板共用默认纵轴上限 100；5xx 使用 0–1 百分比单位时界面可显示到 10000%，低速错误曲线也会被压平。PromQL 返回正常，正式实验截图前建议 A 为比例面板设 0–1、错误速率使用合理自动范围；当前 C 截图保留原交付的实际效果，不据此更改 A 的查询口径。
