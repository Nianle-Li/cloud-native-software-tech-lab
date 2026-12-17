"""Render the Lab 3 architecture as a print-friendly SVG.

The node positions and arrows below are the figure's editable source. Run this
file from any working directory to regenerate observability.svg.
"""

from pathlib import Path
from xml.etree import ElementTree as ET

OUT = Path(__file__).with_name("observability.svg")
SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)


def element(parent, tag, **attrs):
    return ET.SubElement(parent, f"{{{SVG}}}{tag}",
                         {("class" if k == "class_" else k.replace("_", "-")): str(v)
                          for k, v in attrs.items()})


root = ET.Element(f"{{{SVG}}}svg", {
    "width": "1480", "height": "850", "viewBox": "0 0 1480 850",
    "role": "img", "aria-labelledby": "title desc",
})
element(root, "title", id="title").text = "Lab 3 可观测性采集架构"
element(root, "desc", id="desc").text = (
    "业务请求经过 API Service 进入两个 API Pod。Prometheus Operator 根据 ServiceMonitor "
    "配置服务发现；Prometheus 分别抓取 API Pod、工作负载、容器和节点指标；Grafana 查询 Prometheus。"
)
defs = element(root, "defs")
for name, color in (("business", "#334155"), ("metric", "#356287"), ("config", "#687889")):
    marker = element(defs, "marker", id=f"arrow-{name}", viewBox="0 0 10 10",
                     refX="9", refY="5", markerWidth="7", markerHeight="7", orient="auto")
    element(marker, "path", d="M1 1 L9 5 L1 9", fill="none", stroke=color, stroke_width="1.5")
element(root, "style").text = """
text{font-family:'Noto Sans CJK SC','Microsoft YaHei','PingFang SC',Arial,sans-serif;fill:#17212b}
.heading{font-size:18px;font-weight:600}.label{font-size:17px;font-weight:600}
.detail{font-size:13px;fill:#536171}.edge-label{font-size:13px;fill:#425365}
.small{font-size:12px;fill:#586675}.zone{fill:#fafbfd;stroke:#cdd5dd;stroke-width:1.3}
.node{fill:#fff;stroke:#697887;stroke-width:1.3}
.observe{fill:#fff;stroke:#55718a;stroke-width:1.3}
.business{fill:none;stroke:#334155;stroke-width:1.9;marker-end:url(#arrow-business)}
.metric{fill:none;stroke:#356287;stroke-width:2;marker-end:url(#arrow-metric)}
.config{fill:none;stroke:#687889;stroke-width:1.8;stroke-dasharray:6 5;marker-end:url(#arrow-config)}
.query{fill:none;stroke:#334155;stroke-width:1.9;stroke-dasharray:2 4;marker-end:url(#arrow-business)}
"""


def rect(x, y, width, height, css, radius=4):
    element(root, "rect", x=x, y=y, width=width, height=height, rx=radius, class_=css)


def label(x, y, value, css="label", anchor=None):
    attrs = {"x": x, "y": y, "class_": css}
    if anchor:
        attrs["text_anchor"] = anchor
    element(root, "text", **attrs).text = value


def box(x, y, width, height, heading, details, css="node"):
    rect(x, y, width, height, css)
    center = x + width / 2
    first_y = y + (27 if len(details) == 1 else 29)
    label(center, first_y, heading, anchor="middle")
    for index, detail in enumerate(details):
        label(center, first_y + 22 + 19 * index, detail, "detail", "middle")


def arrow(path, css, caption=None, caption_at=None):
    element(root, "path", d=path, class_=css)
    if caption is not None:
        label(*caption_at, caption, "edge-label")


# Two neutral bands show namespace ownership; clients remain outside them.
element(root, "rect", width="1480", height="850", fill="#fff")
rect(220, 70, 1220, 324, "zone", 5)
rect(40, 450, 1400, 333, "zone", 5)
label(245, 102, "应用命名空间 · venue-booking", "heading")
label(65, 482, "监控命名空间 · monitoring", "heading")

# Application path and workload roles.
box(40, 157, 145, 66, "浏览器", ["业务请求"])
box(40, 290, 145, 66, "负载客户端", ["集群内请求"])
box(260, 157, 170, 66, "Frontend", ["Nginx · /api/ 代理"])
box(500, 157, 165, 66, "API Service", ["ClusterIP · http:8080"])
box(744, 145, 235, 92, "API Deployment · 2 Pods", ["每个 Pod 暴露", "/actuator/prometheus"])
box(1121, 157, 277, 66, "PostgreSQL StatefulSet", ["业务数据库 · PVC"])
box(500, 300, 235, 58, "node-check DaemonSet", ["业务节点检查"])
box(1121, 300, 277, 58, "报告 Job / CronJob 子 Job", ["独立访问数据库"])
for path in ("M185 190 H260", "M430 190 H500", "M185 323 H470 V223 H500",
             "M665 190 H744", "M979 190 H1121", "M1259 300 V223"):
    arrow(path, "business")
label(1016, 177, "SQL", "edge-label")

# ServiceMonitor is configuration, not a metric proxy.
box(80, 544, 210, 72, "Grafana", ["Dashboard · 1 GiB PVC"], "observe")
box(380, 544, 220, 72, "Prometheus", ["15 s 抓取 · 7 d / 5 GiB PVC"], "observe")
box(665, 535, 195, 65, "Prometheus Operator", ["生成抓取配置"], "observe")
box(935, 535, 215, 65, "ServiceMonitor", ["发现 API Service 端点"], "observe")
arrow("M290 580 H380", "query", "PromQL 查询", (298, 532))
arrow("M935 568 H860", "config", "读取配置", (869, 552))
arrow("M665 568 H600", "config", "配置", (617, 552))
arrow("M490 544 V420 H861 V237", "metric", "逐 Pod 抓取 /actuator/prometheus", (612, 409))

# Prometheus actively scrapes three other independent metrics sources.
box(665, 679, 213, 67, "kube-state-metrics", ["Kubernetes 对象状态"], "observe")
box(934, 679, 213, 67, "kubelet / cAdvisor", ["容器 CPU / 内存"], "observe")
box(1203, 679, 213, 67, "node-exporter", ["节点资源 · DaemonSet"], "observe")
for x in (771, 1040, 1309):
    arrow(f"M490 616 V654 H{x} V679", "metric")
label(521, 643, "抓取集群指标端点", "edge-label")
label(671, 766, "kube-state-metrics 从 Kubernetes API 读取工作负载状态，包括 node-check DaemonSet。", "small")

# Line patterns remain legible in grayscale printing.
for x, css, caption in ((62, "business", "业务调用"), (233, "metric", "指标抓取"),
                        (405, "config", "服务发现与配置"), (638, "query", "可视化查询")):
    # The legend uses the same strokes but no arrowheads.
    style = {"business": "stroke:#334155;stroke-width:1.9",
             "metric": "stroke:#356287;stroke-width:2",
             "config": "stroke:#687889;stroke-width:1.8;stroke-dasharray:6 5",
             "query": "stroke:#334155;stroke-width:1.9;stroke-dasharray:2 4"}[css]
    element(root, "path", d=f"M{x} 822 H{x+42}", style=style)
    label(x + 52, 826, caption, "small")

ET.ElementTree(root).write(OUT, encoding="utf-8", xml_declaration=True)
