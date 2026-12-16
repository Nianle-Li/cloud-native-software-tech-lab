#!/usr/bin/env python3
"""Capture dashboard time series for the API Pod fault timeline."""

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


def timestamp(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone offset")
    return parsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prometheus", default="http://127.0.0.1:19090")
    parser.add_argument("--namespace", default="venue-booking")
    parser.add_argument("--start", type=timestamp, required=True)
    parser.add_argument("--end", type=timestamp, required=True)
    parser.add_argument("--step", type=int, default=15)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.start >= args.end or args.step < 1:
        parser.error("expected start < end and step >= 1")
    dashboard = json.loads((Path(__file__).resolve().parents[1] /
        "observability/dashboards/venue-booking-lab3.json").read_text(encoding="utf-8"))
    results = []
    for panel in dashboard["panels"]:
        if panel["id"] not in (2, 9, 15):
            continue
        for target in panel["targets"]:
            expr = target["expr"].replace("$namespace", args.namespace)
            params = urlencode({"query": expr, "start": args.start.timestamp(),
                                "end": args.end.timestamp(), "step": args.step})
            with urlopen(args.prometheus.rstrip("/") + "/api/v1/query_range?" + params,
                         timeout=30) as response:
                payload = json.load(response)
            if payload.get("status") != "success":
                raise RuntimeError(f"panel {panel['id']} query failed: {payload!r}")
            results.append({"panel_id": panel["id"], "panel": panel["title"],
                            "ref_id": target["refId"], "promql": expr,
                            "series": payload["data"]["result"]})
    document = {"captured_at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
                "start": args.start.isoformat(), "end": args.end.isoformat(),
                "step_seconds": args.step, "namespace": args.namespace, "results": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(document, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(f"Saved {len(results)} fault timeline queries to {args.output}")


if __name__ == "__main__":
    main()
