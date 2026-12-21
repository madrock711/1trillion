const assert = require('node:assert/strict');
const simulate = require('../assets/kodex-breakout');
const bars = [[100,115,100],[100,110,95],[90,100,90],[120,125,120],[100,200,100]]
    .map(([open,high,low],date)=>({open,high,low,date}));
const run = simulate(bars,1,3,0);
assert.deepEqual(run.trades.map(t=>t.slice(0,6)),[[1,100,15,110,2,90],[2,90,15,100,3,120]]);
assert.equal(run.drawdown,90/110-1);
assert.equal(run.curve.at(-1)[0],90/110*1.2-1);
assert.equal(simulate(bars,1,2,1).trades[0][6],90/110*(.99/1.01)-1);
bars[1].high=105;
assert.equal(simulate(bars,1,2,0).trades.length,0);

const data = [{date:'2026-12-16',high:115,low:100},{date:'2026-12-17',open:100,high:110,low:95}];
const quote = {marketStatus:'OPEN',asOf:'2026-12-18T01:00:00Z',open:105,low:100,high:114};
const today = '2026-12-18';
const waiting = simulate.plan(data,quote,today);
assert.equal(waiting.price,115);
assert.equal(waiting.exit,110);
assert.equal(waiting.hit,false);
quote.high=115;
assert.equal(simulate.plan([...data,{date:today,high:999,low:1}],quote,today).hit,true);
assert.equal(simulate.plan(data,quote,'2026-12-19'),null);
quote.marketStatus='CLOSE';
assert.equal(simulate.plan(data,quote,'2026-12-19').closed,true);
assert.equal(simulate.target(quote,105),115);

assert.equal(simulate.target({high:55630, low:52805},53455),54870);
const friday = {close:53455, high:55630, low:52805};
const monday = {open:55240, high:55290};
assert.equal(simulate.target(friday, monday.open), 56655);
assert.equal(simulate([friday, monday, {open:56000}], 1, 2, 0).trades.length, 0);
