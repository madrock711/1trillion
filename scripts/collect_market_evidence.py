"""날짜 고정 코드 복사 없이 공개 시세를 독립 수집한다. 수집 성공은 발행 성공이 아니다."""
import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import re
import subprocess
from pathlib import Path
import urllib.request

TZ = dt.timezone(dt.timedelta(hours=9))
CHIPS = {"005930": "삼성전자", "000660": "SK하이닉스"}


def kind_quote(raw):
    text = " ".join(re.sub(r"<[^>]+>", " ", raw.decode("utf-8")).split())
    def field(pattern):
        match = re.search(pattern, text)
        if not match:
            raise ValueError("KIND 시세 항목 누락")
        return match[1]
    current = int(field(r"현재가 ([\d,]+)").replace(",", ""))
    previous = int(field(r"전일가 ([\d,]+)").replace(",", ""))
    # Before opening KIND labels the date without a timestamp. Only 전일가 is usable.
    pending = re.search(r"(\d{4}-\d\d-\d\d) 종가 기준", text)
    if pending:
        if (current != previous or not re.search(r"거래량\(주\) 0 시가 0 ", text)
                or not re.search(r"전일대비 0 전일가 ", text)):
            raise ValueError("KIND 장전 상태 불일치")
        return {"preopenDate": pending[1], "previous": previous}
    return {"asOf": field(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) 기준"),
            "current": current, "previous": previous}


def sources(final=False):
    urls = {
        "KOSPI": "https://m.stock.naver.com/api/index/KOSPI/price?pageSize=50&page=1",
        "KOSPI-basic": "https://m.stock.naver.com/api/index/KOSPI/basic",
        "KOSPI-integration": "https://m.stock.naver.com/api/index/KOSPI/integration",
        "KOSPI-history": "https://api.stock.naver.com/chart/domestic/index/KOSPI?periodType=dayCandle",
        "FX": "https://api.stock.naver.com/marketindex/exchange/FX_USDKRW",
        "NXT": "https://stock.naver.com/api/polling/domestic/NXT/stock?itemCodes=005930,000660",
    }
    urls["122630"] = "https://m.stock.naver.com/api/stock/122630/price?pageSize=10&page=1"
    for code in CHIPS:
        urls["KIND-"+code] = f"https://kind.krx.co.kr/common/stockprices.do?isurCd={code[:-1]}&method=searchStockPricesMain"
        urls["KRX-"+code] = f"https://query1.finance.yahoo.com/v8/finance/chart/{code}.KS?range=5d&interval=1d"
    symbols = ("NQ=F", "ES=F", "BZ=F", "CL=F")
    if not final:
        symbols += ("QQQ", "TQQQ", "SOXX", "SMH", "NVDA", "AMD", "MU", "AVGO")
    interval = "5m" if final else "1d"
    for symbol in symbols:
        urls["yahoo-" + symbol.replace("=", "")] = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5d&interval={interval}&includePrePost=true"
    return urls


def fetch_one(item, output):
    key, url = item
    record = {"url": url, "requestedAt": dt.datetime.now(TZ).isoformat()}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as response:
            raw = response.read()
            record.update(httpStatus=response.status, rawHash=hashlib.sha256(raw).hexdigest())
            record["data"] = kind_quote(raw) if key.startswith("KIND-") else json.loads(raw)
        if record["data"] is None or (isinstance(record["data"], dict) and record["data"].get("chart", {}).get("error")):
            raise ValueError("원천이 빈 값 또는 오류 응답을 반환함")
        record["status"] = "collected"
    except Exception as error:
        record.update(status="failed", error=f"{type(error).__name__}: {error}")
    record["fetchedAt"] = dt.datetime.now(TZ).isoformat()
    (output / f"{key}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return key, {k: record[k] for k in ("status", "url", "fetchedAt", "error") if k in record}


def collect(urls, output):
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        rows = dict(pool.map(lambda item: fetch_one(item, output), urls.items()))
    failed = [key for key, value in rows.items() if value["status"] != "collected"]
    manifest = {"finishedAt": dt.datetime.now(TZ).isoformat(), "sources": rows, "failed": failed,
                "next": "실패 출처는 승인된 재시도/대체출처로 보완. 성공 자료는 거래일·시각·시장상태 검증 후 취재 단계 진행."}
    (output / "collection-status.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def collect_level_history(output):
    # Non-critical, private input. Never part of the final quote pass.
    # The ordinary 122630 response already covers the most recent ten sessions.
    today = dt.date.fromisoformat(output.parent.parent.name)
    for age in range(1, 8):
        day = (today - dt.timedelta(days=age)).isoformat()
        previous = output.parent.parent.parent / day / "review/closed-days.json"
        if previous.exists() and len(json.loads(previous.read_bytes())["KODEX"]) >= 100:
            return
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda page: fetch_one((f"KODEX-{page}",
            f"https://m.stock.naver.com/api/stock/122630/price?pageSize=50&page={page}"), output),
            (1, 2, 3)))


def review_before_writing(output, today):
    from market_scenario_review import prepare, save_review
    try:
        review = prepare(Path(__file__).resolve().parents[1], output, today)
        path = save_review(review, output)
        return {"status": "ready" if review["preopen"]["n"] >= 10 else "insufficient",
                "path": path.name, "sample": review["preopen"]["n"],
                "baseFirst": review["brief"].get("baseFirst"),
                "narrowBase": review["brief"].get("narrowBase"),
                "next": "집필 전 brief 확인. 초안은 market_scenario_review.py --package로 점검."}
    except (ValueError, KeyError, IndexError, TypeError, OSError, subprocess.SubprocessError) as exc:
        return {"status": "unavailable", "reason": str(exc)[:240]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--final", action="store_true", help="발행 직전 국내값과 선물 수집")
    mode.add_argument("--indicators-only", action="store_true", help="국내 뉴스심리·경기선행지수만 조회")
    args = parser.parse_args()
    now = dt.datetime.now(TZ)
    output = Path(__file__).resolve().parents[1] / "research/evidence" / now.date().isoformat() / "collections" / now.strftime("%H%M%S-%f")
    output.mkdir(parents=True, exist_ok=False)
    summary = {}
    if args.final:
        manifest = collect(sources(final=True), output)
    else:
        from market_research_indicators import FILENAME, collect_indicators
        from market_investor_flows import collect_investor_flows

        if args.indicators_only:
            manifest = {"sources": {}, "failed": []}
            indicators = collect_indicators(output)
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                indicator_task = pool.submit(collect_indicators, output)
                level_task = pool.submit(collect_level_history, output)
                manifest = collect(sources(), output)
                flow_task = pool.submit(collect_investor_flows, output, now.date().isoformat())
                indicators = indicator_task.result()
                try:
                    level_task.result()
                except (KeyError, ValueError, OSError) as error:
                    summary["levelHistoryWarning"] = str(error)[:200]
                summary["investorFlows"] = flow_task.result()
            from market_chip_quotes import krx_close
            ev = {key: json.loads((output / (key + ".json")).read_bytes())
                  for key in manifest["sources"] if key.startswith(("KIND-", "KRX-", "KOSPI-history"))}
            summary["krxCloses"] = {}
            for code in CHIPS:
                try:
                    today = now.date().isoformat()
                    previous = max(dt.date.fromisoformat(row["localDate"]).isoformat()
                                   for row in ev["KOSPI-history"]["data"]["priceInfos"]
                                   if row["localDate"] < today.replace("-", ""))
                    quote = krx_close(ev, code, previous, today)
                    summary["krxCloses"][code] = {"status": "verified", "row": quote}
                except (KeyError, IndexError, TypeError, ValueError, OverflowError) as error:
                    summary["krxCloses"][code] = {"status": "unavailable", "error": str(error)}
            summary["scenarioReview"] = review_before_writing(output, now.date().isoformat())
        manifest["finishedAt"] = dt.datetime.now(TZ).isoformat()
        summary["researchIndicators"] = {
            "path": FILENAME,
            **{key: indicators[key]["status"] for key in ("nsi", "leading")},
        }
        (output / "collection-status.json").write_text(
            json.dumps({**manifest, **summary}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(json.dumps({
        "output": str(output),
        "collected": len(manifest["sources"]) - len(manifest["failed"]),
        "failed": manifest["failed"],
        **summary,
    }, ensure_ascii=False))
    return 1 if manifest["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
