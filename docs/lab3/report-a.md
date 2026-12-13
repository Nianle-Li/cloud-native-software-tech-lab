# Lab 3 角色 A：Dashboard 与观测实验

## 1. 工作范围与当前进度

按本组 ABC 分工计划，A 负责 Grafana Dashboard、正常业务负载实验 A、故障观测实验 C。本章只记录已实现或已验证的内容；B 的指标接入及隔离集群验证见 [报告 B](report-b.md)。

第一步已实现 [负载脚本](../../scripts/load-test.py)，用于产生可辨认的读请求、预约创建、时段冲突和取消请求。Dashboard JSON、集群负载实测及故障实验属于后续步骤，当前无对应截图或结论。

## 2. 实验 A 负载脚本设计

脚本从指定 API 地址读取场地详情，确认场地开放、预约时间落在营业时间内、预约日期至少是北京时间的次日。每轮读取场地列表和预约列表；每 `--write-every` 轮创建一笔预约，立即对同一场地、日期和时段再提交一次，严格核对 HTTP 409 与 `error.code=TIME_CONFLICT`，最后取消本轮创建的预约。若创建或冲突响应不符合预期，脚本报错退出；冲突检查失败时仍尝试取消已创建的预约。每次 HTTP 请求关闭连接，以便从集群内部经 Service 发起请求时观察多个 API 副本。

脚本使用标准库，无第三方依赖。参数 `--duration`、`--interval`、`--write-every` 控制运行时长、读请求周期和写请求频度；默认分别为 300 秒、2 秒、每 5 轮一次。结束或报错时输出开始/结束时间、轮数和各预期响应计数。输出为客户端请求记录，不能替代 Prometheus 指标和 Dashboard 截图。

在团队集群中，应从集群内客户端访问 `http://api:8080`，并使用实际开放场地及未来时段。例如：

```sh
python scripts/load-test.py --base-url http://api:8080 --venue-id 4 \
  --date 2026-12-15 --start 10:00 --end 10:30 \
  --duration 300 --interval 2 --write-every 5
```

命令中的场地、日期和时间只是参数示例，运行前必须根据团队集群实际数据替换。脚本会在数据库保留已取消的预约记录，实验时应使用专门测试场地和时段，避免与真实预约竞争。若客户端采用 `kubectl port-forward svc/api`，不能据此推断多个副本的分流；应使用集群内客户端或其他实际经过 Service 的链路。

实验计划按空闲、正常负载、较高负载、恢复四个阶段记录北京时间起止、相同的 PromQL 查询窗口、负载参数、请求计数及对应截图。较高负载阶段缩短 `--interval`，恢复阶段停止脚本并继续观测。集群实测及阶段参数确认后补充结果，不预填数值。

## 3. 本步验证

本地执行 `python -m unittest discover -s scripts -p test_load_test.py -v`，2 项测试通过：受控 HTTP 响应覆盖完整创建→冲突→取消流程，以及非 `TIME_CONFLICT` 的 409 报错并尝试取消。`python -m py_compile scripts/load-test.py scripts/test_load_test.py` 通过。该测试不证明团队集群的负载效果；需要待集群就绪后在同一 context 下对照 Prometheus、Grafana 和 API 实际响应。
