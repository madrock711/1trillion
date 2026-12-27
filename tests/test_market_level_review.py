import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import market_level_review as levels


def candle(opening=105, low=98, high=109, close=101):
    return {"open": opening, "low": low, "high": high, "close": close}


class LevelTests(unittest.TestCase):
    def test_contact_is_not_a_gap_or_automatic_defence(self):
        gap = levels.evaluate_level("support", 100, candle(99))
        self.assertTrue(gap["gap"] and gap["gapReclaimed"])
        self.assertFalse(gap["touched"] or gap["held"])
        test = levels.evaluate_level("support", 100, candle(100, close=99))
        self.assertTrue(test["touched"] and test["broken"])
        hit = levels.evaluate_level("resistance", 109, candle())
        self.assertTrue(hit["near"] and hit["held"])
        miss = levels.evaluate_level("resistance", 110, candle())
        self.assertFalse(miss["near"] or miss["held"] or miss["broken"])

    def test_first_contact_and_exact_horizon(self):
        bars = [
            dict(time="09:00", **candle(low=101)),
            dict(time="09:03", **candle()),
            dict(time="09:11", **candle()),
            dict(time="09:33", **candle(close=99)),
            dict(time="09:41", **candle()),
        ]
        row = levels.evaluate_level("support", 100, candle(), bars)
        self.assertEqual(row["touchAt"], "09:03")
        self.assertFalse(row["response30"])
        self.assertTrue(row["held"])
        del bars[3]
        missing = levels.evaluate_level("support", 100, candle(), bars)
        self.assertIsNone(missing["response30"])
        summary = levels._stats([row, missing])
        self.assertEqual(summary["observed30"], 1)
        self.assertEqual(summary["reactions30"], 0)

    def test_daily_print_overrides_intraday(self):
        bar = dict(time="09:00", **candle(low=95))
        result = levels.evaluate_level("support", 100, candle(low=101), [bar])
        self.assertFalse(result["touched"])
        self.assertIsNone(result["touchAt"])

    def test_no_imputation_and_paired_benchmark(self):
        history = [candle()] * 20
        self.assertEqual(levels._median_levels(history), {})
        self.assertEqual(levels._median_levels(history + [None]), {})
        expected = levels._median_levels(history + [candle(close=102)])
        self.assertAlmostEqual(expected["support"], 102 * 98 / 101)
        a = levels.evaluate_level("support", 100, candle())
        b = levels.evaluate_level("support", 98, candle())
        stats = levels._compare([a, dict(b, candidate=a)])
        self.assertEqual(stats["n"], 2)
        self.assertEqual(stats["candidate"]["published"]["n"], 1)
        self.assertEqual(stats["candidate"]["published"]["maePct"], 0)
        self.assertIsNone(stats["baseline"]["maePct"])

    def test_signed_errors_use_actual_extremes_as_denominator(self):
        high = levels.evaluate_level("resistance", 108, candle(high=120))
        low = levels.evaluate_level("support", 102, candle(low=100))
        self.assertAlmostEqual(high["signedErrorPct"], -10)
        self.assertAlmostEqual(low["signedErrorPct"], 2)
        self.assertEqual(levels._stats([high, low])["biasPct"], -4)
        self.assertEqual(levels._stats([high, low])["maePct"], 6)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ledger = self.root / "research/evaluation"
        self.day = "2026-12-24"
        self.fid = self.day + "-080100-same-close"
        self.snapshot = self.root / "assets/data/market-dashboard-20261224-0801.json"
        self.issued = self.day + "T08:01:00+09:00"
        self.git("init", "-q")
        self.write(self.ledger / "forecasts" / (self.fid + ".json"), {
            "forecastId": self.fid, "visibility": "public", "issuedAt": self.issued,
            "evaluationBucket": "preopen", "contentHash": "test",
            "target": {"sessionDate": self.day, "leadSessions": 0},
        })
        self.write(self.ledger / "trading-sessions.json", {"sessions": [self.day]})
        for kind, minutes in (("pushed", "02"), ("deploy_verified", "05")):
            self.write(self.ledger / "publications" / (self.fid + "-" + kind.replace("_", "-") + ".json"), {
                "forecastId": self.fid, "eventType": kind, "commitSha": "original",
                "occurredAt": self.day + "T08:" + minutes + ":00+09:00",
                "availabilityStatus": "available", "contentHash": "test",
            })
        self.data = {"generatedAt": self.issued, "strategyLevels": [
            {"asset": "KOSPI", "support": "100 / 95", "resistance": "109"},
            {"asset": "KODEX 레버리지", "support": "9,500원", "resistance": "10,500원"},
        ]}
        self.write(self.snapshot, self.data)

    def git(self, *args, stamp=None):
        import os
        env = os.environ.copy()
        if stamp:
            env.update(GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "-c", "commit.gpgsign=false", *args], cwd=self.root, check=True, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def write(self, path, data):
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def commit(self, stamp):
        self.git("add", ".")
        self.git("commit", "-qm", "snapshot", stamp=stamp)

    def test_first_blob_survives_revisions_and_excludes_current_day(self):
        self.commit(self.issued)
        self.data["strategyLevels"][0]["support"] = "98"
        self.write(self.snapshot, self.data)
        self.commit(self.day + "T18:00:00+09:00")
        daily = {self.day: candle()}
        self.assertFalse(levels.review_levels(self.root, self.day, daily=daily)["rows"])
        later = "2026-12-28"
        report = levels.review_levels(self.root, later, daily=daily)
        self.assertEqual(report["verified"]["KOSPI"]["support"]["held"], 1)
        self.assertEqual(report["rows"][0]["level"], 100)
        self.assertEqual(report["verified"]["KODEX"]["support"]["n"], 0)
        restricted = levels.review_levels(self.root, later, set(), daily)
        self.assertEqual(restricted["all"]["KOSPI"]["support"]["n"], 1)
        self.assertEqual(restricted["verified"]["KOSPI"]["support"]["n"], 0)
        self.assertFalse(levels.review_levels(self.root, later, {self.fid}, {})["rows"])

    def test_backdated_snapshot_added_after_open_is_rejected(self):
        self.commit(self.day + "T09:01:00+09:00")
        report = levels.review_levels(self.root, "2026-12-28", {self.fid}, {self.day: candle()})
        self.assertEqual(report["rows"], [])

    def test_new_contract_can_replace_draft_in_its_own_commit_only(self):
        self.git("add", self.snapshot.as_posix())
        self.git("commit", "-qm", "draft", stamp=self.day + "T08:00:00+09:00")
        self.data["strategyLevels"][0]["support"] = "98"
        self.write(self.snapshot, self.data)
        self.commit(self.issued)
        report = levels.review_levels(self.root, "2026-12-28", {self.fid}, {self.day: candle()})
        self.assertEqual(report["rows"][0]["level"], 98)
        self.assertEqual(report["verified"]["KOSPI"]["support"]["n"], 1)

    def test_separate_snapshot_commit_cannot_stand_in_for_release(self):
        self.snapshot.unlink()
        self.commit(self.issued)
        self.write(self.snapshot, self.data)
        self.commit(self.day + "T08:02:00+09:00")
        result = levels.review_levels(self.root, "2026-12-28", {self.fid}, {self.day: candle()})
        self.assertEqual(result["rows"], [])


if __name__ == "__main__":
    unittest.main()
