#!/usr/bin/env python3
"""Generate a bounded, auditable Lab 3 reservation workload."""

import argparse
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


# The application's business clock is Asia/Shanghai (UTC+08:00, without DST).
# A fixed offset also works in minimal Python containers without tzdata.
BUSINESS_ZONE = timezone(timedelta(hours=8))


def request(base_url, method, path, body=None, timeout=5):
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Accept": "application/json", "Connection": "close"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = Request(base_url + path, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=timeout) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        with error:
            return error.code, json.load(error)


def require(status, body, expected, label, code=None):
    error_code = body.get("error", {}).get("code") if isinstance(body, dict) else None
    if status != expected or (code is not None and error_code != code):
        raise RuntimeError(f"{label}: expected HTTP {expected}"
                           + (f" / {code}" if code else "")
                           + f", got HTTP {status} / {body!r}")


def run(args):
    status, venue = request(args.base_url, "GET", f"/api/venues/{args.venue_id}", timeout=args.timeout)
    require(status, venue, 200, "venue preflight")
    if venue.get("id") != args.venue_id or venue.get("status") != "OPEN":
        raise RuntimeError("selected venue is missing or closed")
    if args.start < venue["open_time"] or args.end > venue["close_time"]:
        raise RuntimeError("reservation window is outside venue hours")
    if args.reservation_date < datetime.now(BUSINESS_ZONE).date() + timedelta(days=1):
        raise RuntimeError("reservation date must be tomorrow or later")

    started_at = datetime.now(BUSINESS_ZONE).isoformat(timespec="seconds")
    start = time.monotonic()
    deadline = start + args.duration
    next_request = start
    counts = {"venues_200": 0, "reservations_200": 0, "created_201": 0,
              "conflict_409": 0, "cancelled_200": 0, "read_failures": 0}
    cycle = 0
    try:
        while time.monotonic() < deadline:
            for path, key in (("/api/venues", "venues_200"),
                              ("/api/reservations", "reservations_200")):
                try:
                    status, body = request(args.base_url, "GET", path, timeout=args.timeout)
                except (URLError, ValueError):
                    if args.phase != "fault":
                        raise
                    counts["read_failures"] += 1
                    continue
                if args.phase == "fault" and status != 200:
                    counts["read_failures"] += 1
                    counts[f"http_{status}"] = counts.get(f"http_{status}", 0) + 1
                    continue
                require(status, body, 200, path)
                counts[key] += 1
            cycle += 1
            if args.phase != "fault" and cycle % args.write_every == 0:
                payload = {"venue_id": args.venue_id, "booked_by": "lab3-load-test",
                           "reservation_date": args.reservation_date.isoformat(),
                           "start_time": args.start, "end_time": args.end,
                           "attendee_count": 1, "purpose": "Lab3 observability test"}
                status, created = request(args.base_url, "POST", "/api/reservations", payload,
                                          args.timeout)
                require(status, created, 201, "create reservation")
                reservation_id = created.get("id")
                if not isinstance(reservation_id, int) or reservation_id <= 0:
                    raise RuntimeError("creation returned no valid reservation ID")
                counts["created_201"] += 1
                try:
                    status, conflict = request(args.base_url, "POST", "/api/reservations",
                                               payload, args.timeout)
                    require(status, conflict, 409, "overlapping reservation", "TIME_CONFLICT")
                    counts["conflict_409"] += 1
                finally:
                    status, cancelled = request(args.base_url, "POST",
                                                f"/api/reservations/{reservation_id}/cancel",
                                                timeout=args.timeout)
                    require(status, cancelled, 200, "cancel reservation")
                    if cancelled.get("status") != "CANCELLED":
                        raise RuntimeError("cancel response did not confirm CANCELLED")
                    counts["cancelled_200"] += 1
            next_request += args.interval
            time.sleep(max(0, min(next_request - time.monotonic(), deadline - time.monotonic())))
    finally:
        print(json.dumps({"started_at": started_at,
                          "finished_at": datetime.now(BUSINESS_ZONE).isoformat(timespec="seconds"),
                          "elapsed_seconds": round(time.monotonic() - start, 3),
                          "target": args.base_url, "venue_id": args.venue_id,
                          "reservation_date": args.reservation_date.isoformat(),
                          "window": [args.start, args.end],
                          "phase": args.phase, "interval_seconds": args.interval,
                          "write_every": args.write_every,
                          "cycles": cycle, "counts": counts}, ensure_ascii=False))


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True, help="reachable API origin, e.g. http://api:8080")
    parser.add_argument("--venue-id", required=True, type=int)
    parser.add_argument("--date", required=True, type=date.fromisoformat, dest="reservation_date")
    parser.add_argument("--start", required=True, help="HH:MM")
    parser.add_argument("--end", required=True, help="HH:MM")
    parser.add_argument("--duration", type=float, default=300, help="seconds; default 300")
    parser.add_argument("--interval", type=float, default=2, help="seconds per cycle; default 2")
    parser.add_argument("--write-every", type=int, default=5, help="one create/conflict/cancel per N cycles")
    parser.add_argument("--timeout", type=float, default=5, help="HTTP timeout in seconds")
    parser.add_argument("--phase", choices=("normal", "high", "fault"), default="normal",
                        help="label recorded in the JSON summary")
    args = parser.parse_args(argv)
    args.base_url = args.base_url.rstrip("/")
    if not args.base_url.startswith(("http://", "https://")) or args.venue_id <= 0:
        parser.error("base URL must be HTTP(S) and venue ID must be positive")
    try:
        start = datetime.strptime(args.start, "%H:%M").time()
        end = datetime.strptime(args.end, "%H:%M").time()
    except ValueError:
        parser.error("start and end must be HH:MM")
    if start >= end or min(args.duration, args.interval, args.timeout) <= 0 or args.write_every <= 0:
        parser.error("start must precede end; durations, interval, timeout and write-every must be positive")
    return args


if __name__ == "__main__":
    try:
        run(parse_args())
    except (RuntimeError, URLError, ValueError, KeyError) as error:
        print(f"load test failed: {error}", file=sys.stderr)
        sys.exit(1)
