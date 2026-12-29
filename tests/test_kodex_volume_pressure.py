import importlib.util
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "update_kodex_volume_pressure.py"
SPEC = importlib.util.spec_from_file_location("kodex_volume_pressure", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def bar(date, time, close, volume):
    return MODULE.MinuteBar(
        timestamp=datetime.strptime(date + time, "%Y-%m-%d%H%M").replace(tzinfo=MODULE.SEOUL),
        open=close,
        high=close,
        low=close,
        close=close,
        volume=volume,
    )


class KodexVolumePressureTests(unittest.TestCase):
    def test_new_year_late_open_only(self):
        date = "2027-01-04"
        opening = datetime.fromisoformat(date + "T10:00:00")
        minutes = [opening + timedelta(minutes=i) for i in range(-1, 332)]
        bars = [bar(date, t.strftime("%H%M"), 100+i, 100) for i,t in enumerate(minutes[1:-1])]
        self.assertTrue(MODULE.is_complete_session(bars))
        self.assertFalse(MODULE.is_complete_session(bars[:-1]))
        rows = MODULE.estimate_minute_rows(bars, 1)
        self.assertFalse(rows[319]["neutral"])
        self.assertTrue(rows[320]["neutral"])
        url = MODULE.minute_request_url(date)
        self.assertIn("startDateTime=202701041000", url)
        self.assertIn("endDateTime=202701041530", url)

    def test_csat_session_requires_1630_and_shifts_auction(self):
        date = "2026-11-19"
        opening = datetime.fromisoformat(date + "T10:00:00")
        bars = [
            bar(date, (opening + timedelta(minutes=index)).strftime("%H%M"), 100 + index, 100)
            for index in range(391)
        ]
        self.assertFalse(MODULE.is_complete_session(bars[:331]))
        self.assertTrue(MODULE.is_complete_session(bars))
        self.assertIn("endDateTime=202611191630", MODULE.minute_request_url(date))
        rows = MODULE.estimate_minute_rows(bars, 1)
        self.assertFalse(rows[379]["neutral"])
        self.assertTrue(rows[380]["neutral"])

    def test_current_daily_api_list_skips_preopen_zero_volume(self):
        rows = MODULE.normalize_daily_volumes([
            {"localTradedAt": "2026-09-18", "accumulatedTradingVolume": 0},
            {"localTradedAt": "2026-09-17", "accumulatedTradingVolume": 15559088},
        ])
        self.assertEqual(rows, {"2026-09-17": 15559088})

    def setUp(self):
        self.date = "2026-08-05"
        self.collected_at = datetime(2026, 8, 6, 7, 20, tzinfo=MODULE.timezone.utc)

    def complete_bars(self, second_close=101.0):
        rows = [bar(self.date, "0900", 100.0, 100)]
        for minute in range(1, 300):
            hour = 9 + minute // 60
            minute_of_hour = minute % 60
            rows.append(bar(self.date, f"{hour:02d}{minute_of_hour:02d}", second_close, 10))
        rows.append(bar(self.date, "1530", second_close, 100))
        return rows

    def test_invalid_day_is_excluded_before_sigma_and_later_dates_still_run(self):
        bars = self.complete_bars()
        total = sum(b.volume for b in bars)
        dates = {"2026-08-07": total - 1, "2026-08-06": total, self.date: total}
        with patch.object(MODULE, "fetch_json", side_effect=[[], TimeoutError(), []]), \
                patch.object(MODULE, "normalize_minute_bars", return_value=bars):
            self.assertEqual(MODULE.collect_sessions(dates, [], 3), {self.date: bars})
        with patch.object(MODULE, "fetch_json", return_value=[]), \
                patch.object(MODULE, "normalize_minute_bars", return_value=bars):
            with self.assertRaisesRegex(ValueError, "no completed"):
                MODULE.collect_sessions(dates, [], 1)
            with self.assertRaisesRegex(ValueError, "exceeds"):
                MODULE.collect_sessions(dates, ["2026-08-07"], 1)

    def test_saved_minutes_avoid_retroactive_adjustment(self):
        bars = self.complete_bars()
        total = sum(b.volume for b in bars)
        day = MODULE.build_intraday_day(self.date, bars, total, 1.0, 300, self.collected_at)
        with tempfile.TemporaryDirectory() as folder, patch.object(MODULE, "fetch_json") as fetch:
            path = Path(folder) / f"{self.date}.json"
            path.write_text(json.dumps(day), encoding="utf-8")
            result = MODULE.collect_sessions({self.date: total}, [], 1, Path(folder))
            self.assertEqual(result[self.date], bars)
            fetch.assert_not_called()

    def test_rising_minutes_increase_estimated_buy_pressure(self):
        bars = self.complete_bars(second_close=110.0)
        result = MODULE.estimate_day(
            self.date,
            bars,
            sum(item.volume for item in bars) + 50,
            sigma=1.0,
            sigma_sample_size=300,
            collected_at=self.collected_at,
        )
        self.assertGreater(result["estimatedBuyVolume"], result["estimatedSellVolume"])
        self.assertEqual(result["estimatedBuyVolume"] + result["estimatedSellVolume"], result["dailyVolume"])

    def test_falling_minutes_increase_estimated_sell_pressure(self):
        bars = self.complete_bars(second_close=90.0)
        result = MODULE.estimate_day(
            self.date,
            bars,
            sum(item.volume for item in bars),
            sigma=1.0,
            sigma_sample_size=300,
            collected_at=self.collected_at,
        )
        self.assertGreater(result["estimatedSellVolume"], result["estimatedBuyVolume"])

    def test_auction_and_uncovered_volume_are_neutral(self):
        bars = self.complete_bars(second_close=100.0)
        minute_volume = sum(item.volume for item in bars)
        result = MODULE.estimate_day(
            self.date,
            bars,
            minute_volume + 100,
            sigma=1.0,
            sigma_sample_size=300,
            collected_at=self.collected_at,
        )
        self.assertEqual(result["estimatedBuyVolume"], result["estimatedSellVolume"])
        self.assertEqual(result["neutralVolume"], 300)

    def test_existing_date_is_not_replaced_without_explicit_request(self):
        archive = MODULE.empty_archive()
        original = {"date": self.date, "dailyVolume": 100, "estimatedBuyVolume": 55, "estimatedSellVolume": 45}
        archive["days"] = [original]
        incoming = [{"date": self.date, "dailyVolume": 200, "estimatedBuyVolume": 100, "estimatedSellVolume": 100}]
        merged, changed = MODULE.merge_days(archive, incoming, self.collected_at)
        self.assertEqual(changed, [])
        self.assertIs(merged, archive)
        self.assertEqual(merged["days"][0], original)

    def test_archive_write_is_stable_and_sorted(self):
        archive = MODULE.empty_archive()
        incoming = [
            {"date": "2026-08-05", "dailyVolume": 100, "estimatedBuyVolume": 50, "estimatedSellVolume": 50},
            {"date": "2026-08-04", "dailyVolume": 100, "estimatedBuyVolume": 50, "estimatedSellVolume": 50},
        ]
        merged, changed = MODULE.merge_days(archive, incoming, self.collected_at)
        self.assertEqual(changed, ["2026-08-04", "2026-08-05"])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "archive.json"
            content = MODULE.serialize_archive(merged)
            MODULE.write_atomic(output, content)
            self.assertEqual(output.read_text(encoding="utf-8"), content)
            decoded = json.loads(content)
            self.assertEqual([row["date"] for row in decoded["days"]], ["2026-08-04", "2026-08-05"])

    def test_intraday_rows_conserve_each_minute_and_build_cvd(self):
        bars = self.complete_bars(second_close=110.0)
        rows = MODULE.estimate_minute_rows(bars, sigma=1.0)
        self.assertEqual(len(rows), len(bars))
        for source, row in zip(bars, rows):
            self.assertEqual(row["estimatedBuyVolume"] + row["estimatedSellVolume"], source.volume)
            self.assertEqual(row["delta"], row["estimatedBuyVolume"] - row["estimatedSellVolume"])
        self.assertEqual(rows[-1]["cumulativeDelta"], sum(row["delta"] for row in rows))
        self.assertTrue(rows[0]["neutral"])
        self.assertTrue(rows[-1]["neutral"])

    def test_intraday_index_is_sorted_and_keeps_existing_days(self):
        index = MODULE.empty_intraday_index()
        index["days"] = [{"date": "2026-08-04", "path": "kodex-intraday/2026-08-04.json"}]
        merged = MODULE.merge_intraday_index(
            index,
            [{"date": "2026-08-05", "path": "kodex-intraday/2026-08-05.json"}],
            self.collected_at,
        )
        self.assertEqual([row["date"] for row in merged["days"]], ["2026-08-04", "2026-08-05"])


if __name__ == "__main__":
    unittest.main()
