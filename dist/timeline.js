// Calendar keys already represent Toronto days. UTC arithmetic keeps them independent
// of the visitor's time zone and avoids adding 24 hours to a daylight-saving day.
const historyBins={day:7,week:8,month:12,year:5}
const monthNames=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
function bucketDate(iso,period,step=0){
 const d=new Date(iso+'T00:00:00Z')
 if(period==='week')d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7+7*step)
 if(period==='month')d.setUTCMonth(d.getUTCMonth()+step,1)
 if(period==='year')d.setUTCFullYear(d.getUTCFullYear()+step,0,1)
 if(period==='day')d.setUTCDate(d.getUTCDate()+step)
 return d.toISOString().slice(0,10)
}
function historySeries(source,chart){
 const {days,today}=source,{period,metric}=chart
 const unique=source.users?.[period]
 const size=unique?.size||historyBins[period]
 const start=days[0]?.[0]||today
 const last=unique?today:days.at(-1)?.[0]||today
 const totals=new Map()
 if(metric!==3)for(const row of days){
  const key=bucketDate(row[0],period)
  totals.set(key,(totals.get(key)||0)+row[metric])
 }
 const end=bucketDate(last,period,-chart.offset*size)
 const bars=Array.from({length:size},(_,i)=>{
  const key=bucketDate(end,period,i-size+1)
  const through=bucketDate(bucketDate(key,period,1),'day',-1)
  return {key,through:through>today?today:through,value:metric===3?unique?.bars[key]||0:totals.get(key)||0,known:through>=start}
 })
 return {bars,earlier:bars[0].key>start,total:metric===3?unique?.pages[chart.offset]||0:bars.reduce((sum,b)=>sum+b.value,0)}
}
function dateLabel(iso,period,axis=false){
 const [year,month,day]=iso.split('-').map(Number)
 if(period==='year')return String(year)
 const m=monthNames[month-1]
 if(period==='month')return axis?m:m+' '+year
 if(axis)return period==='week'?month+'/'+day:String(day)
 return m+' '+day+', '+year
}
function graphScale(max,metric){
 const unit=metric!==2?1:max>=172800?86400:max>=7200?3600:60
 const suffix=unit===86400?'day':unit===3600?'hour':'min'
 const raw=Math.max(1,max/unit/4),power=10**Math.floor(Math.log10(raw))
 const step=[1,2,2.5,5,10].map(n=>n*power).find(n=>n>=raw&&Number.isInteger(n))
 const ticks=Math.max(1,Math.ceil(max/(unit*step)))
 function label(n){
  const value=n*step
  return value.toLocaleString()+(metric===2?' '+suffix+(value===1?'':'s'):'')
 }
 return {ticks,top:ticks*step*unit,label}
}
function historyValue(n,metric){
 if(metric===3)return n.toLocaleString()+(n===1?' unique user':' unique users')
 if(metric===1)return n.toLocaleString()+(n===1?' connection':' connections')
 return connectedTime(n)
}
function drawTimeline(view){
 const source=view.stats.timeline,c=view.chart
 const scope=view.community?'community':'profile'
 const el=name=>$(scope+'Timeline').querySelector('.history'+name)
 const {period,metric}=c
 el('Period').value=period
 el('Joins').setAttribute('aria-pressed',String(metric===1))
 el('Time').setAttribute('aria-pressed',String(metric===2))
 el('Users').setAttribute('aria-pressed',String(metric===3))
 const plot=el('Plot')
 plot.classList.toggle('timeAxis',metric===2)
 const signature=JSON.stringify([source,view.loading,period,metric,c.offset])
 if(c.signature===signature)return
 c.signature=signature
 const focused=plot.contains(document.activeElement)
 const {bars,earlier,total}=historySeries(source?.today?source:{days:[],today:'2000-01-01'},c)
 const available=!!source?.days.length&&(metric!==2||source.timed>0)
 el('Prev').disabled=!available||!earlier
 el('Next').disabled=el('Latest').disabled=!c.offset||!available
 const rangeType=period==='week'?'day':period
 el('Dates').textContent=available?dateLabel(bars[0].key,rangeType)+' – '+dateLabel(bars.at(-1).through,rangeType):'History'
 el('Sum').textContent=available?'Total '+historyValue(total,metric):''
 el('Point').textContent=''
 $(scope+'Since').textContent='Toronto time'+(period==='week'?' · Weeks start Monday':'')
 const dated=source?.days.reduce((sum,d)=>sum+d[1],0)||0
 const count=metric===2?source?.timed:dated
 const coverage=source?count.toLocaleString()+' of '+source.total.toLocaleString()+
  (metric===2?' lifetime connections have recorded durations.':' lifetime connections have dates.'):''
 $(scope+'Hint').textContent=coverage+(source&&metric===3?' Each identity counts once per bar and once in the range total.':'')
 plot.replaceChildren()
 if(!available){
  const msg=tag('span',view.loading?'Loading history…':!source?'History is temporarily unavailable.':
   metric===2?'No dated session durations are available.':'No dated connections are available.')
  msg.className='historyBlank'
  plot.append(msg)
  return
 }
 const scale=graphScale(Math.max(...bars.map(b=>b.value)),metric)
 const grid=tag('div','')
 grid.className='historyGrid'
 for(let n=0;n<=scale.ticks;n++){
  const line=tag('div','')
  line.style.bottom=(n/scale.ticks*100)+'%'
  line.append(tag('span',scale.label(n)))
  grid.append(line)
 }
 plot.append(grid)
 const buttons=[]
 function highlight(i){
  c.index=i
  for(const [j,btn] of buttons.entries())btn.setAttribute('aria-pressed',String(i===j))
  el('Point').textContent=buttons[i].title
 }
 for(const [i,b] of bars.entries()){
  const btn=tag('button',''),column=tag('span',''),tick=tag('span',dateLabel(b.key,period,true))
  const label=period==='week'?'Week of '+dateLabel(b.key,period):dateLabel(b.key,period)
  btn.title=label+' · '+(!b.known?'No records':historyValue(b.value,metric))
  btn.setAttribute('aria-label',btn.title)
  column.className='historyColumn'
  tick.className='historyTick'
  column.style.height=(100*b.value/scale.top)+'%'
  if(b.value)column.style.minHeight='2px'
  if(!b.known)btn.className='unrecorded'
  btn.append(column,tick)
  btn.onpointerenter=btn.onfocus=btn.onclick=()=>highlight(i)
  btn.onkeydown=e=>{
   if(!['ArrowLeft','ArrowRight'].includes(e.key))return
   e.preventDefault()
   buttons[i+(e.key==='ArrowLeft'?-1:1)]?.focus()
  }
  buttons.push(btn)
  plot.append(btn)
 }
 highlight(Math.min(c.index??bars.length-1,bars.length-1))
 if(focused)buttons[c.index].focus({preventScroll:true})
}

function bindTimeline(scope,getView){
 const root=$(scope+'Timeline')
 root.append($('historyTemplate').content.cloneNode(true))
 const el=name=>root.querySelector('.history'+name)
 function change(changes){
  const v=getView()
  if(!v?.stats)return
  Object.assign(v.chart,{index:null},changes)
  drawTimeline(v)
 }
 el('Period').onchange=e=>change({period:e.target.value,offset:0})
 el('Joins').onclick=()=>change({metric:1})
 el('Time').onclick=()=>change({metric:2})
 if(scope==='community'){
  el('Users').hidden=false
  el('Users').onclick=()=>change({metric:3})
 }
 el('Prev').onclick=()=>change({offset:getView().chart.offset+1})
 el('Next').onclick=()=>change({offset:Math.max(0,getView().chart.offset-1)})
 el('Latest').onclick=()=>change({offset:0})
}
if(typeof document!=='undefined'){
 bindTimeline('profile',()=>profileView)
 bindTimeline('community',()=>communityView)
}
