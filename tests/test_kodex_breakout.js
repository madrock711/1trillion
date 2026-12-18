const assert = require('node:assert/strict');
const simulate = require('../assets/kodex-breakout');
const bars = [
    {date:'2026-12-16',open:47935,high:52025,low:47085,close:51225},
    {date:'2026-12-17',open:54450,high:54590,low:52525,close:53670},
    {date:'2026-12-18',open:53695,high:55630,low:52805,close:53455}
];
assert.deepEqual(bars.map(simulate.target),[53695,54705,54870]);
const quote = {...bars[1],marketStatus:'OPEN',asOf:'2026-12-17T01:00:00Z'};
for (const open of [53000,54450]) {
    const plan = simulate.plan(bars.slice(0,2),{...quote,open},quote.date);
    assert.equal(plan.price,53695);
    assert.equal(plan.hit,true);
}
const run = simulate(bars,1,2,0);
assert.deepEqual(run.trades[0].slice(0,8),['2026-12-17',51225,4940,53695,54450,54450,'2026-12-18',53695]);
assert.equal(run.drawdown,53695/54450-1);
assert.equal(simulate(bars,1,2,1).trades[0][8],53695/54450*(.99/1.01)-1);
assert.equal(simulate.plan(bars,{...bars[2],marketStatus:'OPEN',asOf:'2026-12-18T01:00:00Z'},bars[2].date).exit,54450);
bars[1].open=53000;
assert.equal(simulate(bars,1,2,0).trades[0][5],53695);
bars[1].high=53690;
assert.equal(simulate(bars,1,2,0).trades.length,0);
assert.equal(simulate.plan(bars,quote,'2026-12-19'),null);
assert.equal(simulate.target({high:100,low:100,close:100}),null);
