const test=require('node:test')
const assert=require('node:assert/strict')
const vm=require('node:vm')
const fs=require('node:fs')
const env=vm.createContext({$:()=>({})})
vm.runInContext(fs.readFileSync(__dirname+'/../dist/timeline.js','utf8'),env)
const source={today:'2026-01-01',days:[['2025-12-28',2,900],['2025-12-29',1,100],['2025-12-31',1,60],['2026-01-01',0,30]]}
function series(period,metric=1,offset=0){return env.historySeries(source,{period,metric,offset})}
test('daily and Monday-based weekly buckets span New Year',()=>{
 assert.equal(series('day').bars.length,7)
 assert.equal(series('day').total,4)
 assert.equal(series('day',2).total,1090)
 const weeks=series('week',2).bars
 assert.equal(weeks.at(-1).key,'2025-12-29')
 assert.equal(weeks.at(-1).value,190)
 assert.equal(weeks.at(-2).value,900)
})
test('monthly and yearly totals switch between joins and time',()=>{
 for(const mode of ['month','year']){
  assert.equal(series(mode).bars.at(-2).value,4)
  assert.equal(series(mode,2).bars.at(-2).value,1060)
  assert.equal(series(mode,2).bars.at(-1).value,30)
 }
 assert.equal(env.bucketDate('2024-03-31','month',-1),'2024-02-01')
})
test('older history pages do not overlap and missing dates stay empty',()=>{
 const days={today:'2026-01-20',days:[['2026-01-03',1,10],['2026-01-10',2,50]]}
 const first=env.historySeries(days,{period:'day',metric:1,offset:0})
 const earlier=env.historySeries(days,{period:'day',metric:1,offset:1})
 assert.equal(first.earlier,true)
 assert.equal(first.total,2)
 assert.equal(earlier.earlier,false)
 assert.equal(earlier.total,1)
 assert.equal(earlier.bars[0].known,false)
 assert.equal(earlier.bars.at(-1).key,'2026-01-03')
})
test('axis handles zero and large values without clipping',()=>{
 for(const n of [0,1,2,7,60,200,3600,82000,1900000]){
  for(const metric of [1,2]){
   const scale=env.graphScale(n,metric)
   assert.ok(scale.top>=n&&scale.top>0&&scale.ticks<=4)
  }
 }
})
test('server bars use distinct counts, including a deduplicated total over the page',()=>{
 const users={day:{size:7,bars:{'2025-12-28':1,'2025-12-29':1,'2025-12-31':1,'2026-01-01':1},pages:{0:2,1:1}},
              week:{size:8,bars:{'2025-12-22':1,'2025-12-29':2},pages:{0:2}}}
 const server={...source,users,today:'2026-01-04'}
 const get=(period,metric=3,offset=0)=>env.historySeries(server,{period,metric,offset})
 assert.equal(get('day').bars.at(-1).key,server.today)
 assert.equal(get('day').bars.at(-1).value,0)
 assert.equal(get('day').bars.reduce((n,b)=>n+b.value,0),3)
 assert.equal(get('day').total,2)
 assert.equal(get('day',3,1).total,1)
 assert.equal(get('week').total,2)
 assert.equal(get('week').bars.at(-1).value,2)
 assert.equal(get('week',1).total,4)
 assert.equal(get('week',2).total,1090)
 assert.equal(env.historyValue(1,3),'1 unique user')
 assert.equal(env.historyValue(4,3),'4 unique users')
 assert.equal(env.graphScale(3600,3).label(1),(1000).toLocaleString())
})
