const communityWindow=$('communityWindow')
const statsDate=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Toronto',month:'short',day:'numeric',year:'numeric'})
const statsYear=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Toronto',year:'numeric'})
const statsNumber=n=>n.toLocaleString('en-CA')
function recordedTime(seconds){
 if(seconds==null)return '—'
 const hours=Math.floor(seconds/3600),minutes=Math.floor(seconds/60)%60
 if(!hours&&!minutes)return seconds+'s'
 return (hours?statsNumber(hours)+'h ':'')+minutes+'m'
}

function communityTotals(entries,now){
 const years=new Map()
 let connections=0,measured=0,seconds=0,first=null,week=0,month=0
 for(const c of entries){
  connections+=c.connections
  measured+=c.measured
  seconds+=c.seconds??0
  if(c.online||c.lastSeen>=now-7*86400)week++
  if(c.online||c.lastSeen>=now-30*86400)month++
  if(c.firstConnected){
   first=first===null?c.firstConnected:Math.min(first,c.firstConnected)
   const year=Number(statsYear.format(c.firstConnected*1000))
   years.set(year,(years.get(year)||0)+1)
  }
 }
 return {connections,measured,seconds,first,week,month,years}
}

function drawActivity(){
 if(!communityWindow.open)return
 const rooms=data?.filter(r=>!r.heading)
 $('communityOnline').textContent=rooms?rooms.reduce((n,r)=>n+r.users.length,0):'—'
 $('communityRooms').textContent=rooms?rooms.filter(r=>r.users.length).length+' of '+rooms.length:'—'
}

function drawYears(years){
 const chart=$('communityYears')
 const fragment=document.createDocumentFragment()
 if(years.size){
  const end=Math.max(...years.keys(),Number(statsYear.format(Date.now())))
  const peak=Math.max(...years.values())
  for(let year=Math.min(...years.keys());year<=end;year++){
   const count=years.get(year)||0
   const column=tag('div','')
   column.setAttribute('role','listitem')
   column.title=year+' · '+count+' new client'+(count===1?'':'s')
   column.setAttribute('aria-label',column.title)
   const bar=tag('i','')
   bar.style.height=(count/peak*100)+'%'
   const slot=tag('div','')
   slot.append(bar)
   bar.append(tag('b',count))
   column.append(slot,tag('span',year))
   fragment.append(column)
  }
 }
 chart.replaceChildren(fragment)
}

function leaders(entries,metric){
 const direction=metric==='firstConnected'?1:-1
 return entries.filter(row=>row[metric]!=null)
  .sort((a,b)=>direction*(a[metric]-b[metric])||clientSort.compare(a.nickname,b.nickname)).slice(0,5)
}

function drawLeaders(){
 const select=$('communitySort'),metric=select.value
 $('communityMetric').textContent=select.selectedOptions[0].textContent
 rankColumns()
 const fragment=document.createDocumentFragment()
 const rows=leaders(clients||[],metric)
 rows.forEach((c,i)=>{
  const row=tag('tr',''),name=tag('td','')
  const status=ico(c.online?'person active':'offline')
  status.title=c.online?'Online':'Offline'
  name.append(status,document.createTextNode(c.nickname))
  name.title=c.nickname
  const value=tag('td',metric==='seconds'?recordedTime(c.seconds):
   metric==='firstConnected'?statsDate.format(c.firstConnected*1000):statsNumber(c.connections))
  if(metric==='seconds')value.title=statsNumber(c.measured)+' of '+statsNumber(c.connections)+' sessions timed'
  row.append(tag('td',i+1),name,value)
  fragment.append(row)
 })
 if(!rows.length&&clients){
  const row=tag('tr',''),cell=tag('td','No records for this ranking.')
  cell.colSpan=3
  row.append(cell)
  fragment.append(row)
 }
 $('communityLeaders').replaceChildren(fragment)
}

function drawCommunity(failed=false){
 loadCommunityHistory()
 if(!communityWindow.open)return
 drawActivity()
 const totals=communityTotals(clients||[],Date.now()/1000)
 const {week,month,connections,first,seconds,measured,years}=totals
 $('communityWeek').textContent=clients?statsNumber(week):'—'
 $('communityMonth').textContent=clients?statsNumber(month):'—'
 $('communityClients').textContent=clients?statsNumber(clients.length):'—'
 $('communityConnections').textContent=clients?statsNumber(connections):'—'
 $('communityTime').textContent=recordedTime(measured?seconds:null)
 $('communityFirst').textContent=first?statsDate.format(first*1000):'—'
 $('communityNote').textContent=!clients?(failed?'History unavailable. Retrying shortly.':'Loading community history…'):
  !connections?'No connections recorded.':'Recorded time covers '+statsNumber(measured)+' of '+statsNumber(connections)+' connections across both servers.'
 drawYears(years)
 drawLeaders()
}
$('communitySort').onchange=drawLeaders
communityWindow.addEventListener('close',()=>{
 if(!needsHistory())clients=null
 $('communityLeaders').replaceChildren()
})

const communityView={community:true,stats:{},chart:{period:'day',metric:1,offset:0}}
let historyRequest=null
function communityTab(history){
 $('communityOverview').hidden=history
 $('communityHistory').hidden=!history
 $('overviewTab').setAttribute('aria-pressed',String(!history))
 $('communityHistoryTab').setAttribute('aria-pressed',String(history))
 if(history)loadCommunityHistory()
}
$('overviewTab').onclick=()=>communityTab(false)
$('communityHistoryTab').onclick=()=>communityTab(true)

async function loadCommunityHistory(){
 if(!communityWindow.open||$('communityHistory').hidden||historyRequest||document.hidden)return
 const view=communityView
 const controller=historyRequest=new AbortController()
 const timeout=setTimeout(()=>controller.abort(),14000)
 try{
  if(!view.stats.timeline){
   view.loading=true
   drawTimeline(view)
  }
  const res=await fetch(endpoint+'?community=1',{cache:'no-store',credentials:'omit',signal:controller.signal})
  if(!res.ok)throw Error()
  const source=await res.json()
  if(!source.users||!Array.isArray(source.days))throw Error()
  if(historyRequest===controller)view.stats.timeline=source
 }catch{
  if(historyRequest===controller)view.stats.timeline=null
 }finally{
  clearTimeout(timeout)
  if(historyRequest===controller){
   historyRequest=null
   view.loading=false
   drawTimeline(view)
  }
 }
}
communityWindow.addEventListener('close',()=>{
 if(communityWindow.open)return
 historyRequest?.abort()
 historyRequest=null
 communityView.stats={}
 communityView.chart={period:'day',metric:1,offset:0}
 communityTab(false)
})
