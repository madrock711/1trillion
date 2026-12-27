import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_market_evidence as collector
import market_scenario_review as review
import publish_market_research as publisher


def forecast():
    return dict(target={"sessionDate": "2026-12-24"}, evaluationBucket="preopen",
                forecastId="example", issuedAt="2026-12-24T08:00:00+09:00", contentHash="sealed",
                reference={"price": 100}, closeEnvelopeCoverage=.9,
                scenarios={"bull": dict(low=101, high=105, probability=.3),
                           "base": dict(low=99, high=101, probability=.5),
                           "bear": dict(low=95, high=99, probability=.2)},
                pathEnvelope=dict(low=92, high=108))


def sample():
    return {f"2026-11-{i:02d}": dict(high=105, low=95, open=100, close=100+i%2) for i in range(1, 22)}


class ScenarioTest(unittest.TestCase):
    def test_today_excluded_and_missing_session_not_bridged(self):
        d = sample()
        expected = review.prior_ranges(d, "2026-11-22")
        self.assertEqual(len(expected["priorCloses"]), 20)
        d["2026-11-22"] = dict(close=1000)
        self.assertEqual(review.prior_ranges(d, "2026-11-22"), expected)
        del d["2026-11-11"]
        self.assertIsNone(review.prior_ranges(d, "2026-11-22", list(sample())))

    def test_bad_daily_and_opening_quote(self):
        rows = [dict(localDate="20261130", lowPrice=100, openPrice=101, highPrice=102, closePrice=103)]
        self.assertEqual(review.daily_rows(rows, "2026-11-30"), {})
        with self.assertRaises(ValueError):
            review.daily_rows(rows, "2026-12-01")

    def test_shared_boundary_and_tail_and_path(self):
        f = forecast()
        for close in [99, 101]:
            row = review.score(f, dict(low=94, open=98, high=109, close=close), None)
            self.assertEqual((row["opening"], row["actual"]), ("bear", "base"))
            self.assertTrue(row["inBand"])
            self.assertFalse(row["inPath"])
        row = review.score(f, dict(low=100, open=102, high=107, close=106), None)
        self.assertEqual((row["actual"], row["tail"]), ("bull", "above"))
        self.assertFalse(row["inBand"])
        self.assertAlmostEqual(row["brier"], .7**2 + .5**2 + .2**2)

    def test_tie_not_counted_and_minimum_sample(self):
        f = forecast()
        f["scenarios"]["bull"]["probability"] = f["scenarios"]["base"]["probability"] = .4
        row = review.score(f, dict(low=98, open=100, high=101, close=100), None)
        self.assertIsNone(row["top"])
        self.assertEqual(review.summarize([row]*9), {"n": 9})
        self.assertEqual(review.summarize([row]*10)["unique"], 0)

    def test_draft_does_not_mutate_published_probabilities(self):
        p = dict(forecast(), date="2026-12-24", previousSessionDate="2026-12-23",
                 posture={"attack": 30, "wait": 50, "defense": 20})
        old = copy.deepcopy(p)
        data = dict(before=p["date"], benchmark=dict(sigmaPoints=4, last="2026-12-23", priorCloses=[100]*20),
                    transitions={}, challengerVersion=review.MODEL)
        result = review.draft_review(p, {"strategyLevels": []}, data)
        self.assertFalse(result["automaticAdjustment"])
        self.assertEqual(p, old)
        self.assertTrue(result["checks"])
        candidate = result["trial"]["candidate"]
        self.assertAlmostEqual(sum(candidate.values()), 1)
        self.assertAlmostEqual(candidate["bull"]/candidate["bear"], 1.5)
        data["before"] = "2026-12-25"
        self.assertEqual(review.draft_review(p, {}, data)["status"], "unavailable")

    def test_open_weights_are_required_and_smoothed(self):
        rows = [dict(opening=k, actual=k) for k in review.NAMES for _ in range(10)]
        table = review.opening_transitions(rows)
        weights = dict(bull=.5, base=.3, bear=.2)
        self.assertIsNone(review.opening_model(None, table))
        self.assertIsNone(review.opening_model(weights, review.opening_transitions(rows[:-1])))
        with self.assertRaises(ValueError):
            review.opening_model(dict(weights, base=.1), table)
        alt = review.opening_model(weights, table)
        self.assertAlmostEqual(sum(alt.values()), 1)
        self.assertAlmostEqual(alt["bull"], 6/13)

    def test_shadow_is_private_and_late_writes_do_not_qualify(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(publisher, "ROOT", Path(temp)):
            root = Path(temp)
            p = publisher.Publisher.__new__(publisher.Publisher)
            f = forecast()
            p.dir = Path("research/evidence/2026-12-24")
            p.p = dict(f, date="2026-12-24", previousSessionDate="2026-12-23",
                       posture=dict(attack=30, wait=50, defense=20),
                       researchIndicatorsPath=(p.dir/"collections/abc/research-indicators.json").as_posix())
            data = dict(before=p.p["date"], benchmark=dict(sigmaPoints=4, last="2026-12-23",
                        priorCloses=[100]*20), transitions={}, challengerVersion=review.MODEL)
            publisher.dump(p.dir/"collections/abc/scenario-review.json", data)
            with patch.object(publisher, "now", return_value="2026-12-24T08:01:00+09:00"):
                p.review_scenarios(f, {"strategyLevels": []})
                with self.assertRaises(FileExistsError):
                    p.review_scenarios(f, {"strategyLevels": []})
            self.assertEqual(publisher.public_files([(p.dir/"review/example.json").as_posix()]), [])
            row = dict(day=p.p["date"], actual="bull")
            sent = {"occurredAt": "2026-12-24T08:01:01+09:00"}
            self.assertIsNotNone(review.forward_score(root, f, sent, row))
            self.assertIsNone(review.forward_score(root, dict(f, contentHash="other"), sent, row))
            self.assertIsNone(review.forward_score(root, f, {"occurredAt": f["issuedAt"]}, row))

    def test_invalid_provider_does_not_stop_collection(self):
        with tempfile.TemporaryDirectory() as temp:
            result = collector.review_before_writing(Path(temp), "2026-12-28")
            self.assertEqual(result["status"], "unavailable")

    def test_cache_reuses_only_closed_kodex_days(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            day = root / "2026-12-28/collections/080000"
            day.mkdir(parents=True)
            cache = root / "2026-12-24/review/closed-days.json"
            cache.parent.mkdir(parents=True)
            cache.write_text(json.dumps({"KODEX": [{}] * 100}))
            with patch.object(collector, "fetch_one") as fetch:
                collector.collect_level_history(day)
                fetch.assert_not_called()
            bar = dict(localTradedAt="2026-12-24", openPrice="1,000", closePrice="1,020",
                       highPrice="1,030", lowPrice="980")
            (day/"122630.json").write_text(json.dumps(dict(status="collected",
                url="https://m.stock.naver.com/api/stock/122630/price?pageSize=10&page=1",
                data=[dict(localTradedAt="2026-12-28"), bar])))
            (day/"KOSPI-history.json").write_text(json.dumps(dict(status="collected",
                data=dict(code="KOSPI", priceInfos=[bar]))))
            _, kodex = review.sources(day, "2026-12-28")
            self.assertEqual(list(kodex), ["2026-12-24"])
            self.assertEqual(kodex["2026-12-24"]["close"], 1020)

    def test_bad_first_edition_cannot_be_replaced_by_revision(self):
        f = forecast()
        f["target"]["previousSessionDate"] = "2026-12-23"
        revision = dict(f, forecastId="revision")
        rows = [(f, {"occurredAt": f["issuedAt"]}, {}, ["report_hash"]),
                (revision, {"occurredAt": "2026-12-24T08:15:00+09:00"}, {}, [])]
        dates = ["2026-12-23", "2026-12-24"]
        with patch.object(review, "archive", return_value=reversed(rows)), \
             patch.object(review.ev, "load_trading_session_sequence", return_value=dates), \
             patch.object(review, "review_levels", return_value={}):
            result = review.retrospective(Path("."), "2026-12-28",
                                          {d: dict(close=100) for d in dates}, {})
        self.assertFalse(result["rows"])
        self.assertEqual(result["excluded"]["revision"], ["revision"])

    def test_cache_never_reads_a_future_day(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review.extend_history(root, "2026-11-23", sample(), sample())
            older = {}
            review.extend_history(root, "2026-11-22", older, {})
            self.assertFalse(older)
            review.extend_history(root, "2026-11-24", older, {})
            self.assertEqual(older, sample())
