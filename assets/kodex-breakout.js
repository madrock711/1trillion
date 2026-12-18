(function () {
    'use strict';
    function target(prev, open) {
        return prev.high > prev.low ? Math.ceil((open + (prev.high - prev.low) / 2) / 5) * 5 : null;
    }
    function plan(data, quote, date) {
        const latest = data.at(-1);
        if (!latest || !quote || !['OPEN','CLOSE'].includes(quote.marketStatus)
            || ![quote.high, quote.low, quote.open].every(v => Number.isFinite(v) && v > 0)) return null;
        const day = new Date(Date.parse(quote.asOf) + 9 * 3600000).toISOString().slice(0,10);
        if (day < latest.date || day > date || (quote.marketStatus === 'OPEN' && day !== date)) return null;
        const prev = latest.date === day ? data.at(-2) : latest;
        if (!prev) return null;
        const price = target(prev, quote.open);
        const earlier = data[data.indexOf(prev)-1];
        const old = earlier && target(earlier, prev.open);
        return { day, prev, price, hit: price !== null && quote.high >= price,
            exit: old && prev.high >= old ? old : null, closed: quote.marketStatus === 'CLOSE' };
    }
    function simulate(rows, start, end, cost) {
        const trades = [];
        const curve = [[0, 0]];
        const factor = (1 - cost / 100) / (1 + cost / 100);
        let capital = 1, peak = 1, drawdown = 0;
        for (let i = start; i < end; i++) {
            const prev = rows[i - 1], today = rows[i], next = rows[i + 1];
            const range = prev.high - prev.low;
            const entry = target(prev, today.open);
            if (range > 0 && today.high >= entry) {
                const net = next.open / entry * factor;
                capital *= net;
                peak = Math.max(peak, capital);
                drawdown = Math.min(drawdown, capital / peak - 1);
                trades.push([today.date, today.open, range, entry, next.date, next.open, net - 1, capital - 1]);
            }
            curve.push([capital - 1, next.open / rows[start].open * factor - 1]);
        }
        return { trades, curve, drawdown };
    }
    if (typeof module !== 'undefined') { module.exports = Object.assign(simulate, { plan, target }); return; }
    window.kodexBreakoutPrices = function () {
        const prices = new Map();
        for (let i = 1; i < rows.length; i++) {
            const price = target(rows[i-1], rows[i].open);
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
        const session = last && last.date < date && (!quote || quote.marketStatus === 'PREOPEN')
            ? { ...last, asOf: last.date+'T15:30:00+09:00', marketStatus: 'CLOSE' } : quote;
        const info = plan(rows, session, date);
        panel.querySelector('.half-grid').hidden = !info;
        const label = panel.querySelector('label');
        label.hidden = true;
        const note = panel.querySelector('p');
        note.textContent = '';
        const caption = panel.querySelector('small');
        delete panel.dataset.buyPrice;
        if (!info) {
            caption.textContent = '정규장 시가와 일봉 확인 대기 중 · 시가가 확인되면 매수 기준가를 표시합니다.';
            return;
        }
        const { day, prev, price, hit, exit, closed } = info;
        const [buy,sell] = panel.querySelectorAll('b');
        const [rule,why] = panel.querySelectorAll('span');
        caption.textContent = day+' · '+(session !== quote?'최근 일봉 기준 · 최신 시세 확인 전':closed?'정규장 마감':session.shortTimeLabel+' 기준')+(session.delayed?' · 지연 시세':'')+' · 모의 거래';
        const base = closed ? session : prev;
        const half = (base.high-base.low)/2;
        buy.textContent = price ? day+' · '+won(price)+(hit?' 도달':closed?' 미도달':' 돌파 대기') : '매수 신호 없음';
        rule.textContent = '당일 고가 '+won(session.high);
        if (closed) {
            const close = session.value ?? session.close ?? (last.date === day ? last.close : null);
            if (half && Number.isFinite(close) && close > 0) {
                panel.dataset.buyPrice = target(session,close);
                buy.textContent = '다음 거래일 예상 돌파가 '+won(Number(panel.dataset.buyPrice));
                rule.textContent = '종가 '+won(close)+'에 출발할 경우입니다. 개장하면 실제 시가로 다시 계산합니다.';
            } else if (!half) {
                rule.textContent = '고가와 저가가 같아 다음 거래일 매수 신호가 없습니다.';
            }
        } else if (price) {
            panel.dataset.buyPrice = price;
            rule.textContent += hit ? ' · 추가 매수 없음' : ' · 기준가에 처음 닿으면 매수';
        }
        sell.textContent = hit ? '다음 거래일 개장 시 전량 매도' : '매도 대기 물량 없음';
        why.textContent = hit ? day+' 기준가 '+won(price)+' 도달 · 매수 가정 · 매도가는 다음 시가로 확정됩니다.' : day+' 기준 '+(price ? won(price)+' 미도달' : '매수 신호 없음')+' · 매수하면 다음 거래일 시가에 매도합니다.';
        if (exit) note.textContent = prev.date+' 매수 '+won(exit)+' → '+day+' 시가 매도 '+won(session.open)+' · 비용 전 '+pct(session.open/exit-1);
        if (closed && half) {
            label.hidden = false;
            const input = label.querySelector('input');
            input.oninput = () => {
                label.querySelector('output').textContent = input.value && input.validity.valid ? '예상 매수 기준가 '+won(target(base,input.valueAsNumber)) : '';
            };
            input.oninput();
        }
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
        const wins = trades.filter(t => t[6] > 0).length;
        get('.bt-stats').textContent = '누적 '+pct(net)+'　단순 보유 '+pct(hold)+'　승률 '+(trades.length?pct(wins/trades.length):'—')+'　최대 낙폭 '+pct(drawdown);
        plot(curve);
        const body = get('tbody');
        body.replaceChildren();
        for (const trade of trades.reverse()) {
            const tr = body.insertRow();
            trade.forEach((v,i) => tr.insertCell().textContent = i>=6 ? pct(v) : v.toLocaleString('ko-KR'));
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
