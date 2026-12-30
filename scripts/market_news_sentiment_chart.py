"""Render daily levels and aligned weekly changes and correlations."""

import datetime as dt
import html
import io
import math
import re
import statistics
import textwrap

from PIL import Image, ImageDraw

from market_research_indicators import (BOK_PAGE, SOURCE_URL, MARKET_INDEXES, TZ,
                                        market_history_url, month_before, observations, rolling_nsi)
from update_yield_spreads import load_font


WIDTH, HEIGHT = 900, 476
PANEL_START = '<!-- market-news-sentiment:start -->'
PANEL_END = '<!-- market-news-sentiment:end -->'
WEEK = dt.timedelta(days=7)
CORRELATION_WEEKS = 12
STYLES = {
    'nsi': ('뉴스심리', '#2458C6'),
    'nasdaq': ('나스닥 종합', '#B64C17'),
    'kospi': ('코스피', '#087E69'),
}
CORRELATION_PAIRS = (
    ('nsi', 'nasdaq', '뉴스심리·나스닥', '#B64C17'),
    ('nsi', 'kospi', '뉴스심리·코스피', '#087E69'),
    ('nasdaq', 'kospi', '나스닥·코스피', '#6B50A0'),
)


def cycle_comparison(evidence, rows):
    if not {BOK_PAGE, SOURCE_URL}.issubset(row['source'] for row in rows):
        return None
    record = evidence['leading']
    if record.get('tableId') != 'DT_1C8015':
        return None
    try:
        leading = {dt.date.fromisoformat(row['period'] + '-01'): row['value']
                   for row in record['observations'] if math.isfinite(row['value']) and row['value'] > 0}
        if (not leading or len(leading) != len(record['observations'])
                or max(leading).strftime('%Y-%m') != record['period']
                or leading[max(leading)] != record['value']):
            return None
    except (TypeError, KeyError, ValueError):
        return None
    daily = observations(evidence['nsi'])
    monthly = {}
    for day in sorted(daily):
        if day.day != 1:
            continue
        following = month_before(day, -1)
        window = [daily.get(day + dt.timedelta(days=i)) for i in range((following - day).days)]
        if None not in window:
            monthly[day] = statistics.mean(window)
    news = {}
    for day in monthly:
        window = [monthly.get(month_before(day, i)) for i in range(3)]
        if day.year >= 2008 and None not in window:
            news[day] = statistics.mean(window)
    leading = {d: v for d, v in leading.items() if d.year >= 2008}
    # Hold the target months fixed across all lag estimates.
    dates = sorted(d for d in leading if d.year >= 2015
                   and all(month_before(d, lag) in news for lag in range(13)))
    if len(dates) < 36:
        return None
    try:
        scores = [statistics.correlation([news[month_before(d, lag)] for d in dates],
                                         [leading[d] for d in dates]) for lag in range(13)]
    except statistics.StatisticsError:
        return None
    lag = max(range(13), key=scores.__getitem__)
    timing = f'뉴스심리가 {lag}개월 앞설 때' if lag else '같은 달에'
    note = (f'{dates[0]:%Y.%m}~{dates[-1]:%Y.%m} 선행지수 기준 {len(dates)}개월을 비교했습니다. '
            f'같은 달부터 12개월 전까지의 뉴스심리를 대조한 결과 {timing} 상관계수가 가장 높았습니다'
            f'({scores[lag]:.2f}). 과거 두 지수의 관계이며 예측 시차는 달라질 수 있습니다.')
    return news, leading, note


def render_cycle_chart(comparison):
    news, leading, _ = comparison
    image = Image.new('RGB', (1100, 650), 'white')
    draw = ImageDraw.Draw(image)
    left, right, top, bottom = 86, 1014, 106, 570
    red, blue = '#B91C25', '#183FA8'
    font, strong = load_font(24), load_font(27, True)
    draw.text((left, 38), '뉴스심리지수 3개월 이동평균 (왼쪽)', font=strong, fill=red)
    draw.text((right, 38), '선행지수 순환변동치 (오른쪽)', font=strong, fill=blue, anchor='ra')
    def number(day):
        return day.year * 12 + day.month - 1
    start, end = number(min(min(news), min(leading))), number(max(max(news), max(leading)))
    step = (right - left) / (end - start)
    for year in range(start // 12, end // 12 + 1, 2):
        x = left + (year * 12 - start) * step
        draw.text((x, bottom + 20), str(year), font=font, fill='#475569', anchor='mt')
    for i in range(7):
        y = bottom - i * (bottom - top) / 6
        draw.line((left, y, right, y), fill='#E2E8F0', width=2)
    for series, color, axis, offset, anchor, tick, floor in (
            (news, red, left, -12, 'rm', 10, 60), (leading, blue, right, 12, 'lm', 2, 96)):
        low = min(floor, math.floor(min(series.values()) / tick) * tick)
        high = max(floor + (60 if series is news else 10), math.ceil(max(series.values()) / tick) * tick)
        def y_pos(value):
            return bottom - (bottom - top) * (value - low) / (high - low)
        draw.line((axis, top, axis, bottom), fill='#94A3B8', width=2)
        for value in range(low, high + 1, tick):
            draw.text((axis + offset, y_pos(value)), str(value), font=font, fill=color, anchor=anchor)
        points = [(left + (number(day) - start) * step, y_pos(value)) for day, value in sorted(series.items())]
        draw_line(draw, points, color, max_gap=step * 1.1)
    output = io.BytesIO()
    image.save(output, format='PNG')
    return output.getvalue()


def cycle_dates(updated, next_session=None):
    day = dt.date.fromisoformat(updated)
    planned = dt.date.fromisoformat(next_session) if next_session else day + dt.timedelta(days=1)
    if planned <= day:
        raise ValueError('다음 갱신일은 갱신일 이후여야 합니다.')
    # Scheduled weekday briefing, excluding year-end closure and fixed holidays.
    while (planned.weekday() >= 5 or (planned.month, planned.day) in {
            (1, 1), (3, 1), (5, 1), (5, 5), (6, 6), (8, 15), (10, 3), (10, 9), (12, 25)}
            or (planned.month == 12 and planned.day + (3 if planned.weekday() == 4 else 1) > 31)):
        planned += dt.timedelta(days=1)
    return (
        '<p style="display:flex;flex-wrap:wrap;gap:0.25rem 1.5rem;font-size:0.95rem">'
        f'<span>마지막 갱신일 <time datetime="{day}"><strong>{day:%Y.%m.%d}</strong></time></span>'
        f'<span>다음 갱신 예정일 <time datetime="{planned}"><strong>{planned:%Y.%m.%d}</strong></time></span>'
        '</p>'
    )


def cycle_figure(path, comparison, updated, next_session=None):
    news, leading, note = comparison
    return (cycle_dates(updated, next_session) + f'<figure><img src="../{path}" width="1100" height="650" style="width:100%;height:auto" '
            'alt="뉴스심리지수 3개월 이동평균과 경기선행지수 순환변동치 장기 비교">'
            f'<figcaption><p><a href="{BOK_PAGE}">한국은행</a> 뉴스심리 월평균의 3개월 이동평균'
            f'({max(news):%Y.%m} 기준 {news[max(news)]:.2f})과 '
            f'<a href="{SOURCE_URL}">KOSIS</a> 선행지수 순환변동치'
            f'({max(leading):%Y.%m} 기준 {leading[max(leading)]:.1f})입니다.</p>'
            f'<p>{note}</p></figcaption></figure>\n')


def news_sentiment_points(evidence, indicator_rows):
    if not any(row['source'] == BOK_PAGE for row in indicator_rows):
        return {}
    return rolling_nsi(evidence['nsi'])


def market_closes(evidence, index, cutoff):
    history = evidence.get('marketHistory')
    if not isinstance(history, dict):
        return {}
    record = history.get(index)
    if (not isinstance(record, dict) or record.get('status') != 'verified'
            or record.get('symbol') != MARKET_INDEXES[index][0]
            or record.get('sourceUrl') != market_history_url(index)
            or not isinstance(record.get('rawHash'), str)
            or not re.fullmatch(r'[0-9a-f]{64}', record.get('rawHash', ''))):
        return {}
    try:
        fetched = dt.datetime.fromisoformat(record['fetchedAt'])
        if fetched.utcoffset() is None or fetched.astimezone(TZ).date() != cutoff.astimezone(TZ).date() or fetched > cutoff:
            return {}
    except (KeyError, TypeError, ValueError):
        return {}
    # A daily bar is usable only if its session had closed when it was fetched.
    close_time = dt.time(21 if index == 'nasdaq' else 6, 0 if index == 'nasdaq' else 30, tzinfo=dt.timezone.utc)
    return {
        day: value for day, value in observations(record).items()
        if dt.datetime.combine(day, close_time) <= fetched
    }


def weekly_moves(points, *, market=False):
    levels = {}
    if market:
        for day, value in sorted(points.items()):
            levels[day + dt.timedelta(days=6 - day.weekday())] = value
    else:
        levels = {day: value for day, value in points.items() if day.weekday() == 6}
    return {
        day: (value / levels[day - WEEK] - 1) * 100 if market else value - levels[day - WEEK]
        for day, value in levels.items() if day - WEEK in levels
    }


def rolling_weekly_correlations(moves, weeks):
    correlations = {(first, second): {} for first, second, _, _ in CORRELATION_PAIRS}
    for end in weeks:
        window = [end - WEEK * offset for offset in reversed(range(CORRELATION_WEEKS))]
        dates = set(window)
        if not all(dates <= values.keys() for values in moves.values()):
            continue
        for (first, second), values in correlations.items():
            try:
                values[end] = statistics.correlation(
                    [moves[first][date] for date in window],
                    [moves[second][date] for date in window],
                )
            except statistics.StatisticsError:
                continue
    return correlations


def news_market_comparison(evidence, indicator_rows, cutoff, *, verified_kospi_close=None):
    sentiment = news_sentiment_points(evidence, indicator_rows)
    closes = {index: market_closes(evidence, index, cutoff) for index in MARKET_INDEXES}
    supplemented = False
    if verified_kospi_close is not None:
        session, value = verified_kospi_close
        if session < cutoff.astimezone(TZ).date() and math.isfinite(value) and value > 0:
            supplemented = closes['kospi'].get(session) != value
            closes['kospi'][session] = value
    if not sentiment or any(not values for values in closes.values()):
        return None
    end = max(sentiment)
    if any((cutoff.astimezone(TZ).date() - max(values)).days > 7 for values in closes.values()):
        return None
    # Rebase all three series on one date when all three observed levels exist.
    shared = set(sentiment).intersection(*closes.values())
    candidates = [day for day in shared if end - dt.timedelta(days=89) <= day < end]
    if not candidates:
        return None
    base = min(candidates)
    levels = {'nsi': sentiment, **closes}
    lines = {
        index: [(day, 100 * value / values[base]) for day, value in sorted(values.items()) if day >= base]
        for index, values in levels.items()
    }
    # Share actual weekly dates. The daily plot may include a later partial week.
    last_week = end - dt.timedelta(days=(end.weekday() + 1) % 7)
    moves = {'nsi': weekly_moves(sentiment)}
    moves.update({
        index: weekly_moves({day: value for day, value in values.items() if day <= last_week}, market=True)
        for index, values in closes.items()
    })
    weekly_lines = {
        index: {day: value for day, value in values.items() if base <= day <= last_week}
        for index, values in moves.items()
    }
    weeks = sorted({day for values in weekly_lines.values() for day in values})
    if len(weeks) < 2 or any(not values for values in weekly_lines.values()):
        return None
    return {
        'lines': lines, 'base': base, 'end': max(end, *(max(values) for values in closes.values())),
        'latest': {index: (max(values), values[max(values)]) for index, values in levels.items()},
        'weekly_lines': weekly_lines,
        'weekly_correlations': rolling_weekly_correlations(moves, weeks),
        'weeks': weeks,
        'kospi_close_supplemented': supplemented,
    }


def draw_line(draw, points, color, *, max_gap=None, markers=False):
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        if max_gap is None or x2 - x1 <= max_gap:
            draw.line((x1, y1, x2, y2), fill=color, width=4)
    for x, y in points if markers else points[-1:]:
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=color, outline='white', width=1)


def render_news_sentiment_chart(comparison):
    image = Image.new('RGB', (WIDTH, HEIGHT), '#F8FAFC')
    draw = ImageDraw.Draw(image)
    font, title, strong = load_font(26), load_font(32, True), load_font(26, True)
    ink, muted, grid, axis = '#152238', '#43556E', '#D6DFEB', '#8292AA'
    left, right = 82, 846

    draw.text((left, 24), '단기 추이 · 뉴스심리 3개월 이동평균', fill=ink, font=title)
    draw.text((right, 30), f'{comparison["base"]:%m.%d} = 100', fill=muted, font=font, anchor='ra')
    for x, (name, color) in zip((left, 309, 589), STYLES.values()):
        draw.line((x, 93, x + 33, 93), fill=color, width=5)
        draw.text((x + 44, 93), name, fill=ink, font=strong, anchor='lm')

    first, last = comparison['base'], comparison['end']
    days = (last - first).days
    values = [value for line in comparison['lines'].values() for _, value in line]
    step = max(5, 5 * math.ceil((max(values) - min(values)) / 25))
    lower = step * math.floor((min(values) - 1) / step)
    upper = step * math.ceil((max(values) + 1) / step)

    def x_day(day):
        return left + (day - first).days * (right - left) / days

    def y_level(value):
        return 411 - (value - lower) * 291 / (upper - lower)

    for value in range(lower, upper + 1, step):
        y = y_level(value)
        draw.line((left, y, right, y), fill=axis if value == 100 else grid, width=2 if value == 100 else 1)
        draw.text((left - 12, y), str(value), fill=muted, font=font, anchor='rm')
    for offset in [round(days * part / 3) for part in range(4)]:
        day = first + dt.timedelta(days=offset)
        draw.text((x_day(day), 432), f'{day:%m.%d}', fill=muted, font=font, anchor='mt')
    for index, points in comparison['lines'].items():
        draw_line(draw, [(x_day(day), y_level(value)) for day, value in points], STYLES[index][1],
                  max_gap=(right - left) / days * (1.01 if index == 'nsi' else 7.01))

    output = io.BytesIO()
    image.save(output, format='PNG', optimize=True)
    return output.getvalue()


def news_sentiment_figure(chart_path, comparison):
    nsi_date, nsi_value = comparison['latest']['nsi']
    nasdaq_date, nasdaq_close = comparison['latest']['nasdaq']
    kospi_date, kospi_close = comparison['latest']['kospi']
    kospi_daily = (
        ' · <a href="https://finance.naver.com/sise/sise_index_day.naver?code=KOSPI">코스피 전일 종가</a>'
        if comparison['kospi_close_supplemented'] else ''
    )
    return (
        '<figure class="market-news-sentiment-figure" style="margin: 1rem 0 0">\n'
        f'    <img src="../{html.escape(chart_path)}" width="{WIDTH}" height="{HEIGHT}" '
        'style="display: block; width: 100%; height: auto" loading="lazy" decoding="async" '
        'alt="뉴스심리 3개월 이동평균·나스닥 종합·코스피의 최근 약 90일 추이.">\n'
        '    <figcaption>'
        f'<p>세 지표는 {comparison["base"]:%Y.%m.%d} 기준으로 100에서 시작합니다. '
        f'뉴스심리지수 3개월 이동평균은 {nsi_date:%m.%d} <strong>{nsi_value:.2f}</strong>입니다. '
        f'최신 정규장 종가는 나스닥 종합 {nasdaq_date:%m.%d} {nasdaq_close:,.2f}, '
        f'코스피 {kospi_date:%m.%d} {kospi_close:,.2f}입니다.</p>'
        f'<p><a href="{BOK_PAGE}">한국은행</a> · '
        '<a href="https://finance.yahoo.com/quote/%5EIXIC/history/">나스닥 종합 종가</a> · '
        '<a href="https://finance.yahoo.com/quote/%5EKS11/history/">코스피 종가</a>'
        f'{kospi_daily}</p></figcaption>\n'
        '</figure>\n'
    )


def update_news_sentiment_panel(page, figure):
    panel = (
        '\n                <section class="market-dashboard-card" aria-labelledby="market-news-sentiment-title">\n'
        '                    <h3 id="market-news-sentiment-title">뉴스심리 3개월 이동평균과 경기선행지수</h3>\n'
        f'{textwrap.indent(figure, " " * 20)}\n'
        '                </section>'
    ) if figure else ''
    block = f'{PANEL_START}{panel}\n                {PANEL_END}'
    page, count = re.subn(f'{re.escape(PANEL_START)}.*?{re.escape(PANEL_END)}',
                         lambda _: block, page, count=1, flags=re.S)
    if count != 1:
        raise ValueError('뉴스심리지수 차트 영역을 찾을 수 없습니다.')
    return page
