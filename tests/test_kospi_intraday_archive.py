import importlib.util
import sys
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "update_kospi_intraday_archive.py"
SPEC = importlib.util.spec_from_file_location("kospi_intraday_archive", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class KospiIntradayArchiveTests(unittest.TestCase):
    def test_network_error_does_not_skip_following_date(self):
        day = dict(date="2026-12-22", minuteBars=381, flowSnapshotCount=200,
                   sourceLastAt="15:30", flowSourceLastAt="15:30", collectedAt="16:45")
        with patch.object(sys, "argv", ["collect", "--dry-run", "--date", "2026-12-21",
                                       "--date", "2026-12-22"]), \
                patch.object(MODULE.Path, "exists", return_value=False), \
                patch.object(MODULE, "build_day", side_effect=[TimeoutError(), day]) as build:
            self.assertEqual(MODULE.main(), 0)
            self.assertEqual(build.call_count, 2)

    def test_new_year_late_open_only(self):
        date = "2027-01-04"
        opening = datetime.fromisoformat(date + "T10:00:00")
        minutes = [opening + timedelta(minutes=i) for i in range(-1, 332)]
        rows = [dict(localDateTime=t.strftime("%Y%m%d%H%M%S"), openPrice=100, highPrice=101,
                     lowPrice=100, currentPrice=101, accumulatedTradingVolume=100) for t in minutes]
        normalized = MODULE.normalize_minute_rows(rows, date)
        self.assertEqual((normalized[0]["time"], normalized[-1]["time"]), ("10:00", "15:30"))
        url = MODULE.minute_url(date)
        self.assertIn("startDateTime=202701041000", url)
        self.assertIn("endDateTime=202701041530", url)

    def test_csat_session_rejects_normal_close_and_keeps_extended_bars(self):
        date = "2026-11-19"
        opening = datetime.fromisoformat(date + "T10:00:00")
        rows = [
            {"localDateTime": (opening + timedelta(minutes=index)).strftime("%Y%m%d%H%M%S"),
             "openPrice": 5000, "highPrice": 5001, "lowPrice": 5000,
             "currentPrice": 5001, "accumulatedTradingVolume": 100}
            for index in range(391)
        ]
        self.assertIn("endDateTime=202611191630", MODULE.minute_url(date))
        with self.assertRaisesRegex(ValueError, "completed minute session unavailable"):
            MODULE.normalize_minute_rows(rows[:331], date)
        self.assertEqual(MODULE.normalize_minute_rows(rows, date)[-1]["time"], "16:30")

    def test_retired_flow_endpoint_keeps_verified_prices_with_missing_flow(self):
        price = {"time": "15:30", "open": 6715, "high": 6717, "low": 6714, "close": 6716, "volume": 6809}
        gone = urllib.error.HTTPError("https://finance.naver.com/", 410, "Gone", {}, None)
        with patch.object(MODULE, "fetch_json", return_value=[]), \
                patch.object(MODULE, "normalize_minute_rows", return_value=[price]), \
                patch.object(MODULE, "collect_flow_rows", side_effect=gone):
            day = MODULE.build_day("2026-09-17", datetime(2026, 9, 18, tzinfo=timezone.utc))
        self.assertEqual(day["flowSnapshotCount"], 0)
        self.assertIsNone(day["flowSourceLastAt"])
        self.assertIsNone(day["bars"][0]["foreign"])
        self.assertEqual(day["bars"][0]["close"], 6716)

    def test_other_flow_http_failures_stay_visible(self):
        failure = urllib.error.HTTPError("https://finance.naver.com/", 503, "Unavailable", {}, None)
        with patch.object(MODULE, "fetch_json", return_value=[]), \
                patch.object(MODULE, "normalize_minute_rows", return_value=[{"time": "15:30", "close": 1, "volume": 1}]), \
                patch.object(MODULE, "collect_flow_rows", side_effect=failure):
            with self.assertRaises(urllib.error.HTTPError):
                MODULE.build_day("2026-09-17", datetime(2026, 9, 18, tzinfo=timezone.utc))
