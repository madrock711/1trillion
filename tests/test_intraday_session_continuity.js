'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const live = require('../assets/market-live-data.js');

const archiveIndex = [
    { date: '2026-08-06', path: 'kodex-intraday/2026-08-06.json', minuteBars: 391 },
    { date: '2026-08-07', path: 'kodex-intraday/2026-08-07.json', minuteBars: 391 }
];

const preopenIndex = live.ensureCurrentIntradayIndex(
    archiveIndex,
    '2026-08-10',
    'PREOPEN',
    null,
    Date.parse('2026-08-10T08:30:00+09:00')
);
assert.deepStrictEqual(preopenIndex.map((row) => row.date), ['2026-08-06', '2026-08-07', '2026-08-10']);
assert.strictEqual(preopenIndex[2].live, true);
assert.strictEqual(preopenIndex[2].pending, true);
assert.strictEqual(preopenIndex[2].minuteBars, 0, '장전부터 오늘 날짜를 선택할 수 있어야 한다.');
assert.strictEqual(preopenIndex[2].path, '', '장전 항목을 보존 파일로 오인하면 안 된다.');

const closedIndex = live.ensureCurrentIntradayIndex(archiveIndex, '2026-08-10', 'CLOSE', null);
assert.deepStrictEqual(
    closedIndex.map((row) => row.date),
    ['2026-08-06', '2026-08-07', '2026-08-10'],
    '장 마감 뒤 정적 색인이 갱신되기 전에도 당일 거래일을 유지해야 한다.'
);
assert.strictEqual(closedIndex[2].closed, true);
assert.strictEqual(closedIndex[2].pending, true);

const holidayClosedIndex = live.ensureCurrentIntradayIndex(archiveIndex, '2026-08-07', 'CLOSE', null);
assert.deepStrictEqual(
    holidayClosedIndex.map((row) => row.date),
    ['2026-08-06', '2026-08-07'],
    '마지막 확정 거래일과 같은 CLOSE 응답에는 별도 가짜 날짜를 만들면 안 된다.'
);

const firstLiveDay = live.normalizeKodexLiveIntradayDay([
    { localDateTime: '20260810090000', openPrice: 90605, highPrice: 91660, lowPrice: 90480, currentPrice: 90605, accumulatedTradingVolume: 207894 }
], '2026-08-10', 125, 300);
assert.strictEqual(firstLiveDay.bars.length, 1, '09:00 첫 봉 하나도 즉시 표시해야 한다.');
assert.strictEqual(firstLiveDay.bars[0].delta, 0, '첫 봉은 기준 가격이 없어 중립으로 처리해야 한다.');

const openIndex = live.ensureCurrentIntradayIndex(
    archiveIndex,
    '2026-08-10',
    'OPEN',
    firstLiveDay,
    Date.parse('2026-08-10T09:00:30+09:00')
);
assert.strictEqual(openIndex[2].minuteBars, 1);
assert.strictEqual(openIndex[2].pending, false);
const statuslessOpenIndex = live.ensureCurrentIntradayIndex(
    archiveIndex,
    '2026-08-10',
    '',
    firstLiveDay,
    Date.parse('2026-08-10T09:00:35+09:00')
);
assert.strictEqual(
    statuslessOpenIndex[2].date,
    '2026-08-10',
    'KOSPI 상태 응답이 잠깐 빠져도 실제 당일 분봉이 있으면 오늘 거래일을 유지해야 한다.'
);
assert.strictEqual(
    live.preferredIntradayDate(openIndex, '2026-08-07', false),
    '2026-08-10',
    '새로고침 뒤 사용자가 과거일을 고르지 않았다면 오늘 실시간 날짜가 우선이어야 한다.'
);
assert.strictEqual(
    live.preferredIntradayDate(openIndex, '2026-08-07', true),
    '2026-08-07',
    '사용자가 직접 고른 과거 거래일은 새로고침 뒤에도 유지해야 한다.'
);
assert.strictEqual(
    live.preferredIntradayDate(closedIndex, '2026-08-07', false),
    '2026-08-10',
    '장 마감 뒤에도 자동 선택은 유효한 과거 선택값이 아니라 최신 거래일을 따라야 한다.'
);

const rolledRuntimeIndex = live.mergeRuntimeIntradayIndex(
    archiveIndex.concat([{ date: '2026-08-10', path: '', live: true, pending: false }]),
    archiveIndex.concat([{ date: '2026-08-11', path: '', live: true, pending: true }])
);
assert.deepStrictEqual(
    rolledRuntimeIndex.map((row) => row.date),
    ['2026-08-06', '2026-08-07', '2026-08-11'],
    '새 거래일 응답에는 이전 path 없는 live placeholder가 남으면 안 된다.'
);
const postCloseRuntimeIndex = live.mergeRuntimeIntradayIndex(openIndex, closedIndex);
assert.deepStrictEqual(
    postCloseRuntimeIndex.map((row) => row.date),
    ['2026-08-06', '2026-08-07', '2026-08-10'],
    'OPEN에서 CLOSE로 바뀌는 새로고침에도 당일 런타임 거래일이 사라지면 안 된다.'
);
assert.strictEqual(postCloseRuntimeIndex[2].closed, true);
const transientArchiveOnlyIndex = live.mergeRuntimeIntradayIndex(openIndex, archiveIndex);
assert.deepStrictEqual(
    transientArchiveOnlyIndex.map((row) => row.date),
    ['2026-08-06', '2026-08-07', '2026-08-10'],
    '자동 갱신 한 번이 정적 색인만 반환해도 진행 중인 오늘 실시간 날짜를 지우면 안 된다.'
);
const archivedCurrentIndex = live.mergeRuntimeIntradayIndex(
    openIndex,
    archiveIndex.concat([{ date: '2026-08-10', path: 'kodex-intraday/2026-08-10.json', minuteBars: 391 }])
);
assert.strictEqual(archivedCurrentIndex[2].path, 'kodex-intraday/2026-08-10.json');
assert.strictEqual(archivedCurrentIndex[2].live, undefined, '당일 보존 파일이 생기면 임시 live 항목을 확정 색인으로 교체해야 한다.');
assert.strictEqual(
    live.intradaySourceDate('2026-08-07T15:30:00+09:00', '2026-08-10'),
    '2026-08-07',
    '장전 연결 상태는 선택한 오늘이 아니라 실제 수급 기준 거래일을 써야 한다.'
);

const previousDay = {
    date: '2026-08-07',
    sourceLastAt: '2026-08-07T15:30:00+09:00',
    bars: [
        { time: '09:00', open: 1, high: 2, low: 1, close: 2, volume: 10, estimatedBuyVolume: 5, estimatedSellVolume: 5, delta: 0 },
        { time: '09:01', open: 2, high: 3, low: 2, close: 3, volume: 20, estimatedBuyVolume: 15, estimatedSellVolume: 5, delta: 10 },
        { time: '09:02', open: 3, high: 3, low: 2, close: 2, volume: 30, estimatedBuyVolume: 10, estimatedSellVolume: 20, delta: -10 },
        { time: '09:03', open: 2, high: 4, low: 2, close: 4, volume: 40, estimatedBuyVolume: 30, estimatedSellVolume: 10, delta: 20 }
    ]
};
const rollingPreopen = live.buildRollingIntradayDay(previousDay, null, '2026-08-10');
assert.strictEqual(rollingPreopen.bars.length, 4);
assert.strictEqual(rollingPreopen.currentBarCount, 0);
assert.ok(rollingPreopen.bars.every((bar) => bar.date === '2026-08-07'));

const rollingOpen = live.buildRollingIntradayDay(previousDay, firstLiveDay, '2026-08-10');
assert.strictEqual(rollingOpen.bars.length, 5);
assert.strictEqual(rollingOpen.previousBarCount, 4);
assert.strictEqual(rollingOpen.currentBarCount, 1);
assert.strictEqual(rollingOpen.bars[3].sessionDate, '2026-08-07');
assert.strictEqual(rollingOpen.bars[4].sessionDate, '2026-08-10');

const olderDay = Object.assign({}, previousDay, { date: '2026-08-06' });
const multiSession = live.buildRollingIntradayDays([olderDay, previousDay, firstLiveDay], '2026-08-10');
assert.deepStrictEqual(multiSession.sessionDates, ['2026-08-06', '2026-08-07', '2026-08-10']);
assert.strictEqual(multiSession.previousBarCount, 8);
assert.strictEqual(multiSession.currentBarCount, 1);
assert.strictEqual(multiSession.bars[0].sessionDate, '2026-08-06');
assert.strictEqual(multiSession.bars[8].sessionDate, '2026-08-10');

const dashboard = fs.readFileSync(path.join(__dirname, '../assets/market-dashboard.js'), 'utf8').replace(/\r\n/g, '\n');
const css = fs.readFileSync(path.join(__dirname, '../assets/market-dashboard.css'), 'utf8').replace(/\r\n/g, '\n');
const html = fs.readFileSync(path.join(__dirname, '../articles/market.html'), 'utf8');
assert.ok(dashboard.includes("var bucketKey = sessionDate + '|' + bucket"), '서로 다른 거래일의 같은 시각 봉을 합치면 안 된다.');
assert.ok(!dashboard.includes('rows.slice(-previousCount)'), '두 거래일 원자료를 한 거래일로 다시 잘라내면 안 된다.');
assert.ok(dashboard.includes('intradayWindowEntries(indexRows, selectedKodexIntradayDate, intradayNavigatorSessionCount)'), '선택 거래일에는 간격에 따른 거래일을 연결해야 한다.');
assert.ok(dashboard.includes('intradayWindowEntries(indexRows, selectedKodexIntradayDate, intradayIndicatorWarmupSessionCount)'), '분봉 지표는 화면 밖 선행 거래일까지 계산해야 한다.');
assert.ok(dashboard.includes('setIntradayDisplaySessions(day, visibleEntries)'), '계산 구간과 실제 표시 구간을 분리해야 한다.');
assert.ok(dashboard.includes("formatHistoryDate(date) + ' · 오늘 장전'"), '장전 오늘 라벨이 유지되어야 한다.');
assert.ok(dashboard.includes("formatHistoryDate(date) + ' · 당일 마감'"), '장 마감 뒤 런타임 거래일 라벨이 유지되어야 한다.');
assert.ok(dashboard.includes('MarketDashboardLive.preferredIntradayDate(indexRows, selectedKodexIntradayDate, selectedKodexIntradayDateExplicit)'), '모든 차트는 같은 최신 거래일 선택 helper를 사용해야 한다.');
assert.ok(dashboard.includes('clearLinkedChartSelection(false);'), '자동으로 최신 거래일로 넘어갈 때 전일 고정 하이라이트를 지워야 한다.');
assert.ok(dashboard.includes("showCompositeMomentumStatus('거래량 모멘텀 계산 중')"), '합성 지표 계산 중에는 빈 카드 대신 상태를 보여야 한다.');
assert.ok(dashboard.includes('primeCurrentSession(data).then(function () { return refreshLiveMarketData(data); })'), '현재 세션을 먼저 그린 뒤 무거운 전체 데이터를 보강해야 한다.');
assert.ok(dashboard.includes("marketStatus === 'CLOSE' && selectedEntry && selectedEntry.closed"), '장 마감 런타임 항목도 KOSPI 당일 분봉·수급을 요청해야 한다.');
assert.ok(dashboard.includes("row && row.path"), '장전 placeholder를 합성 모멘텀 원자료로 요청하면 안 된다.');
assert.ok(dashboard.includes('MarketDashboardLive.intradaySourceDate(cached.flowSourceLastAt, selectedDate)'), '장전 수급 기준일은 전 거래일 실제 날짜를 표시해야 한다.');
assert.ok(dashboard.includes('MarketDashboardLive.mergeRuntimeIntradayIndex('), '날짜 목록 병합은 회귀 테스트 가능한 helper를 사용해야 한다.');
assert.ok(dashboard.includes('instrument.intradayIndex || [], rows'), '늦게 도착한 보관 색인이 장전 현재 거래일을 지우면 안 된다.');
assert.ok(dashboard.includes('kospiIntradayPendingWarmupRerender = true'), '초기 KOSPI 요청 중 선행 분봉이 도착하면 완료 뒤 재렌더해야 한다.');
assert.ok(dashboard.includes('kospiWarmupSignature !== kospiIntradayRequestWarmupSignature'), '초기 요청과 최신 선행 분봉 상태를 비교해야 한다.');
assert.ok(dashboard.includes('renderKospiIntradayChart();'), '보강된 선행 분봉으로 KOSPI 차트를 다시 그려야 한다.');
assert.ok(dashboard.includes('item.indicatorWarmupDays = previous.indicatorWarmupDays'), '일시적인 갱신 실패가 이미 받은 선행 분봉을 지우면 안 된다.');
assert.ok(css.includes('.intraday-session-divider'), '두 거래일의 경계를 차트에서 구분해야 한다.');
assert.ok(html.includes('market-live-data.js?v=20261221-krx-open'), '임시 거래시간 수정은 이전 live-data 캐시를 우회해야 한다.');
assert.ok(html.includes('market-dashboard.js?v=20261222-flow'));
assert.ok(html.includes('data-kospi-intraday-source="../assets/data/kospi-intraday-index.json"'), 'KOSPI 완료 세션은 정적 보존 색인을 사용해야 한다.');
assert.ok(dashboard.includes('fetchKospiIntradayArchiveDay('), '완료된 KOSPI 세션은 반복 원격 조회 대신 저장본을 사용해야 한다.');
assert.ok(dashboard.includes('return request.catch(function (error)'), '저장본이 없는 오래된 선행 거래일 한 건의 실패가 전체 KOSPI 렌더를 취소하면 안 된다.');
assert.ok(dashboard.includes("if (error && error.name === 'AbortError') throw error;\n                    return null;"), '사용자 취소는 전파하되 개별 선행 거래일 조회 실패는 격리해야 한다.');
assert.ok(!dashboard.includes("if (selectedIsCurrent && date === selectedDate && (!error || error.name !== 'AbortError')) return null;"), '보조지표용 과거 날짜 실패도 당일 KOSPI 렌더 전체를 취소하면 안 된다.');
assert.ok(dashboard.includes('var flowChanged = enrichedDay && enrichedDay.flowSnapshotCount > 0'), '당일 가격은 먼저 그리고 외국인 수급이 완료되면 같은 차트를 보강해야 한다.');
assert.ok(dashboard.includes("sourceBaseUrl, [date],\n                        {\n                            concurrencyLimit: 1"), '당일 가격 분봉은 수급 페이지 완료를 기다리지 않아야 한다.');

async function testCsatIntradaySession() {
    const date = '2026-11-19';
    const rows = ['1000', '1530', '1619', '1620', '1630'].map((time, index) => ({
        localDateTime: '20261119' + time + '00',
        openPrice: 100 + index ** 2,
        highPrice: 100 + index ** 2,
        lowPrice: 100 + index ** 2,
        currentPrice: 100 + index ** 2,
        accumulatedTradingVolume: 100
    }));
    const fetchMinutes = async (href) => {
        const url = new URL(href);
        assert.strictEqual(url.searchParams.get('startDateTime'), '202611191000');
        assert.strictEqual(url.searchParams.get('endDateTime'), '202611191630');
        return { ok: true, json: async () => rows };
    };
    const [kospi] = await live.fetchKospiMinutePressureDays(fetchMinutes, 'https://example.test/', [date]);
    assert.strictEqual(kospi.sourceLastAt, date + 'T16:30:00+09:00');
    assert.strictEqual(kospi.bars.find((row) => row.time === '15:30').neutral, false);
    const kodex = live.normalizeKodexLiveIntradayDay(rows, date, 1, 300);
    assert.strictEqual(kodex.bars.find((row) => row.time === '16:19').neutral, false);
    assert.strictEqual(kodex.bars.find((row) => row.time === '16:20').neutral, true);
    assert.strictEqual(kodex.sourceLastAt, date + 'T16:30:00+09:00');
}

async function testNewYearSession() {
    const date = '2027-01-04';
    assert.deepStrictEqual(live.krxSessionHours('2027-01-05'), {open:'09:00', auction:'15:20', close:'15:30'});
    const rows = ['1000','1100','1519','1520','1530'].map((time, i) => ({
        localDateTime: '20270104' + time + '00', openPrice: 100+i*i, highPrice: 100+i*i,
        lowPrice: 100+i*i, currentPrice: 100+i*i, accumulatedTradingVolume: 100
    }));
    const early = {...rows[0], localDateTime:'20270104095900'};
    assert.throws(() => live.normalizeKodexLiveIntradayDay([early, ...rows], date, 1, 300), /유효하지/);
    const [kospi] = await live.fetchKospiMinutePressureDays(async href => {
        const params = new URL(href).searchParams;
        assert.strictEqual(params.get('startDateTime'), '202701041000');
        assert.strictEqual(params.get('endDateTime'), '202701041530');
        return {ok:true, json:async () => [early, ...rows]};
    }, 'https://example.test/', [date]);
    for (const day of [kospi, live.normalizeKodexLiveIntradayDay(rows, date, 1, 300)]) {
        assert.strictEqual(day.bars[0].time, '10:00');
        assert.strictEqual(day.bars[2].neutral, false);
        assert.strictEqual(day.bars[3].neutral, true);
        assert.strictEqual(day.sourceLastAt, date + 'T15:30:00+09:00');
    }
}

Promise.all([testCsatIntradaySession(), testNewYearSession()]).then(() => {
    console.log('Intraday current-session continuity tests passed.');
}).catch((error) => {
    console.error(error);
    process.exitCode = 1;
});

// 260개 거래일 중 과거 거래일을 선택해도 이후 자료나 예열 봉을 표시하지 않는다.
{
    const vm = require('node:vm');
    const scope = vm.createContext({});
    for (const name of ['syncIntradayWindow','intradayWindowEntries','setIntradayDisplaySessions','intradayDisplayRows']) {
        const start = dashboard.indexOf('    function ' + name + '(');
        vm.runInContext(dashboard.slice(start, dashboard.indexOf('\n    }',start)+6), scope);
    }
    const history = Array.from({length:260}, (_,i)=>({date:new Date(Date.UTC(2025,0,i+1)).toISOString().slice(0,10),path:'archive'}));
    for (const interval of [1,5,15,30,60,1]) {
        scope.selectedKodexIntradayInterval = interval;
        scope.syncIntradayWindow();
        const entries = scope.intradayWindowEntries(history,history[249].date,scope.intradayNavigatorSessionCount);
        const day = scope.setIntradayDisplaySessions({},entries);
        const rows = scope.intradayDisplayRows(history,day);
        assert.equal(rows.length,4*interval);
        assert.equal(rows.at(-1).date,history[249].date);
        assert.equal(scope.intradayIndicatorWarmupSessionCount,4*interval+10);
    }
}
