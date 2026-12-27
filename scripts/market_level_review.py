"""Review first pre-open strategy levels, using only closed sessions before a cutoff.

Read the dashboard blob from the commit adding the forecast, never latest.json.
Quotes are used in memory. CLI output is aggregate-only unless --details is set.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import mean, median

if __package__:
    from .krx_session import krx_session_hours
else:
    from krx_session import krx_session_hours


SEOUL = timezone(timedelta(hours=9))
SIDES = {"support": "low", "resistance": "high"}
ASSETS = ("KOSPI", "KODEX")


def _read(path):
    return json.loads(path.read_bytes())


def _timestamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("시각에 시간대가 필요합니다.")
    return stamp.astimezone(SEOUL)


def _first_snapshots(root):
    """Bind the snapshot to the forecast added in the same commit, even after a rebase."""
    git = ["git", "-C", str(root)]
    history = subprocess.check_output(git + [
        "log", "--reverse", "--no-renames", "--diff-filter=AM", "--format=%cI",
        "--raw", "--no-abbrev", "HEAD", "--", "assets/data/market-dashboard-2*.json",
        "research/evaluation/forecasts/2*.json",
    ], text=True)
    seen = set()
    snapshots = []
    for line in history.splitlines():
        if line.startswith(":"):
            meta, filename = line.split("\t", 1)
            if filename.startswith("research/"):
                if meta.endswith(" A") and filename not in seen:
                    forecast_ids.add(Path(filename).stem)
                    seen.add(filename)
            else:
                snapshots.append((filename, created, meta.split()[3], forecast_ids))
        elif line:
            created = _timestamp(line)
            forecast_ids = set()
    # A new contract may overwrite a draft path. Keep exactly the version from that commit.
    first = [s for s in snapshots if s[-1]]
    ids = "".join(blob + "\n" for _, _, blob, _ in first)
    stream = subprocess.check_output(git + ["cat-file", "--batch"], input=ids.encode())
    start = 0
    for path, created, blob, forecast_ids in first:
        sep = stream.index(b"\n", start)
        sha, kind, size = stream[start:sep].split()
        if sha.decode() != blob or kind != b"blob":
            raise ValueError(f"발행 스냅샷 이력 확인 실패 {path}")
        start = sep + 1 + int(size) + 1
        yield created, path, json.loads(stream[sep + 1:start - 1]), forecast_ids


def _verified(ledger, forecast, created, eligible_ids):
    fid = forecast["forecastId"]
    if forecast["visibility"] != "public":
        return False
    if eligible_ids is not None:
        # Caller has already validated the complete release contract.
        return fid in eligible_ids
    issued = _timestamp(forecast["issuedAt"])
    events = []
    for kind in ("pushed", "deploy_verified"):
        path = ledger / "publications" / f"{fid}-{kind}.json"
        if kind == "deploy_verified" and not path.exists():
            path = ledger / "publications" / f"{fid}-deploy-verified.json"
        if not path.exists():
            return False
        event = _read(path)
        if (event.get("forecastId") != fid or event.get("eventType") != kind
                or event.get("contentHash") != forecast["contentHash"]):
            return False
        events.append(event)
    push, deploy = events
    sent, live = (_timestamp(event["occurredAt"]) for event in events)
    return (deploy.get("availabilityStatus") == "available"
            and push.get("commitSha") == deploy.get("commitSha")
            and issued <= sent <= live and created <= sent
            and sent - issued <= timedelta(minutes=5)
            and live - issued <= timedelta(minutes=10)
            and live.date() == issued.date()
            and live.time() < krx_session_hours(issued.date().isoformat()).open)


def _select(root, before, eligible_ids, excluded):
    ledger = root / "research/evaluation"
    forecasts = {}
    for path in (ledger / "forecasts").glob("*.json"):
        item = _read(path)
        if (item["visibility"] == "public" and item["evaluationBucket"] == "preopen"
                and item["target"]["leadSessions"] == 0
                and not (ledger / "invalidations" / path.name).exists()):
            forecasts[_timestamp(item["issuedAt"])] = item
    candidates = {}
    for created, path, snapshot, forecast_ids in _first_snapshots(root):
        issued = _timestamp(snapshot["generatedAt"])
        day = issued.date().isoformat()
        if day >= before:
            excluded["cutoff"] += 1
            continue
        forecast = forecasts.get(issued)
        if (not forecast or forecast["forecastId"] not in forecast_ids
                or forecast["target"]["sessionDate"] != day
                or max(issued, created).time() >= krx_session_hours(day).open
                or created.date() != issued.date() or not snapshot.get("strategyLevels")):
            excluded["noPreopenSnapshot"] += 1
            continue
        verified = _verified(ledger, forecast, created, eligible_ids)
        # Never select a revision based on its results. Prefer the first actual public release.
        rank = (not verified, issued, created, path)
        if day in candidates:
            excluded["duplicate"] += 1
            if candidates[day][0] <= rank:
                continue
        candidates[day] = (rank, forecast["forecastId"], path, verified, snapshot["strategyLevels"])
    return candidates


def _valid(bar):
    return (all(isinstance(bar.get(k), (int, float)) and math.isfinite(bar[k]) and bar[k] > 0
                for k in ("open", "close", "low", "high"))
            and bar["low"] <= min(bar["open"], bar["close"])
            and bar["high"] >= max(bar["open"], bar["close"]))


def _minute_bars(root, asset, day):
    path = root / f"assets/data/{asset.lower()}-intraday/{day}.json"
    if not path.exists():
        return []
    archive = _read(path)
    bars = archive["bars"]
    hours = krx_session_hours(day)
    times = [bar["time"] for bar in bars]
    if (archive["date"] != day or archive["interval"] != "1m" or not bars
            or archive["symbol"] != ("KOSPI" if asset == "KOSPI" else "122630")
            or times != sorted(set(times))
            or times[0] != hours.open.strftime("%H:%M")
            or times[-1] != hours.close.strftime("%H:%M")
            or not all(_valid(bar) for bar in bars)):
        return []
    return bars


def _daily(root, asset, day, provided):
    if provided is not None:
        return provided.get(day), "daily"
    actual = root / f"research/evaluation/actuals/{day}.json"
    if asset == "KOSPI" and actual.exists():
        record = _read(actual)
        if record["sessionDate"] == day and record["marketStatus"] == "CLOSE":
            return record["kospi"], "actual"
    return None, None


def _response(bars, side, level):
    """First contact + 30 clock minutes, never the touch bar or next available quote."""
    direction = 1 if side == "support" else -1
    for bar in bars:
        if direction * (bar[SIDES[side]] - level) <= 0:
            then = datetime.strptime(bar["time"], "%H:%M") + timedelta(minutes=30)
            value = next((b["close"] for b in bars if b["time"] == then.strftime("%H:%M")), None)
            return bar["time"], None if value is None else direction * (value - level) > 0
    return None, None


def evaluate_level(side, level, daily, bars=()):
    """Separate opening gaps from a test approached during the session."""
    direction = 1 if side == "support" else -1
    extreme = daily[SIDES[side]]
    gap = direction * (daily["open"] - level) < 0
    touched = not gap and direction * (extreme - level) <= 0
    defended = direction * (daily["close"] - level) >= 0
    at, reaction = _response(bars, side, level) if touched else (None, None)
    # Positive = projected support/resistance was above the session's actual low/high.
    signed_error = (level - extreme) / extreme
    return {"gap": gap, "touched": touched, "gapReclaimed": gap and defended,
            "held": touched and defended, "broken": touched and not defended,
            "touchAt": at, "response30": reaction, "near": abs(signed_error) <= 0.005,
            "signedErrorPct": signed_error * 100, "errorPct": abs(signed_error) * 100}


def _median_levels(history):
    """One-step forecast from 20 completed close-to-next-extreme ratios."""
    if len(history) < 21 or not all(history[-21:]):
        return {}
    return {side: history[-1]["close"] * median(
        cur[key] / prev["close"] for prev, cur in zip(history[-21:-1], history[-20:])
    ) for side, key in SIDES.items()}


def _stats(rows):
    return {"n": len(rows), "gaps": sum(x["gap"] for x in rows),
            "gapReclaimed": sum(x["gapReclaimed"] for x in rows),
            "touches": sum(x["touched"] for x in rows), "held": sum(x["held"] for x in rows),
            "broken": sum(x["broken"] for x in rows), "near": sum(x["near"] for x in rows),
            "observed30": sum(x["response30"] is not None for x in rows),
            "reactions30": sum(x["response30"] is True for x in rows),
            "biasPct": round(mean(x["signedErrorPct"] for x in rows), 4) if rows else None,
            "maePct": round(mean(x["errorPct"] for x in rows), 4) if rows else None}


def _compare(rows):
    summary = _stats(rows)
    summary["recent"] = _stats(rows[-20:])
    for key in ("baseline", "candidate"):
        pairs = [r for r in rows if key in r]
        summary[key] = _stats([r[key] for r in pairs])
        summary[key]["published"] = _stats(pairs)
        summary[key]["recent"] = _stats([r[key] for r in pairs[-20:]])
        summary[key]["recentPublished"] = _stats(pairs[-20:])
        summary[key]["closer"] = sum(r[key]["errorPct"] < r["errorPct"] for r in pairs)
    return summary


def review_levels(root, before, eligible_ids=None, daily=None, kodex_daily=None):
    """before is exclusive. Supply {ISO date: OHLC} to use final daily prints only."""
    root = Path(root)
    before = date.fromisoformat(before).isoformat()
    excluded = Counter()
    selected = _select(root, before, eligible_ids, excluded)
    calendar = _read(root / "research/evaluation/trading-sessions.json")["sessions"]
    rows, next_levels = [], {}
    for asset, supplied in zip(ASSETS, (daily, kodex_daily)):
        history = []
        for day in sorted(set(calendar)):
            if day >= before:
                break
            actual, source = _daily(root, asset, day, supplied)
            if not actual or not _valid(actual):
                if day in selected:
                    excluded[f"{asset}MissingDaily"] += 1
                history.append(None)
                continue
            previous = history[-1] if history else None
            candidate = _median_levels(history)
            history.append(actual)
            if day not in selected:
                continue
            bars = _minute_bars(root, asset, day)
            _, fid, path, verified, levels = selected[day]
            entry = next((x for x in levels if x["asset"].split()[0] == asset), {})
            for side, key in SIDES.items():
                first = re.fullmatch(r"([\d,]+(?:\.\d+)?)원?", entry.get(side, "").split("/")[0].strip())
                if not first:
                    excluded[f"{asset}MissingLevel"] += 1
                    continue
                level = float(first[1].replace(",", ""))
                item = dict(day=day, asset=asset, side=side, forecastId=fid, snapshot=path,
                            verified=verified, source=source, level=level,
                            **evaluate_level(side, level, actual, bars))
                if previous:
                    item["baseline"] = evaluate_level(side, previous[key], actual, bars)
                if candidate:
                    item["candidate"] = evaluate_level(side, candidate[side], actual, bars)
                rows.append(item)
        next_levels[asset] = _median_levels(history)
    result = {"rows": rows, "excluded": dict(excluded), "nextCandidate": next_levels}
    for cohort in ("verified", "all"):
        result[cohort] = {asset: {side: _compare([
            r for r in rows if r["asset"] == asset and r["side"] == side
            and (cohort == "all" or r["verified"])
        ]) for side in SIDES} for asset in ASSETS}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", default=datetime.now(SEOUL).date().isoformat())
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    review = review_levels(Path(__file__).resolve().parents[1], args.before)
    review["note"] = "KOSPI는 확정 일봉 자료만 평가합니다. KODEX는 review_levels의 kodex_daily 입력이 필요합니다."
    if not args.details:
        review.pop("rows")
    print(json.dumps(review, ensure_ascii=False, indent=2))
