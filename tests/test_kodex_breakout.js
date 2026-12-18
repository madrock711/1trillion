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
