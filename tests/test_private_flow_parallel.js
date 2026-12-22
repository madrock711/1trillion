const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(require.resolve('../assets/market-dashboard.js'), 'utf8');
const dates = Array.from({length:60}, (_,i) => new Date(Date.UTC(2026,11,21-i)).toISOString().slice(0,10));
const pending = new Map(), timers = new Map();
let paints = 0, peak = 0, calls = 0;
const ctx = {
    AbortController, document:{hidden:false}, selectedKodexChartMode:'intraday', selectedKodexFlow:'amount',
    selectedKodexIntradayDate:dates[0], privateFlowVisibleDates:dates, privateFlowByDate:new Map(),
    privateFlowRetryAt:new Map(), privateFlowState:{}, privateFlowTimer:null, privateFlowController:null,
    privateFlowRequestToken:0, isPrivateFlowHost:()=>true, isPrivateFlowWaiting:()=>false,
    isLocalPrivateFlowHost:()=>false, privateAuthConfig:()=>({apiUrl:'https://example.test/flow'}),
    validPrivateFlowPayload:()=>true, normalizePrivateFlowPayload:x=>x,
    kodexIntradayRangePreview:{day:{}}, refreshKodexFlowOverlay(){paints++;},
    window:{
        setTimeout(fn,ms){timers.set(fn,ms);return fn;},clearTimeout(fn){timers.delete(fn);},
        fetch(url,{signal}){
            const date = new URL(url).searchParams.get('date');
            assert(!pending.has(date));
            calls++;
            return new Promise((resolve,reject)=>{
                pending.set(date,()=>{
                    pending.delete(date);
                    resolve({ok:true,json:()=>({tradeDate:date,sessionStatus:'closed',dateVerified:true,persisted:true})});
                });
                peak = Math.max(peak,pending.size);
                signal.addEventListener('abort',()=>{pending.delete(date);reject(new Error('cancel'));});
            });
        }
    }
};
vm.runInNewContext(source.slice(source.indexOf('    function cachePrivateFlow('),source.indexOf('    function flowSeconds(')),ctx);
const tick = () => new Promise(resolve=>setImmediate(resolve));
(async()=>{
    ctx.schedulePrivateFlow(true);
    assert.deepEqual([...pending.keys()],dates.slice(0,4));
    for(let i=1;i<dates.length;i++){pending.get(dates[i])();await tick();}
    assert.equal(ctx.privateFlowByDate.size,59);
    pending.get(dates[0])();await tick();
    assert.equal(peak,4);
    assert.equal(ctx.privateFlowByDate.size,60);
    for(const [fn,ms] of timers) if(ms===120) fn();
    assert.equal(paints,1);
    ctx.selectedKodexFlow='quantity';
    ctx.schedulePrivateFlow(true);
    assert.equal(calls,60);
    ctx.privateFlowByDate.clear();
    ctx.schedulePrivateFlow(true);
    assert.equal(pending.size,4);
    ctx.selectedKodexFlow='off';
    ctx.schedulePrivateFlow(true);
    await tick();
    assert.equal(pending.size,0);
    assert.equal(calls,64);
    assert.equal(ctx.privateFlowRetryAt.size,0);
    console.log('60 sessions: parallel reads, cache reuse, coalesced repaint and cancellation passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
