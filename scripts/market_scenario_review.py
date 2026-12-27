"""Point-in-time pre-open review. Read-only ledger; derived files stay in research/evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from statistics import mean, stdev

if __package__:
    from . import evaluate_market_research as ev
    from .market_level_review import review_levels
else:
    import evaluate_market_research as ev
    from market_level_review import review_levels

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("bull", "base", "bear")
WINDOW = 20
MODEL = "width-volatility-v1"


def read(path):
    return json.loads(path.read_bytes())


def daily_rows(records, before):
    """The opening quote for today can already be present. Never use it."""
    result = {}
    for row in records:
        day = date.fromisoformat(row.get("localDate") or row["localTradedAt"]).isoformat()
        if day >= before:
            continue
        bar = {k: float(str(row[k + "Price"]).replace(",", ""))
               for k in ("open", "high", "low", "close")}
        if (not all(math.isfinite(x) and x > 0 for x in bar.values())
                or not bar["low"] <= min(bar["open"], bar["close"])
                or not bar["high"] >= max(bar["open"], bar["close"])
                or result.get(day, bar) != bar):
            raise ValueError(f"{day} 일봉 누락·충돌")
        result[day] = bar
    return dict(sorted(result.items()))


def sources(collection, before, kodex_dir=None):
    raw = read(collection / "KOSPI-history.json")
    if raw["status"] != "collected" or raw["data"]["code"] != "KOSPI":
        raise ValueError("KOSPI 일봉 확인 필요")
    daily = daily_rows(raw["data"]["priceInfos"], before)
    if not daily:
        raise ValueError("확정 일봉 없음")
    kodex = []
    files = sorted((kodex_dir or collection).glob("KODEX-[0-9]*.json"))
    if not files and (collection / "122630.json").exists():
        files.append(collection / "122630.json")
    for p in files:
        block = read(p)
        if block["status"] == "collected" and "/stock/122630/price?" in block["url"]:
            kodex.extend(block["data"])
    return daily, daily_rows(kodex, before)


def extend_history(root, before, daily, kodex):
    """Keep old observations when the provider's rolling window advances.

    Only use an earlier morning's completed days. Cache is local and never staged.
    """
    base = root / "research/evidence"
    for file in sorted(base.glob("????-??-??/review/closed-days.json"), reverse=True):
        day = file.parent.parent.name
        if day >= before:
            continue
        cached = read(file)
        for name, bars in (("KOSPI", daily), ("KODEX", kodex)):
            for d, values in daily_rows(cached[name], day).items():
                bars.setdefault(d, values)
        break
    # Only the first collection of each day writes this local cache.
    target = base / before / "review/closed-days.json"
    if not target.exists() and kodex and max(kodex) == max(daily):
        target.parent.mkdir(exist_ok=True, parents=True)
        def encode(bars):
            return [dict(localDate=d, **{k + "Price": v for k, v in bar.items()})
                    for d, bar in sorted(bars.items()) if d < before]
        target.write_text(json.dumps({"KOSPI": encode(daily), "KODEX": encode(kodex)}), encoding="utf8")


def first_versions(root):
    """Match first additions, not today's report or old unreachable Git objects."""
    git = ["git", "-C", str(root)]
    log = subprocess.check_output(git + [
        "log", "--reverse", "--no-renames", "--diff-filter=A", "--format=@%H %cI",
        "--name-only", "HEAD", "--", "research/evaluation/forecasts/*.json",
    ], text=True, encoding="utf8")
    first = {}
    for line in log.splitlines():
        if line.startswith("@"):
            sha, stamp = line[1:].split()
        elif line:
            first.setdefault(line, (sha, stamp))
    return first


def blobs(root, specs):
    if not specs:
        return {}
    stream = subprocess.check_output(["git", "-C", str(root), "cat-file", "--batch"],
                                     input=("\n".join(specs) + "\n").encode())
    offset, result = 0, {}
    for spec in specs:
        end = stream.index(b"\n", offset)
        header = stream[offset:end].split()
        offset = end + 1
        if header[-1] == b"missing":
            continue
        size = int(header[-1])
        result[spec] = stream[offset:offset + size]
        offset += size + 1
    return result


def archive(root, before):
    ledger = root / "research/evaluation"
    events = defaultdict(dict)
    for p in (ledger / "publications").glob("*.json"):
        row = read(p)
        key = row.get("eventType", row.get("event"))
        if key in events[row["forecastId"]]:
            raise ValueError(f"중복 발행 기록 {p.name}")
        events[row["forecastId"]][key] = (p, row)
    first = first_versions(root)
    items, specs = [], []
    for p in sorted((ledger / "forecasts").glob("*.json")):
        f = read(p)
        if f["visibility"] != "public" or f["target"]["sessionDate"] >= before:
            continue
        path = p.relative_to(root).as_posix()
        sha, created = first.get(path, ("", ""))
        if sha:
            specs.extend([f"{sha}:{path}", f"{sha}:{f['reportPath']}"])
        items.append((p, f, sha, created, path))
    objects = blobs(root, specs)
    sessions = ev.load_trading_session_sequence(ledger / "trading-sessions.json")
    for p, f, sha, created, path in items:
        fid = f["forecastId"]
        reasons = []
        push, live = events[fid].get("pushed"), events[fid].get("deploy_verified")
        if (ledger / "invalidations" / p.name).exists():
            reasons.append("invalidated")
        if not push or not live:
            reasons.append("publication_missing")
        try:
            parsed = ev.validate_forecast(f, p, root)
            ev.validate_forecast_session_sequence([parsed], sessions)
            if push and live:
                a, b = [ev.validate_publication_event(x, loc, parsed) for loc, x in (push, live)]
                if a["commitSha"] != b["commitSha"] or a["occurredAtParsed"] > b["occurredAtParsed"]:
                    reasons.append("event_mismatch")
                # Git history through 2026-12-24 was rewritten to remove raw quotes.
                # Compare both sealed contents at first addition, retaining the old events.
                if sha and (datetime.fromisoformat(created) > a["occurredAtParsed"]
                            or (f["target"]["sessionDate"] > "2026-12-24" and sha != a["commitSha"])):
                    reasons.append("commit_mismatch")
        except (ValueError, KeyError, TypeError) as exc:
            reasons.append(str(exc).split(": ")[-1][:140])
        if p.stem != fid or not sha or json.loads(objects.get(f"{sha}:{path}", b"null")) != f:
            reasons.append("changed_contract")
        report = objects.get(f"{sha}:{f['reportPath']}")
        if not report or hashlib.sha256(report).hexdigest() != f["reportSha256"]:
            reasons.append("report_hash")
        yield f, push[1] if push else {}, live[1] if live else {}, reasons


def brier(probs, actual):
    return sum((probs[k] - (k == actual)) ** 2 for k in NAMES)


def width_check(scenarios, history):
    """Shadow only. Keep the researcher's directional odds and stress the base mass."""
    p = scenarios["base"]["probability"]
    if not history or not history["sigmaPoints"] or p == 1:
        return None
    width = (scenarios["base"]["high"] - scenarios["base"]["low"]) / history["sigmaPoints"]
    # Centering the normal at the middle of the band gives its maximum mass for this sigma.
    normal = math.erf(width / (2 * math.sqrt(2)))
    base = (p + normal) / 2
    trial = {k: (base if k == "base" else scenarios[k]["probability"] * (1 - base) / (1 - p))
             for k in NAMES}
    return dict(widthSigma=width, normalMass=normal, candidate=trial)


def prior_ranges(daily, day, sessions=None):
    """Two-sided 90% reference bands from the previous 20 sessions only."""
    dates = sorted(d for d in (sessions if sessions is not None else daily) if d < day)[-WINDOW-1:]
    if len(dates) != WINDOW + 1 or not all(d in daily for d in dates):
        return None
    prior = [daily[d] for d in dates]
    ref = prior[-1]["close"]
    returns, excursions = [], []
    for prev, cur in zip(prior, prior[1:]):
        returns.append(cur["close"] / prev["close"] - 1)
        excursions.append(max(abs(cur[k] / prev["close"] - 1) for k in ("high", "low")))
    def band(values):
        radius = sorted(values)[math.ceil(.9 * (WINDOW + 1)) - 1]
        return [round(ref * (1 - radius), 2), round(ref * (1 + radius), 2)]
    return {"close90": band(list(map(abs, returns))), "path90": band(excursions),
            "sigmaPoints": ref * stdev(returns), "last": dates[-1],
            "priorCloses": [round(ref * (1 + v), 2) for v in returns]}


def score(f, bar, history):
    s = ev.validate_scenarios(f["scenarios"])
    p = {k: s[k]["probability"] for k in NAMES}
    top = [k for k in NAMES if p[k] == max(p.values())]
    close = bar["close"]
    label = ev.classify_close(close, s)
    low, high = s["bear"]["low"], s["bull"]["high"]
    path = f["pathEnvelope"]
    ref = f["reference"]["price"]
    hit = low <= close <= high
    row = dict(day=f["target"]["sessionDate"], forecastId=f["forecastId"], probs=p,
               opening=ev.classify_close(bar["open"], s),
               actual=label, top=top[0] if len(top) == 1 else None, inBand=hit,
               inPath=path["low"] <= bar["low"] and bar["high"] <= path["high"],
               tail="below" if close < low else "above" if close > high else None,
               baseCrossedBoth=bar["low"] < s["base"]["low"] and bar["high"] > s["base"]["high"],
               brier=brier(p, label), intervalLoss=ev.interval_score_bps(
                   close, low, high, f["closeEnvelopeCoverage"], ref))
    trial = width_check(s, history)
    if trial:
        row.update(widthSigma=trial["widthSigma"], challenger=brier(trial["candidate"], label))
    if history:
        lo, hi = history["close90"]
        row["benchmarkLoss"] = ev.interval_score_bps(close, lo, hi, .9, ref)
        row["benchmarkCovered"] = lo <= close <= hi
        counts = Counter(ev.classify_close(x, s) for x in history["priorCloses"])
        row["empiricalBrier"] = brier({k: (counts[k] + 1) / (WINDOW + 3) for k in NAMES}, label)
    return row


def comparison(rows):
    if len(rows) < 10:
        return {"n": len(rows)}
    def avg(key):
        return round(mean(r[key] for r in rows), 6)
    stats = dict(n=len(rows), brier=avg("brier"), uniform=round(2 / 3, 6))
    matched = [r for r in rows if "challenger" in r]
    if len(matched) >= 10:
        stats.update(matched=len(matched),
                     matchedBrier=mean(r["brier"] for r in matched),
                     challenger=mean(r["challenger"] for r in matched),
                     better=sum(r["challenger"] < r["brier"] for r in matched))
    return stats


def summarize(rows):
    result = comparison(rows)
    if len(rows) < 10:
        return result
    unique = [r for r in rows if r["top"]]
    paired = [r for r in rows if "benchmarkLoss" in r]
    result.update(
        start=rows[0]["day"], end=rows[-1]["day"], unique=len(unique),
        topClass=sum(r["top"] == r["actual"] for r in unique),
        topRange=sum(r["top"] == r["actual"] and r["inBand"] for r in unique),
        closeCovered=sum(r["inBand"] for r in rows), pathCovered=sum(r["inPath"] for r in rows),
        both=sum(r["baseCrossedBoth"] for r in rows),
        misses={side: [r["day"] for r in rows if r["tail"] == side] for side in ("below", "above")},
        recent=comparison(rows[-20:]), earlier=comparison(rows[:-20]), calibration={})
    for k in NAMES:
        result["calibration"][k] = dict(
            expected=round(mean(r["probs"][k] for r in rows), 5),
            actual=sum(r["actual"] == k for r in rows),
            inRange=sum(r["actual"] == k and r["inBand"] for r in rows),
            mostLikely=sum(r["top"] == k for r in unique),
            hits=sum(r["top"] == k == r["actual"] and r["inBand"] for r in unique))
    if len(paired) >= 10:
        result["paired"] = dict(n=len(paired),
            **{key: round(mean(r[key] for r in paired), 5)
               for key in ("intervalLoss", "benchmarkLoss", "benchmarkCovered", "brier", "empiricalBrier")})
    for key, values in [("narrow", [r for r in rows if r.get("widthSigma", 99) < .75]),
                        ("recent20", rows[-20:])]:
        if len(values) >= 10:
            result[key] = {k: dict(n=len(values), expected=mean(r["probs"][k] for r in values),
                                   actual=sum(r["actual"] == k for r in values)) for k in NAMES}
    return result



def opening_transitions(rows):
    """The open is an outcome, not an input to that morning's prediction."""
    result = {}
    for opening in NAMES:
        counts = Counter(r["actual"] for r in rows if r["opening"] == opening)
        n = sum(counts.values())
        result[opening] = {"n": n}
        if n >= 10:
            result[opening]["counts"] = {k: counts[k] for k in NAMES}
    return result


def opening_model(prior, transitions):
    """Integrate a pre-open distribution, never substitute today's realized opening."""
    if prior is None:
        return None
    if (not isinstance(prior, dict) or set(prior) != set(NAMES)
            or not all(type(p) in (int, float) and 0 <= p <= 1 for p in prior.values())
            or not math.isclose(sum(prior.values()), 1, abs_tol=1e-9)):
        raise ValueError("openingPrior는 강세·기본·약세 시가 확률 합계가 1이어야 합니다.")
    if any("counts" not in transitions[k] for k in NAMES):
        return None
    # One pseudocount per class prevents a few observations from excluding a reversal.
    return {end: sum(prior[k] * (transitions[k]["counts"][end] + 1) / (transitions[k]["n"] + 3)
                     for k in NAMES) for end in NAMES}


def forward_score(root, f, push, row, key="trial"):
    """A retrospective rerun cannot qualify as a pre-push shadow forecast."""
    path = root / "research/evidence" / row["day"] / "review" / (f["forecastId"] + ".json")
    if not path.exists():
        return None
    try:
        trial = read(path)
        when = ev.parse_iso(trial["capturedAt"], "capturedAt")
        if (trial["status"] != "review" or trial["version"] != MODEL
                or trial["forecastId"] != f["forecastId"] or trial["contentHash"] != f["contentHash"]
                or trial["original"] != f["scenarios"]
                or not ev.parse_iso(f["issuedAt"], "issuedAt") <= when <= ev.parse_iso(push["occurredAt"], "push")):
            return None
        candidate = trial[key]["candidate"]
        if (set(candidate) != set(NAMES) or not all(0 <= v <= 1 for v in candidate.values())
                or not math.isclose(sum(candidate.values()), 1)):
            return None
        return brier(candidate, row["actual"])
    except (KeyError, ValueError, TypeError):
        return None


def retrospective(root, before, daily, kodex):
    before = date.fromisoformat(before).isoformat()
    calendar = ev.load_trading_session_sequence(root / "research/evaluation/trading-sessions.json")
    sessions = sorted(set(calendar) | {d for d in daily if d < calendar[0]})
    public = list(archive(root, before))
    def order(item):
        f, push, _, _ = item
        return (f["target"]["sessionDate"], ev.parse_iso(
            push.get("occurredAt") or f["issuedAt"], "occurredAt"))
    rows, excluded, seen, buckets = [], {}, set(), Counter()
    forward = {"trial": [], "openingTrial": []}
    for f, push, live, reasons in sorted(public, key=order):
        day = f["target"]["sessionDate"]
        fid = f["forecastId"]
        key = (day, f["evaluationBucket"])
        if key in seen:
            reasons.append("revision")
        # Incomplete first public events must not permit replacement by a later winner.
        if push or live:
            seen.add(key)
        if day not in daily:
            reasons.append("no_daily")
        prev = f["target"]["previousSessionDate"]
        if f["evaluationBucket"] == "preopen" and day in daily:
            prior = max((d for d in daily if d < day), default=None)
            if not prior or prev != prior or abs(daily[prev]["close"] - f["reference"]["price"]) > .005:
                reasons.append("reference")
        if reasons:
            excluded[fid] = reasons
            continue
        buckets[key[1]] += 1
        if key[1] == "preopen":
            row = score(f, daily[day], prior_ranges(daily, day, sessions))
            rows.append(row)
            for model, sample in forward.items():
                trial = forward_score(root, f, push, row, model)
                if trial is not None:
                    sample.append(dict(row, challenger=trial))
    levels = review_levels(root, before, {r["forecastId"] for r in rows}, daily, kodex)
    articles = {p.stem[7:] for p in (root / "articles").glob("market-????-??-??.html")
                if p.stem[7:] < before}
    reference = prior_ranges(daily, before, sessions)
    if reference and reference["last"] != max(daily):
        reference = None
    return dict(before=before, dailyArticles=len(articles), publicContracts=len(public),
                withoutPublicContract=sorted(articles - {f["target"]["sessionDate"] for f, *_ in public}),
                verifiedByBucket=dict(buckets), excluded=excluded, rows=rows,
                preopen=summarize(rows), levels=levels, challengerVersion=MODEL,
                benchmark=reference, transitions=opening_transitions(rows),
                forward={model: comparison(sample) for model, sample in forward.items()})


def research_brief(review):
    """Internal questions for the analyst before assigning today's probabilities."""
    p = review["preopen"]
    brief = {"sample": p["n"], "levels": {}, "questions": [], "forward": review["forward"],
             "openingToClose": review["transitions"]}
    if p["n"] < 10:
        brief["questions"].append("배포 검증 표본이 부족해 과거 적중률 해석을 보류한다.")
        return brief
    recent = p["recent20"]
    brief["classRates"] = {k: {"published": v["expected"], "actual": v["actual"] / p["n"],
                              "recentPublished": recent[k]["expected"],
                              "recentActual": recent[k]["actual"] / recent[k]["n"]}
                           for k, v in p["calibration"].items()}
    brief["baseFirst"] = [p["calibration"]["base"]["mostLikely"], p["unique"]]
    brief["narrowBase"] = p.get("narrow", {}).get("base")
    brief["questions"].extend([
        "기본 50%를 먼저 정하지 않는다. 강세·약세 각각의 새 재료, 반영된 부분, 반증 조건을 먼저 분리한다.",
        "상하단을 벗어난 날까지 포함해 방향 확률을 정하고 예상 종가 범위와 장중 예상 범위를 별도로 점검한다."])
    for asset, sides in review["levels"]["verified"].items():
        brief["levels"][asset] = {}
        for side, stats in sides.items():
            if stats["n"] < 10:
                continue
            bias, recent_bias = stats["biasPct"], stats["recent"]["biasPct"]
            brief["levels"][asset][side] = {
                "tests": stats["touches"], "held": stats["held"], "gaps": stats["gaps"],
                "n": stats["n"], "biasPct": bias, "recentBiasPct": recent_bias,
                "reversal": bias * recent_bias < 0,
                "medianCandidate": review["levels"]["nextCandidate"].get(asset, {}).get(side)}
    brief["questions"].append("고저점 오차의 부호가 최근 뒤집힌 선은 일괄 보정하지 않는다. 갭으로 건너뛴 경우와 장중 접근을 구분한다.")
    if review["benchmark"]:
        brief["volatility"] = {k: v for k, v in review["benchmark"].items() if k != "priorCloses"}
    return brief


def draft_review(package, dashboard, review):
    """Only consume data available before this session. Never mutate a forecast."""
    day = package["date"]
    ref = review.get("benchmark")
    if (review["before"] != day or not ref or ref["last"] != package["previousSessionDate"]
            or review.get("challengerVersion") != MODEL):
        return {"status": "unavailable", "reason": "동일 기준일·직전 거래일의 연속 표본 없음"}
    scenarios = ev.validate_scenarios(package["scenarios"])
    trial = width_check(scenarios, ref)
    checks = []
    opening = package.get("openingPrior")
    alternative = opening_model(opening, review["transitions"])
    if not opening:
        checks.append("시가 범위별 근거가 없으므로 시가→종가 후보는 보류한다.")
    elif not alternative:
        checks.append("시가별 표본이 부족해 종가 조건부 확률을 계산하지 않는다.")
    if trial and trial["widthSigma"] < .75:
        checks.append("기본 구간이 최근 종가 변동성의 0.75배 미만이다. 변동성 축소의 독립 근거와 상하단 이탈 위험을 재검토한다.")
    if trial and scenarios["base"]["probability"] - trial["normalMass"] > .1:
        checks.append("기본 확률이 같은 변동성의 중심 정규분포 참고값보다 10%p 이상 높다. 범위를 늘리기 전에 기본 확률의 근거를 다시 확인한다.")
    if [round(scenarios[k]["probability"] * 100, 5) for k in NAMES] == [
            package["posture"][k] for k in ("attack", "wait", "defense")]:
        checks.append("시나리오와 대응 점수가 같다. 발생 빈도와 손실 위험을 독립적으로 산출했는지 확인한다.")
    counts = Counter(ev.classify_close(x, scenarios) for x in ref["priorCloses"])
    path = package["pathEnvelope"]
    if path["low"] > scenarios["bear"]["low"] or path["high"] < scenarios["bull"]["high"]:
        checks.append("예상 장중 범위가 종가 예상 범위를 포함하지 않는다. 경로 위험을 점검한다.")
    levels = {}
    for item in dashboard["strategyLevels"]:
        asset = item["asset"].split()[0]
        latest = review["levels"]["nextCandidate"].get(asset, {})
        levels[asset] = {k: {"draft": item[k], "benchmark": latest.get(k)}
                         for k in ("support", "resistance")}
    return {"status": "review", "version": MODEL, "date": day, "trial": trial,
            "openingTrial": {"prior": opening, "candidate": alternative} if alternative else None,
            "prior20Counts": {k: counts[k] for k in NAMES}, "levels": levels, "checks": checks,
            "original": scenarios, "automaticAdjustment": False}


def prepare(root, collection, before, kodex_dir=None):
    daily, kodex = sources(collection, before, kodex_dir)
    extend_history(root, before, daily, kodex)
    result = retrospective(root, before, daily, kodex)
    result["brief"] = research_brief(result)
    return result


def save_review(result, directory):
    # No package file list and no public dashboard data here.
    path = directory / "scenario-review.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection", required=True, type=Path)
    parser.add_argument("--before", required=True)
    parser.add_argument("--kodex-dir", type=Path)
    parser.add_argument("--package", type=Path, help="장전 초안 점검 전용. 발행하지 않음")
    args = parser.parse_args()
    before = date.fromisoformat(args.before).isoformat()
    result = prepare(ROOT, args.collection, before, args.kodex_dir)
    output = save_review(result, ROOT / "research/evidence" / before / "review")
    if args.package:
        package = read(args.package)
        print(json.dumps(draft_review(package, read(ROOT / package["dashboardPath"]), result),
                         ensure_ascii=False, indent=2))
    else:
        print(json.dumps({"output": str(output), **result["brief"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
