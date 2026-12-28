"""장전 취재용 종목별 순매수 수량. 거래시장 미지정 참고자료로만 로컬 보관한다."""

import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit


STOCKS = {"005930": "삼성전자", "000660": "SK하이닉스"}
FIELDS = {"foreign": "foreignerPureBuyQuant", "institution": "organPureBuyQuant",
          "individual": "individualPureBuyQuant"}
KST = timezone(timedelta(hours=9))
FILENAME = "investor-flows.json"


def validate_tax_flow_review(day_dir: Path, previous_session: str, draft: str):
    """발행 전 로컬 취재 기록만 확인한다. 날짜나 순매수 부호로 매매 동기를 판정하지 않는다."""
    day = date.fromisoformat(day_dir.name)
    review = Path("review/tax-flow.json")
    current = day_dir / review
    previous = day_dir.parent / date.fromisoformat(previous_session).isoformat() / review
    follow_up = False
    if previous.is_file():
        try:
            prior = json.loads(previous.read_bytes())
            follow_up = isinstance(prior, dict) and prior.get("status") == "event"
        except (OSError, ValueError):
            # 전일 기록을 읽지 못해도 당일 취재를 계속할 수 있다.
            follow_up = True
    # 이 구간은 검토를 빠뜨리지 않기 위한 알림이다. 실제 권리·결제일은 매번 확인한다.
    year_end = (day.month == 12 and day.day >= 15) or (day.month == 1 and day.day <= 10)
    mentioned = re.search(r"배당락|배당\s*기준일|배당소득|대주주|양도소득세|양도세|절세|세금", draft)
    if not current.is_file():
        if not (year_end or mentioned or follow_up):
            return
        raise ValueError(f"{current}에 세금 관련 매도·재매수 검토를 기록하세요 (RESEARCH_SPEC.md §3.E).")
    item = json.loads(current.read_bytes())
    if not isinstance(item, dict) or item.get("sessionDate") != day.isoformat():
        raise ValueError("tax-flow.json 거래일 불일치")
    status = item.get("status")
    if status not in ("event", "clear", "unavailable"):
        raise ValueError("tax-flow.json status는 event, clear, unavailable 중 하나")
    required = ["calendar"]
    if status == "event":
        required.extend(["dividendTax", "largeHolderTax", "flows", "reentry", "countercase"])
        links = item.get("sources")
        if not isinstance(links, list) or not links or not all(
            isinstance(url, str) and urlsplit(url).scheme in ("https", "http") and urlsplit(url).hostname
            for url in links
        ):
            raise ValueError("tax-flow.json sources에 원문 URL 필요")
    if follow_up:
        required.append("followUp")
    for field in required:
        if not isinstance(item.get(field), str) or not item[field].strip():
            raise ValueError(f"tax-flow.json {field} 검토 누락 (RESEARCH_SPEC.md §3.E)")


def _sessions(output, today):
    history = json.loads((output / "KOSPI-history.json").read_bytes())
    data = history["data"]
    if (history["status"] != "collected" or data["code"] != "KOSPI"
            or data["periodType"] != "dayCandle"):
        raise ValueError("코스피 거래일 원천 불일치")
    cutoff = date.fromisoformat(today)
    days = [date.fromisoformat(row["localDate"]) for row in data["priceInfos"]]
    prior = sorted(d for d in days if d < cutoff)
    if len(prior) < 2 or len(prior) != len(set(prior)):
        raise ValueError("거래일 누락 또는 중복")
    return [d.isoformat() for d in prior[-2:]]


def _shares(value):
    if type(value) is int:
        return value
    if not isinstance(value, str) or not re.fullmatch(r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)", value):
        raise ValueError("순매수 주수 형식 오류")
    return int(value.replace(",", ""))


def _change(before, after):
    if after == before:
        return "변동 없음"
    if after == 0:
        return "순매수량 0주"
    side = "순매수" if after > 0 else "순매도"
    if before * after < 0:
        return side + " 전환"
    return side + (" 확대" if abs(after) > abs(before) else " 축소")


def _stock(code, sessions):
    url = f"https://m.stock.naver.com/api/stock/{code}/integration"
    result = {"name": STOCKS[code], "url": url, "status": "unavailable"}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as response:
            payload = json.loads(response.read())
        result["fetchedAt"] = datetime.now(KST).isoformat()
        if payload["itemCode"] != code or payload["stockName"] != STOCKS[code]:
            raise ValueError("종목 불일치")
        rows = []
        for day in sessions:
            row, = [r for r in payload["dealTrendInfos"] if r["bizdate"] == day.replace("-", "")]
            # 네이버 종목별 *PureBuyQuant는 주 단위. 지수 수급 금액·거래량으로 대체하지 않는다.
            if row["itemCode"] != code or row.get("unit", "주") != "주":
                raise ValueError("종목 또는 단위 불일치")
            rows.append({"date": day, **{key: _shares(row[field]) for key, field in FIELDS.items()}})
        changes = {key: _change(rows[0][key], rows[1][key]) for key in FIELDS}
        result.update(status="verified", rows=rows, changes=changes)
    except Exception as exc:
        # 오류 본문에도 원본 시세가 있을 수 있으므로 예외 종류만 남긴다.
        result["reason"] = type(exc).__name__
    return result


def collect_investor_flows(output: Path, today: str) -> dict:
    """초기 수집에만 사용한다. 한 종목의 실패나 파일 오류로 본 발행을 중단하지 않는다."""
    target = output / FILENAME
    summary = {"status": "unavailable", "stocks": {code: "unavailable" for code in STOCKS}}
    data = {"market": "미지정", "unit": "주", "note": "네이버 종목별 순매수 수량 참고자료. KRX 단독 수급으로 해석하지 않음."}
    try:
        sessions = data["sessions"] = _sessions(output, today)
        with ThreadPoolExecutor(max_workers=2) as pool:
            stocks = dict(zip(STOCKS, pool.map(lambda code: _stock(code, sessions), STOCKS)))
        data["stocks"] = stocks
        summary["stocks"] = {code: item["status"] for code, item in stocks.items()}
        count = sum(status == "verified" for status in summary["stocks"].values())
        summary["status"] = ("unavailable", "partial", "verified")[count]
    except Exception as exc:
        data["reason"] = type(exc).__name__
        data["stocks"] = {code: {"status": "unavailable"} for code in STOCKS}
    data["status"] = summary["status"]
    try:
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        return {**summary, "path": FILENAME}
    except OSError:
        return {"status": "unavailable", "reason": "투자자 수급 참고자료 저장 실패"}
