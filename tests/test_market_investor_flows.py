import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import market_investor_flows as flows


def fixture(code):
    def row(day, foreign):
        return {"itemCode": code, "bizdate": day, "foreignerPureBuyQuant": foreign,
                "organPureBuyQuant": 0, "individualPureBuyQuant": "+8,888",
                "closePrice": "ignored", "individualPureBuyAmount": "ignored"}

    return {"itemCode": code, "stockName": flows.STOCKS[code],
            "dealTrendInfos": [row("20261229", "ignored"), row("20261228", "+100" if code == "005930" else "-100"),
                               row("20261224", "-1,234")]}


class InvestorFlowsTests(unittest.TestCase):
    def setUp(self):
        base = ROOT / ".tmp-market-tests"
        base.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name)
        self.history = self.output / "KOSPI-history.json"
        self.history.write_text(json.dumps({"status": "collected", "data": {
            "code": "KOSPI", "periodType": "dayCandle",
            "priceInfos": [{"localDate": day} for day in ["20261228", "20261229", "20261224"]]
        }}), encoding="utf8")

    def collect(self, change=lambda data: None):
        def fetch(req, timeout):
            code = req.full_url.split("/")[-2]
            data = fixture(code)
            if code == "005930":
                change(data)
            return io.BytesIO(json.dumps(data).encode())

        with patch.object(flows.urllib.request, "urlopen", side_effect=fetch):
            summary = flows.collect_investor_flows(self.output, "2026-12-29")
        return summary, json.loads((self.output / summary["path"]).read_bytes())

    def test_previous_sessions_only_and_unit(self):
        summary, data = self.collect()
        self.assertEqual(summary["status"], "verified")
        self.assertEqual(data["sessions"], ["2026-12-24", "2026-12-28"])
        self.assertEqual((data["market"], data["unit"]), ("미지정", "주"))
        samsung, sk = (data["stocks"][k] for k in ("005930", "000660"))
        self.assertEqual(samsung["rows"][0], {"date": "2026-12-24", "foreign": -1234,
                                              "institution": 0, "individual": 8888})
        self.assertEqual(samsung["changes"]["foreign"], "순매수 전환")
        self.assertEqual(sk["changes"]["foreign"], "순매도 축소")
        self.assertEqual(flows._change(100, -80), "순매도 전환")
        self.assertNotIn("ignored", json.dumps(data))
        self.assertEqual({p.name for p in self.output.iterdir()}, {"KOSPI-history.json", "investor-flows.json"})

    def test_partial_on_failure_wrong_symbol_unit_bad_number_and_missing_session(self):
        def offline(data):
            raise TimeoutError("ignored")

        for change in [offline, lambda x: x.update(itemCode="000660"),
                       lambda x: x["dealTrendInfos"].pop(),
                       lambda x: x["dealTrendInfos"].append(x["dealTrendInfos"][1]),
                       lambda x: x["dealTrendInfos"][1].update(unit="억원"),
                       lambda x: x["dealTrendInfos"][1].update(itemCode="000660"),
                       lambda x: x["dealTrendInfos"][1].pop("individualPureBuyQuant")]:
            with self.subTest(change=change):
                summary, data = self.collect(change)
                self.assertEqual(summary["status"], "partial")
                self.assertEqual(summary["stocks"], {"005930": "unavailable", "000660": "verified"})
                self.assertNotIn("rows", data["stocks"]["005930"])
                self.assertIn("rows", data["stocks"]["000660"])
                self.assertNotIn("ignored", json.dumps(data))
        for bad in (None, "1,0", 1.5, True, "12억", "-", "1.0"):
            with self.assertRaises(ValueError):
                flows._shares(bad)

    def test_no_calendar_or_output_is_nonfatal(self):
        self.history.write_text("{}", encoding="utf8")
        with patch.object(flows.urllib.request, "urlopen") as fetch:
            summary = flows.collect_investor_flows(self.output, "2026-12-29")
            self.assertEqual(summary["status"], "unavailable")
            summary = flows.collect_investor_flows(self.output / "missing", "2026-12-29")
            self.assertEqual(summary["status"], "unavailable")
            self.assertNotIn("path", summary)
            fetch.assert_not_called()


    def test_event_and_next_session_across_holiday(self):
        day = self.output / "2026-12-30"
        previous = "2026-12-29"
        with self.assertRaisesRegex(ValueError, "검토"):
            flows.validate_tax_flow_review(day, previous, "시장 수급")
        review = day / "review/tax-flow.json"
        review.parent.mkdir(parents=True)
        event = dict(sessionDate=day.name, status="event", calendar="결제 일정", flows="순매도",
                     dividendTax="배당 대상", largeHolderTax="보유액", reentry="순매수 전환",
                     countercase="매도 지속", sources=["https://kind.krx.co.kr/"])
        for key in ["dividendTax", "largeHolderTax", "reentry", "flows", "countercase", "sources"]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                review.write_text(json.dumps({**event, key: ""}))
                flows.validate_tax_flow_review(day, previous, "배당락")
        review.write_text(json.dumps(event))
        flows.validate_tax_flow_review(day, previous, "배당락")
        next_day = self.output / "2027-01-04"
        follow = next_day / "review/tax-flow.json"
        follow.parent.mkdir(parents=True)
        for status in ("clear", "unavailable"):
            item = dict(sessionDate=next_day.name, status=status, calendar="판정 사유")
            follow.write_text(json.dumps(item))
            with self.assertRaisesRegex(ValueError, "followUp"):
                flows.validate_tax_flow_review(next_day, day.name, "")
            follow.write_text(json.dumps({**item, "followUp": "종목별 자료 부족으로 판정 보류"}))
            flows.validate_tax_flow_review(next_day, day.name, "")

    def test_offseason_review_does_not_reuse_old_day_or_force_public_copy(self):
        day = self.output / "2027-03-03"
        prev = "2027-03-02"
        flows.validate_tax_flow_review(day, prev, "미국 실적")
        with self.assertRaisesRegex(ValueError, "검토"):
            flows.validate_tax_flow_review(day, prev, "결산 배당 기준일")
        review = day / "review/tax-flow.json"
        review.parent.mkdir(parents=True)
        review.write_text(json.dumps(dict(sessionDate=prev, status="clear", calendar="해당 없음")))
        with self.assertRaisesRegex(ValueError, "거래일"):
            flows.validate_tax_flow_review(day, prev, "배당락")
        review.write_text(json.dumps(dict(sessionDate=day.name, status="clear", calendar="미국 기업만 해당")))
        flows.validate_tax_flow_review(day, prev, "미국 기업 배당락")


if __name__ == "__main__":
    unittest.main()
