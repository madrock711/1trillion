(function () {
    'use strict';
    function simulate(rows, start, end, cost) {
        const trades = [];
        const curve = [[0, 0]];
        const factor = (1 - cost / 100) / (1 + cost / 100);
        let capital = 1, peak = 1, drawdown = 0;
        for (let i = start; i < end; i++) {
            const prev = rows[i - 1], today = rows[i], next = rows[i + 1];
            const range = prev.high - prev.low;
            const entry = Math.ceil((today.open + range / 2) / 5) * 5;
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
    if (typeof module !== 'undefined') { module.exports = simulate; return; }
    const root = document.getElementById('breakout');
    if (!root) return;
    const get = selector => root.querySelector(selector);
    const form = get('form'), {start, end, cost} = form.elements;
    const status = get('[role=status]'), result = get('.bt-result');
    const pct = n => (100 * n).toFixed(2) + '%';
    let rows = [];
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
            result.hidden = get('button').disabled = true;
            return;
        }
        const follow = !rows.length || end.value === end.max;
        rows = data;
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
