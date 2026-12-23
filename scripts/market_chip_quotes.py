"""삼성전자·SK하이닉스의 정규장 종가와 거래소별 시세 검증."""
import datetime as dt
import html
import re
from decimal import Decimal, ROUND_HALF_UP

from collect_market_evidence import CHIPS, TZ, sources
from krx_session import krx_session_hours


def krx_close(ev, code, previous, date):
    """전 거래일과 그 직전 거래일의 수정 전 종가로 수익률을 계산한다."""
    urls = sources(True)
    def get(key):
        record = ev[key]
        if record['url'] != urls[key] or record['status'] != 'collected':
            raise ValueError(f'{key} 원천 확인 실패')
        return record['data']

    days = sorted({dt.date.fromisoformat(x['localDate']).isoformat()
                   for x in get('KOSPI-history')['priceInfos']
                   if x['localDate'] < date.replace('-', '')})
    if len(days) < 2 or days[-1] != previous:
        raise ValueError('KRX 직전 거래일 불일치')
    result = get('KRX-'+code)['chart']['result'][0]
    meta = result['meta']
    if (meta['symbol'], meta['exchangeName'], meta['currency'], meta['dataGranularity']) != (
            code+'.KS', 'KSC', 'KRW', '1d'):
        raise ValueError('KRX 종목·시장·통화·주기 불일치')
    prices = {}
    for stamp, price in zip(result['timestamp'], result['indicators']['quote'][0]['close'], strict=True):
        day = dt.datetime.fromtimestamp(stamp, TZ).date().isoformat()
        if day not in days[-2:]:
            continue
        if day in prices or not price or price <= 0 or int(price) != price:
            raise ValueError('KRX 종가 오류')
        prices[day] = int(price)
    before, close = prices[days[-2]], prices[previous]
    kind = get('KIND-'+code)
    stamp = dt.datetime.combine(dt.date.fromisoformat(previous), krx_session_hours(previous).close, TZ)
    fetched = dt.datetime.fromisoformat(ev['KIND-'+code]['fetchedAt']).astimezone(TZ)
    if 'preopenDate' in kind:
        matches = (kind['preopenDate'] == date == fetched.date().isoformat()
                   and fetched.time() < krx_session_hours(date).open and kind['previous'] == close)
    else:
        at = dt.datetime.fromisoformat(kind['asOf']).replace(tzinfo=TZ)
        if at < stamp or at > fetched:
            raise ValueError('KIND 시세 시각 불일치')
        if at.date().isoformat() == previous:
            matches = (kind['current'], kind['previous']) == (close, before)
        else:
            matches = at.date().isoformat() == date and kind['previous'] == close
    if not matches:
        raise ValueError('KIND 정규장 종가 불일치')
    pct = (Decimal(close-before)*100/before).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return [CHIPS[code]+' KRX 정규장 종가', f'{close:,}원 ({pct:+.2f}%)', stamp.isoformat()]


def validate_copy(text):
    """종목 시세는 최종조회 표에서만 공급한다."""
    text = html.unescape(text)
    if re.search(r'/api/stock/(?:005930|000660)/price', text):
        raise ValueError('거래시장 미지정 일별 시세 링크 금지')
    plain = re.sub(r'<[^>]*>', '', text)
    for part in re.split(r'(?<!\d)\.|\.(?!\d)|[!?\n]', plain):
        if not re.search(r'삼성\s*전자|(?:SK\s*)?하이닉스|005930|000660|NXT|넥스트레이드', part, re.I):
            continue
        if re.search(r'\d[\d,.]*\s*(?:%|퍼센트|(?:만\s*[\d,]*)?\s*원)', part):
            raise ValueError('종목별 가격·등락률 직접 입력 금지. KRX·NXT 검증 표 {{fastTable}} 사용: '+part[:90])
