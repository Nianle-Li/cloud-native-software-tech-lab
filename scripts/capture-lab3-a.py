#!/usr/bin/env python3
"""Capture all Dashboard PromQL results from one Prometheus evaluation time."""

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prometheus", default="http://127.0.0.1:19090")
    parser.add_argument("--namespace", default="venue-booking")
    parser.add_argument("--at", type=datetime.fromisoformat,
                        help="evaluate at an ISO 8601 timestamp with an explicit timezone")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if len(args.namespace) > 63 or not re.fullmatch(r"[a-z0-9](?:[-a-z0-9]*[a-z0-9])?", args.namespace):
        parser.error("namespace must be a Kubernetes DNS label")
    dashboard_path = Path(__file__).resolve().parents[1] / "observability/dashboards/venue-booking-lab3.json"
    dashboard = json.loads(dashboard_path.read_text(encoding="utf-8"))
    if args.at is not None and args.at.tzinfo is None:
        parser.error("--at must include a timezone offset")
    captured_at = datetime.now(timezone.utc)
    evaluated_at = args.at or captured_at
    results = []
    for panel in dashboard["panels"]:
        for target in panel["targets"]:
            expr = target["expr"].replace("$namespace", args.namespace)
            url = args.prometheus.rstrip("/") + "/api/v1/query?" + urlencode(
                {"query": expr, "time": evaluated_at.timestamp()})
            with urlopen(url, timeout=20) as response:
                payload = json.load(response)
            if payload.get("status") != "success":
                raise RuntimeError(f"panel {panel['id']} query failed: {payload!r}")
            results.append({"panel_id": panel["id"], "panel": panel["title"],
                            "ref_id": target["refId"], "promql": expr,
                            "series": payload["data"]["result"]})
    document = {"captured_at": captured_at.astimezone(
                    timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
                "evaluated_at": evaluated_at.astimezone(
                    timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
                "prometheus": args.prometheus, "namespace": args.namespace,
                "dashboard_uid": dashboard["uid"], "results": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(document, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(f"Saved {len(results)} queries to {args.output}")


if __name__ == "__main__":
    main()
