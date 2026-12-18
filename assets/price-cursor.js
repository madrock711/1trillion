(function () {
    'use strict';
    const bindings = new WeakMap();
    window.bindPriceCursor = function (chart, left, right, top, bottom, formatAt) {
        bindings.get(chart)?.abort();
        const controller = new AbortController();
        bindings.set(chart, controller);
        const options = { signal: controller.signal, passive: true };
        function node(tag, attrs) {
            const element = document.createElementNS(chart.namespaceURI, tag);
            for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
            return element;
        }
        const group = node('g', { 'class': 'price-cursor', 'pointer-events': 'none', 'aria-hidden': true });
        const line = node('line', { x1: left, x2: right, stroke: '#fff', opacity: .65,
            'stroke-width': 1, 'vector-effect': 'non-scaling-stroke' });
        const badge = node('rect', { x: right, y: -11, width: 90, height: 22, rx: 3, fill: '#152231' });
        const text = node('text', { x: right + 6, y: 5, fill: '#fff', 'font-size': 14, 'font-weight': 700 });
        text.style.fill = '#fff';
        group.append(line, badge, text);
        function hide() { group.remove(); }
        // 표시 구간 미리보기에서 기존 가격축이 제거되면 커서를 숨긴다.
        const scale = chart.firstElementChild;
        chart.addEventListener('pointermove', event => {
            if (event.pointerType === 'touch' || scale?.parentNode !== chart) return hide();
            const matrix = chart.getScreenCTM();
            if (!matrix) return hide();
            const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
            if (point.x < left || point.x > right || point.y < top || point.y > bottom) return hide();
            group.setAttribute('transform', 'translate(0 '+point.y+')');
            text.textContent = formatAt(point.y);
            if (!group.parentNode) chart.append(group);
        }, options);
        for (const type of ['pointerleave', 'pointercancel']) chart.addEventListener(type, hide, options);
        controller.signal.addEventListener('abort', hide);
    };
}());
