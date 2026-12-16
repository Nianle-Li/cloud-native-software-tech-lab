"""Contract checks for the bounded Lab 3 workload."""

import importlib.util
import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("load_test", Path(__file__).with_name("load-test.py"))
load_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(load_test)


class LoadTestContract(unittest.TestCase):
    def args(self):
        tomorrow = (datetime.now(timezone(timedelta(hours=8))) + timedelta(days=1)).date()
        return load_test.parse_args(["--base-url", "http://api:8080", "--venue-id", "4",
                                     "--date", tomorrow.isoformat(), "--start", "10:00",
                                     "--end", "10:30", "--duration", "0.01",
                                     "--interval", "0.01", "--write-every", "1"])

    def test_complete_cycle_confirms_business_conflict_and_cleanup(self):
        calls = []

        def fake_request(base, method, path, body=None, timeout=5):
            calls.append((method, path))
            if path == "/api/venues/4":
                return 200, {"id": 4, "status": "OPEN", "open_time": "09:00", "close_time": "18:00"}
            if path in ("/api/venues", "/api/reservations") and method == "GET":
                return 200, []
            if path == "/api/reservations" and method == "POST":
                if sum(1 for item in calls if item == ("POST", path)) % 2:
                    return 201, {"id": 42}
                return 409, {"error": {"code": "TIME_CONFLICT"}}
            return 200, {"status": "CANCELLED"}

        output = io.StringIO()
        with patch.object(load_test, "request", side_effect=fake_request), redirect_stdout(output):
            load_test.run(self.args())
        summary = json.loads(output.getvalue())
        self.assertEqual(summary["phase"], "normal")
        self.assertTrue(summary["started_at"].endswith("+08:00"))
        self.assertGreaterEqual(summary["counts"]["conflict_409"], 1)
        self.assertEqual(summary["counts"]["created_201"], summary["counts"]["cancelled_200"])
        self.assertIn(("POST", "/api/reservations/42/cancel"), calls)

    def test_wrong_409_code_still_cancels_created_reservation(self):
        responses = [(200, {"id": 4, "status": "OPEN", "open_time": "09:00", "close_time": "18:00"}),
                     (200, []), (200, []), (201, {"id": 42}),
                     (409, {"error": {"code": "VENUE_CLOSED"}}),
                     (200, {"status": "CANCELLED"})]
        calls = []

        def fake_request(base, method, path, body=None, timeout=5):
            calls.append((method, path))
            return responses.pop(0)

        with patch.object(load_test, "request", side_effect=fake_request), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "TIME_CONFLICT"):
                load_test.run(self.args())
        self.assertEqual(calls[-1], ("POST", "/api/reservations/42/cancel"))

    def test_fault_phase_keeps_reading_after_503_without_writes(self):
        args = self.args()
        args.phase = "fault"
        calls = []

        def fake_request(base, method, path, body=None, timeout=5):
            calls.append((method, path))
            if path == "/api/venues/4":
                return 200, {"id": 4, "status": "OPEN", "open_time": "09:00", "close_time": "18:00"}
            if path == "/api/venues":
                return 503, {"error": {"code": "UNAVAILABLE"}}
            return 200, []

        output = io.StringIO()
        with patch.object(load_test, "request", side_effect=fake_request), redirect_stdout(output):
            load_test.run(args)
        summary = json.loads(output.getvalue())
        self.assertGreaterEqual(summary["counts"]["http_503"], 1)
        self.assertEqual(summary["counts"]["created_201"], 0)
        self.assertTrue(all(method == "GET" for method, _ in calls))


if __name__ == "__main__":
    unittest.main()
