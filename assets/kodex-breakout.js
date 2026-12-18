(function () {
    'use strict';
    function target(prev) {
        return Number.isFinite(prev.close) && prev.high > prev.low ? Math.ceil((prev.close + (prev.high - prev.low) / 2) / 5) * 5 : null;
    }
    function plan(data, quote, date) {
        const latest = data.at(-1);
        if (!latest || !quote || !['OPEN','CLOSE'].includes(quote.marketStatus)
            || ![quote.high, quote.low, quote.open].every(v => Number.isFinite(v) && v > 0)) return null;
        const day = new Date(Date.parse(quote.asOf) + 9 * 3600000).toISOString().slice(0,10);
        if (day < latest.date || day > date || (quote.marketStatus === 'OPEN' && day !== date)) return null;
        const prev = latest.date === day ? data.at(-2) : latest;
        if (!prev) return null;
        const price = target(prev);
        const earlier = data[data.indexOf(prev)-1];
        const old = earlier && target(earlier);
        return { day, prev, price, hit: price !== null && quote.high >= price,
            exit: old && prev.high >= old ? Math.max(old, prev.open) : null, closed: quote.marketStatus === 'CLOSE' };
    }
    function simulate(rows, start, end, cost) {
        const trades = [];
        const curve = [[0, 0]];
        const factor = (1 - cost / 100) / (1 + cost / 100);
        let capital = 1, peak = 1, drawdown = 0;
        for (let i = start; i < end; i++) {
            const prev = rows[i - 1], today = rows[i], next = rows[i + 1];
            const range = prev.high - prev.low;
            const level = target(prev);
            const entry = Math.max(level, today.open);
            if (level && today.high >= entry) {
                const net = next.open / entry * factor;
                capital *= net;
                peak = Math.max(peak, capital);
                drawdown = Math.min(drawdown, capital / peak - 1);
                trades.push([today.date, prev.close, range, level, today.open, entry, next.date, next.open, net - 1, capital - 1]);
            }
            curve.push([capital - 1, next.open / rows[start].open * factor - 1]);
        }
        return { trades, curve, drawdown };
    }
    if (typeof module !== 'undefined') { module.exports = Object.assign(simulate, { plan, target }); return; }
    window.kodexBreakoutPrices = function () {
        const prices = new Map();
        for (let i = 0; i < rows.length; i++) {
            const price = target(rows[i]);
            if (price) prices.set(rows[i].date, price);
        }
        return prices;
    };
    const root = document.getElementById('breakout');
    if (!root) return;
    const get = selector => root.querySelector(selector);
    const form = get('form'), {start, end, cost} = form.elements;
    const status = get('[role=status]'), result = get('.bt-result');
    const pct = n => (100 * n).toFixed(2) + '%';
    let rows = [];
    const panel = document.getElementById('half-plan');
    let quote;
    const won = value => value.toLocaleString('ko-KR') + '원';
    function showPlan() {
        const date = new Date(Date.now()+9*3600000).toISOString().slice(0,10);
        const last = rows.at(-1);
        const info = quote && plan(rows, quote, date);
        const closed = info && info.closed;
        // 당일 시세가 아직 없어도 직전 일봉으로 기준가를 먼저 표시한다.
        const base = closed ? { high: quote.high, low: quote.low,
            close: quote.value ?? (last.date === info.day ? last.close : null), date: info.day }
            : info ? info.prev : last?.date === date ? rows.at(-2) : last;
        panel.querySelector('.half-grid').hidden = !base;
        const note = panel.querySelector('p');
        note.textContent = '';
        const caption = panel.querySelector('small');
        delete panel.dataset.buyPrice;
        if (!base) {
            caption.textContent = '직전 거래일의 일봉을 확인하고 있습니다.';
            return;
        }
        const [buy,sell] = panel.querySelectorAll('b');
        const [rule,why] = panel.querySelectorAll('span');
        const level = target(base);
        const active = info && !closed;
        caption.textContent = base.date+' 마감 기준 · 모의 거래'+(active?' · '+quote.shortTimeLabel+' 시세':'');
        if (level) panel.dataset.buyPrice = level;
        buy.textContent = level ? (active?'당일':'다음 거래일')+' 돌파가 '+won(level) : '매수 기준 없음';
        rule.textContent = level ? '종가 '+won(base.close)+' + 고저 차의 절반 '+won((base.high-base.low)/2)+' · 5원 단위 올림' : '종가가 없거나 고가와 저가가 같습니다.';
        sell.textContent = '매수한 다음 거래일 시가';
        why.textContent = '매수 기준가는 개장 후에도 바뀌지 않습니다.';
        if (!info) return;
        const {day, prev, price, hit, exit} = info;
        sell.textContent = hit ? '다음 거래일 시가에 전량 매도' : '매도 대기 물량 없음';
        why.textContent = day+' '+(!price ? '신호 없음' : '기준가 '+won(price)+(hit
            ? (quote.open > price ? ' · 시가 '+won(quote.open)+'에 매수 가정' : ' 도달 · 기준가 매수 가정')
            : ' 미도달'));
        if (exit) note.textContent = prev.date+' 매수 '+won(exit)+' → '+day+' 시가 매도 '+won(quote.open)+' · 비용 전 '+pct(quote.open/exit-1);
    }
    window.addEventListener('kodex-session-price', event => { quote = event.detail; showPlan(); });
    function plot(curve) {
        const svg = get('svg');
        svg.replaceChildren();
        const lo = Math.min(-0.001, ...curve.flat()), hi = Math.max(0.001, ...curve.flat());
        const y = n => 140 - (n - lo) / (hi - lo) * 126;
        function add(tag, attrs) {
            const node = document.createElementNS(svg.namespaceURI, tag);
            Object.entries(attrs).forEach(([k,v]) => node.setAttribute(k,v));
            svg.append(node);
            return node;
        }
        for (const n of [hi, lo]) add('text',{x:1,y:y(n)+5,fill:'currentColor'}) .textContent = pct(n);
        add('path',{d:'M82 '+y(0)+' H638',stroke:'currentColor',opacity:0.4});
        for (const index of [1,0]) {
            const d = curve.map((pair,i) => (i?'L':'M') + (82+556*i/(curve.length-1))+' '+y(pair[index])).join(' ');
            add('path',{d,stroke:index?'#a1b6ce':'#53e6b2','stroke-width':2,fill:'none'});
        }
    }
    function render() {
        result.hidden = true;
        if (rows.length < 3) return;
        const a = rows.findIndex(r => r.date >= start.value);
        const b = rows.findLastIndex(r => r.date <= end.value);
        if (!form.checkValidity() || a < 1 || b <= a) {
            status.textContent = '거래일이 이틀 이상 포함되도록 기간과 비용을 확인하세요.';
            return;
        }
        const {trades, curve, drawdown} = simulate(rows,a,b,cost.valueAsNumber);
        const [net,hold] = curve.at(-1);
        status.textContent = rows[a].date+' ~ '+rows[b].date+' · 편도 비용 '+cost.value+'% · '+trades.length+'회 거래';
        const wins = trades.filter(t => t[8] > 0).length;
        get('.bt-stats').textContent = '누적 '+pct(net)+'　단순 보유 '+pct(hold)+'　승률 '+(trades.length?pct(wins/trades.length):'—')+'　최대 낙폭 '+pct(drawdown);
        plot(curve);
        const body = get('tbody');
        body.replaceChildren();
        for (const trade of trades.reverse()) {
            const tr = body.insertRow();
            trade.forEach((v,i) => tr.insertCell().textContent = i>=8 ? pct(v) : v.toLocaleString('ko-KR'));
        }
        get('.bt-list').hidden = !trades.length;
        result.hidden = false;
    }
    function update(ctx) {
        if (!ctx || ctx.symbol !== 'KODEX' || ctx.mode !== 'daily') return;
        const data = window.TechnicalAnalysisEngine.normalizeBars(ctx.bars);
        if (data.length < 3) {
            status.textContent = '일봉이 부족합니다. KODEX 차트를 새로고침하세요.';
            rows = [];
            showPlan();
            result.hidden = get('button').disabled = true;
            return;
        }
        const follow = !rows.length || end.value === end.max;
        rows = data;
        showPlan();
        start.min = end.min = rows[1].date;
        start.max = end.max = rows.at(-1).date;
        if (!start.value || start.value < start.min) start.value = start.min;
        if (follow) end.value = end.max;
        get('button').disabled = false;
        render();
    }
    form.oninput = () => { result.hidden = true; status.textContent = '변경한 조건으로 백테스트를 실행하세요.'; };
    form.onsubmit = event => { event.preventDefault(); render(); };
    window.addEventListener('technical-analysis-data', event => update(event.detail));
    update(window.TechnicalAnalysisContexts?.['KODEX:daily']);
}());
