// Render a bounded subset of TeamSpeak BBCode as DOM nodes. Never parse raw HTML.
const imageHosts=new Set(['i.imgur.com','puu.sh','pbs.twimg.com','media.giphy.com','i.gyazo.com','i.redd.it'])
function webURL(value){
 try{
  const u=new URL(value.trim())
  if(!['https:','http:'].includes(u.protocol)||u.username||u.password)return null
  return u
 }catch{return null}
}
function bbcode(text){
 const root=document.createDocumentFragment()
 const stack=[{el:root}]
 const tags={b:'b',i:'i',u:'u',s:'s',strike:'s',center:'div',right:'div',left:'div',quote:'blockquote',code:'pre',color:'span',size:'span',url:'span',img:'span',list:'ul'}
 const tokens=/\[(\/?)([a-z]+|\*)(?:=([^\]\r\n]*))?\]/gi
 let cursor=0
 for(const match of text.matchAll(tokens)){
  let top=stack.at(-1)
  const [full,closing,raw,arg='']=match,key=raw.toLowerCase()
  const value=arg.replace(/^["']|["']$/g,'')
  top.el.append(text.slice(cursor,match.index))
  cursor=match.index+full.length
  if(key==='br'){top.el.append(document.createElement('br'));continue}
  if(key==='*'&&['list','*'].includes(top.key)){
   if(top.key==='*')stack.pop()
   const el=document.createElement('li')
   stack.at(-1).el.append(el);stack.push({el,key});continue
  }
  // Some legacy links close before their inner color or size tags.
  if(closing&&Object.hasOwn(tags,key)&&top.key!==key){
   const at=stack.findLastIndex(node=>node.key===key)
   if(at<1)continue
   stack.length=at+1
   top=stack[at]
  }
  if(!Object.hasOwn(tags,key)||(!closing&&stack.length>=24)||(closing&&key!==top.key)){
   top.el.append(full);continue
  }
  if(!closing){
   const el=document.createElement(tags[key])
   if(['right','left','center'].includes(key))el.className=key
   if(key==='color'&&/^(#[0-9a-f]{3,8}|[a-z]{1,20})$/i.test(value))el.style.color=value
   if(key==='size'&&/^\d{1,3}$/.test(value))el.style.fontSize=Math.max(9,Math.min(36,Number(value)))+'pt'
   top.el.append(el)
   stack.push({el,key,value})
   continue
  }
  stack.pop()
  if(key!=='url'&&key!=='img')continue
  const el=top.el,u=webURL(key==='url'&&top.value?top.value:el.textContent)
  if(!u)continue
  const link=document.createElement('a')
  link.rel='noopener noreferrer nofollow';link.target='_blank'
  if(key==='img'&&imageHosts.has(u.hostname)&&!u.port){
   u.protocol='https:'
   const img=document.createElement('img')
   img.alt='Channel image';img.referrerPolicy='no-referrer';img.loading='lazy'
   img.onerror=()=>img.replaceWith(document.createTextNode('Image unavailable · '+u.hostname))
   img.src=u.href
   el.replaceChildren(img)
  }
  if(key==='img'&&stack.some(s=>s.key==='url'))continue
  link.href=u.href
  if(el.childNodes.length&&el.textContent.trim()||el.querySelector('img'))link.append(...el.childNodes)
  else link.textContent=u.href
  el.replaceWith(link)
 }
 stack.at(-1).el.append(text.slice(cursor))
 return root
}
const labels={active:'Unmuted and active',muted:'Muted',deafened:'Deafened',away:'Away'}
let openUser=null,stamp=0
function duration(ms,elapsed){
 if(!Number.isFinite(ms))return '—'
 const s=Math.max(0,Math.floor((ms+elapsed)/1000)),h=Math.floor(s/3600)
 return [h,Math.floor(s/60)%60,s%60].map(n=>String(n).padStart(2,'0')).join(':')
}
function counters(){
 if(!openUser?.m)return
 const m=openUser.m,delta=performance.now()-stamp
 $('duration').textContent=duration(m.connected,delta)
 $('idle').textContent=duration(m.idle,delta)
}
function bytes(value){
 const units=['B','KiB','MiB','GiB','TiB']
 let k=0
 while(value>=1024&&k<units.length-1){value/=1024;k++}
 return value.toFixed(k?2:0)+' '+units[k]
}
// Older readers only issue a live profile reference when tracking is available.
function sessionRef(detail){
 const ref=detail?.session??detail?.profile
 return typeof ref==='string'&&ref.trim()?ref:null
}
function liveClient(session){
 if(!data)return {notice:'Live information unavailable.'}
 const unavailable={notice:'Connection details unavailable.'}
 if(!session)return unavailable
 let match
 for(const room of data){
  for(const [i,m] of (room.details||[]).entries()){
   if(sessionRef(m)!==session)continue
   if(match||typeof room.users[i]!=='string')return unavailable
   match={name:room.users[i],m}
  }
 }
 return match||{notice:'This user has disconnected.'}
}
function lossText(value){
 return Number.isFinite(value)&&value>=0&&value<=100?value.toFixed(2)+' %':null
}
const infoDialog=document.getElementById('info')
const countryNames=typeof Intl.DisplayNames==='function'?new Intl.DisplayNames('en',{type:'region',fallback:'none'}):null
function showCountry(code){
 const flag=$('infoCountry')
 const known=typeof code==='string'&&/^[A-Z]{2}$/.test(code)&&code!=='ZZ'
 flag.hidden=!known
 flag.title=known?countryNames?.of(code)||code:''
 flag.setAttribute('aria-label',flag.title)
 // The local sheet uses first-letter rows and second-letter columns, with 1px gutters.
 flag.style.backgroundPosition=known?`-${1+(code.charCodeAt(1)-65)*18}px -${1+(code.charCodeAt(0)-65)*14}px`:''
}
const pingEnabled=['https://thelounge.to','https://ts.thelounge.to'].includes(document.location?.origin)
function nativePing(m){
 return Number.isFinite(m?.ping)&&m.ping>=0
}
function canEstimate(m){
 return pingEnabled&&!nativePing(m)&&/^[0-9a-f]{32}$/.test(m?.session)
}
function renderPing(){
 const m=openUser?.m,estimate=canEstimate(m)
 const label=$('pingLabel'),value=$('ping')
 label.hidden=value.hidden=!nativePing(m)&&!estimate
 label.title=value.title=estimate?'One-time ICMP estimate to the client’s network. A router may answer or block the request.':''
 if(value.hidden)value.textContent=''
 else if(nativePing(m))value.textContent=Number(m.ping.toFixed(1))+' ms'
 else if(openUser.request)value.textContent='…'
 else value.textContent=openUser.estimate==null?'N/A':'≈ '+Number(openUser.estimate.toFixed(1))+' ms'
}
function stopPing(){
 if(!openUser?.request)return
 openUser.request.abort()
 openUser.request=null
 renderPing()
}
// Only an explicit opening or a change of selected client calls this function.
// Neither roster updates nor restoring a tab or dialog can initiate a ping.
async function requestPing(user){
 if(!canEstimate(user.m)||!infoDialog.open||infoDialog.classList.contains('mini')||document.hidden)return
 const req=user.request=new AbortController()
 renderPing()
 const timeout=setTimeout(()=>req.abort(),4000)
 let ms=null
 try{
  const res=await fetch('/api/channels?ping=1',{
   method:'POST',mode:'same-origin',redirect:'error',referrerPolicy:'strict-origin',
   credentials:'omit',cache:'no-store',signal:req.signal,
   headers:{'Content-Type':'text/plain'},body:user.session
  })
  if(res.ok){
   const result=await res.json()
   if(Number.isFinite(result.ms)&&result.ms>=0)ms=result.ms
  }
 }catch{}finally{clearTimeout(timeout)}
 if(openUser!==user||user.request!==req)return
 user.request=null
 user.estimate=req.signal.aborted?null:ms
 renderPing()
}
if(pingEnabled){
 new MutationObserver(()=>{
  if(!infoDialog.open||infoDialog.classList.contains('mini'))stopPing()
 }).observe(infoDialog,{attributes:true,attributeFilter:['class','open']})
 document.addEventListener('visibilitychange',()=>{if(document.hidden)stopPing()})
 window.addEventListener('pagehide',stopPing)
}
function updateUser(){
 if(!openUser)return
 const {name,m,notice}=liveClient(openUser.session)
 $('showProfile').disabled=!m?.profile
 openUser.m=m
 $('stats').hidden=!m
 $('notice').textContent=notice||''
 showCountry(m?.country)
 if(!canEstimate(m)){stopPing();openUser.estimate=null}
 renderPing()
 if(!m)return
 openUser.name=name
 $('infoTitle').textContent='Connection Info – '+name
 $('nickname').textContent=name
 const icon=$('presence')
 icon.hidden=!Object.hasOwn(labels,m.state)
 icon.className=icon.hidden?'':'ico person '+m.state
 icon.title=icon.hidden?'':labels[m.state]
 icon.setAttribute('aria-label',icon.title)
 const incoming=lossText(m.loss?.[0]),outgoing=lossText(m.loss?.[1])
 $('packetLoss').hidden=incoming==null&&outgoing==null
 $('lossIn').textContent=incoming??'—'
 $('lossOut').textContent=outgoing??'—'
 $('traffic').replaceChildren()
 const names=['Packets transferred','Bytes transferred','Last second','Last minute','File transfer']
 m.traffic.forEach((pair,i)=>{
  const tr=tag('tr','')
  tr.append(tag('td',names[i]))
  for(const n of pair)tr.append(tag('td',n==null?'—':i===0?n.toLocaleString('en-US'):bytes(n)+(i>=2?'/s':'')))
  $('traffic').append(tr)
 })
 counters()
}
function showInfo(row){
 if(row.person){
  $('infoTitle').textContent='Connection Info – '+row.name
  const opening=!infoDialog.open||!openUser||openUser.session!==row.session
  if(opening){
   stopPing()
   openUser={name:row.name,session:row.session}
  }
  updateUser()
  showWindow(infoDialog)
  if(opening)requestPing(openUser)
 }else{
  $('roomTitle').textContent='Channel Description – '+row.name
  $('description').replaceChildren(bbcode(row.description||'No channel description.'))
  showWindow($('roomWindow'))
  $('description').scrollTop=0
 }
}
infoDialog.addEventListener('close',()=>{
 if(infoDialog.open)return
 stopPing()
 openUser=null
})
document.getElementById('roomWindow').addEventListener('close',()=>document.getElementById('description').replaceChildren())
function serverClock(){
 const uptime=data?.[0]?.server?.uptime
 if(!Number.isFinite(uptime))return
 const seconds=Math.floor(uptime+(performance.now()-stamp)/1000)
 $('sUptime').textContent=[Math.floor(seconds/3600),Math.floor(seconds/60)%60,seconds%60]
  .map((n,i)=>n+' '+['hour','minute','second'][i]+(n===1?'':'s')).join(' ')
}
function updateServer(){
 const stats=data?.[0]?.server
 $('serverFields').hidden=!stats
 $('serverNote').textContent=stats?'':'Waiting for live server information…'
 if(!stats)return
 $('sName').textContent=stats.name
 $('sPlatform').textContent=stats.platform
 $('sPing').textContent=stats.ping==null?'—':Number(stats.ping.toFixed(1))+' ms'
 $('sLoss').textContent=stats.loss==null?'—':stats.loss.toFixed(2)+' %'
 serverClock()
 const labels=['Packets transferred','Bytes transferred','Bandwidth last second','Bandwidth last minute','File transfer bandwidth','File transfer bytes']
 const rows=stats.traffic.map((pair,i)=>{
  const tr=tag('tr','')
  tr.append(tag('td',labels[i]))
  for(const n of pair){
   const value=i===0?n?.toLocaleString('en-US'):bytes(n)+(i>=2&&i<=4?'/s':'')
   tr.append(tag('td',n==null?'—':value))
  }
  return tr
 })
 $('sTraffic').replaceChildren(...rows)
}
setInterval(()=>{counters();if($('serverWindow').open)serverClock()},1000)

// Connection Info uses a session reference. Client List follows a database row across disconnects.
const profileWindow=document.getElementById('profileWindow')
let profileView=null
function profileClock(seconds){
 return duration(seconds*1000,0)
}
function connectedTime(seconds){
 if(seconds==null)return 'Unavailable'
 const days=Math.floor(seconds/86400),hours=Math.floor(seconds/3600)%24,mins=Math.floor(seconds/60)%60
 const unit=(n,label)=>n.toLocaleString()+' '+label+(n===1?'':'s')
 return [unit(days,'day'),unit(hours,'hour'),seconds>0&&seconds<60?'<1 min':unit(mins,'min')].join(', ')
}
function profileTable(){
 const v=profileView
 if(!v?.stats)return
 const history=v.tab==='history',peers=v.tab==='peers',ranked=v.tab==='rankings'
 $('visitsTab').hidden=$('peersTab').hidden=!!v.stats.archiveOnly
 $('channelSummary').hidden=history||ranked
 $('profileHistory').hidden=ranked||!v.entry
 $('profileGrid').hidden=$('resetProfileColumns').hidden=history||ranked
 $('playerPanel').hidden=$('resetPlayerColumns').hidden=!ranked
 $('playerTab').setAttribute('aria-pressed',String(ranked))
 $('profileTimeline').hidden=!history
 $('visitsTab').setAttribute('aria-pressed',String(!history&&!peers&&!ranked))
 $('peersTab').setAttribute('aria-pressed',String(peers))
 $('historyTab').setAttribute('aria-pressed',String(history))
 if(ranked){v.chart.signature=null;showPlayerRankings(v);return}
 if(history){drawTimeline(v);return}
 v.chart.signature=null
 $('profileSince').textContent=v.since
 const names={name:peers?'Nickname':'Channel',visits:'Visits',seconds:peers?'Shared time':'Time'}
 for(const btn of profileWindow.querySelectorAll('[data-order]')){
  const key=btn.dataset.order,sorted=key===v.order
  btn.parentElement.hidden=key==='visits'&&peers
  btn.querySelector('span').textContent=names[key]+(sorted?(v.asc?' ▲':' ▼'):'')
  btn.parentElement.setAttribute('aria-sort',sorted?(v.asc?'ascending':'descending'):'none')
 }
 profileColumns(peers?'peerColumns':'channelColumns')
 const rows=(peers?v.stats.peers:v.stats.rooms).slice()
 const name=r=>peers?r.nickname:r.name
 rows.sort((a,b)=>{
  const byName=name(a).localeCompare(name(b),undefined,{numeric:true,sensitivity:'base'})
  const diff=v.order==='name'?byName:a[v.order]-b[v.order]
  return (v.asc?diff:-diff)||byName
 })
 const frag=document.createDocumentFragment()
 for(const entry of rows){
  const tr=tag('tr',''),cell=tag('td','')
  cell.title=name(entry)
  const icon=ico(peers?'offline':'channel')
  cell.append(icon,document.createTextNode(name(entry)))
  tr.append(cell)
  if(!peers)tr.append(tag('td',entry.visits.toLocaleString()))
  tr.append(tag('td',profileClock(entry.seconds)))
  frag.append(tr)
 }
 $('profileRows').replaceChildren(frag)
 $('profileEmpty').hidden=!!rows.length
 $('profileEmpty').textContent=peers?'No time shared with another client yet.':'No channel visits recorded yet.'
 $('profileHint').textContent=peers?'Time together across all channels. Group time counts once for each person listed.':'Each channel entry counts as a visit, including moves and returns.'
}
function paintProfile(p){
 $('profileContent').hidden=false
 if(p.archiveOnly){
  if(profileView.tab!=='rankings')profileView.tab='history'
  $('profileNotice').textContent=''
  profileTable()
  return
 }
 profileView.since='Tracked since '+new Intl.DateTimeFormat('en-CA',{timeZone:'America/Toronto',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit'}).format(p.since*1000)+' ET'
 $('adminOf').textContent=p.admins.join(', ')||'None'
 $('adminOf').classList.toggle('hasAdmin',p.admins.length>0)
 $('visitTotal').textContent=p.rooms.reduce((n,r)=>n+r.visits,0).toLocaleString()
 $('roomTotal').textContent=profileClock(p.rooms.reduce((n,r)=>n+r.seconds,0))
 $('profileNotice').textContent=p.stale?'Tracking paused. Showing the last recorded totals.':''
 profileTable()
}
function paintHistory(entry){
 const fmt=n=>n?clientDate.format(n*1000)+' ET':'Unknown'
 profileView.entry=entry
 $('profileTitle').textContent='Client Stats – '+entry.nickname
 $('profileHistory').hidden=profileView.tab==='rankings'
 $('profileStatus').replaceChildren(ico(entry.online?'person active':'offline'),document.createTextNode(entry.online?'Online':'Offline'))
 $('profileCount').textContent=entry.connections.toLocaleString()
 $('profileFirst').textContent=fmt(entry.firstConnected)
 $('profileLast').textContent=entry.online?'Online now':fmt(entry.lastSeen)+(entry.loginOnly?' (login)':'')
 $('profileTime').textContent=connectedTime(entry.seconds)
 $('profileCoverage').textContent=entry.measured.toLocaleString()+' of '+entry.connections.toLocaleString()+' connections timed.'
}
async function refreshProfile(){
 const v=profileView
 if(!profileWindow.open||!v)return
 if(v.entry){
  if(!v.ref)return
 }else{
  const room=data?.find(r=>r.details?.some(d=>d?.profile===v.ref))
  if(!v.ref||!room){
   v.request?.abort()
   $('profileNotice').textContent=!data?'Waiting for the live viewer…':!v.ref?'Channel tracking is unavailable.':'This connection has ended.'
   return
  }
  const index=room.details.findIndex(d=>d?.profile===v.ref)
  $('profileTitle').textContent='Client Stats – '+room.users[index]
 }
 if(v.request||document.hidden)return
 const req=v.request=new AbortController()
 const timer=setTimeout(()=>req.abort(),12000)
 try{
  const res=await fetch(endpoint+'?stats='+encodeURIComponent(v.ref),{cache:'no-store',credentials:'omit',signal:req.signal})
  if(!res.ok)throw Error()
  const p=await res.json()
  if(v!==profileView||req.signal.aborted)return
  v.stats=p
  paintProfile(p)
 }catch{
  if(v===profileView&&v.entry)$('profileNotice').textContent='Channel stats unavailable. Reopen this client from the refreshed list.'
  else if(v===profileView&&data?.some(r=>r.details?.some(d=>d?.profile===v.ref)))
   $('profileNotice').textContent='Client stats unavailable. Retrying on the next update.'
 }finally{
  clearTimeout(timer)
  v.request=null
 }
}
function selectBreakdown(tab){
 const v=profileView
 if(!v)return
 if(v.tab==='rankings'&&tab!=='rankings')stopPlayerRankings(v)
 v.tab=tab
 profileWindow.querySelector('.body').scrollTop=0
 v.order='seconds'
 v.asc=false
 $('profileGrid').scrollTop=0
 profileTable()
}
document.getElementById('visitsTab').onclick=()=>selectBreakdown('visits')
document.getElementById('peersTab').onclick=()=>selectBreakdown('peers')
document.getElementById('historyTab').onclick=()=>selectBreakdown('history')
document.getElementById('playerTab').onclick=()=>selectBreakdown('rankings')
for(const btn of profileWindow.querySelectorAll('[data-order]')){
 btn.onclick=()=>{
  const v=profileView
  if(!v)return
  const key=btn.dataset.order
  v.asc=v.order===key?!v.asc:key==='name'
  v.order=key
  profileTable()
 }
}
function clearProfile(){
 if(profileView?.player)stopPlayerRankings(profileView)
 profileView?.request?.abort()
 profileView=null
 $('profileHistory').hidden=true
 $('profileContent').hidden=true
 $('profileRows').replaceChildren()
 $('profileTimeline').querySelector('.historyPlot')?.replaceChildren()
 $('adminOf').textContent=''
 $('profileSince').textContent=''
}
profileWindow.addEventListener('close',()=>{
 if(profileWindow.open)return
 clearProfile()
 if(!needsHistory())clients=null
})
function openProfile(name,ref,entry=null){
 clearProfile()
 profileView={ref,entry,order:'seconds',asc:false,tab:'visits',chart:{period:'day',metric:1,offset:0}}
 $('profileTitle').textContent='Client Stats – '+name
 $('profileNotice').textContent='Loading client stats…'
 if(entry){
  paintHistory(entry)
  if(ref===undefined)$('profileNotice').textContent='Imported history only. Channel visits and shared time were not recorded on the old server.'
  else if(!ref)$('profileNotice').textContent='Channel tracking is temporarily unavailable.'
 }
 const layout=entry?(ref?'combined':'archive'):'live'
 const resize=profileWindow.dataset.layout!==layout
 profileWindow.dataset.layout=layout
 showWindow(profileWindow)
 if(resize&&!profileWindow.classList.contains('full')){
  const h=Math.min(desktop.clientHeight,{combined:620,archive:312,live:448}[layout])
  place(profileWindow,parseFloat(profileWindow.style.left),(desktop.clientHeight-h)/2,profileWindow.offsetWidth,h)
 }
 profileWindow.querySelector('.body').scrollTop=0
 $('profileGrid').scrollTop=0
 refreshProfile()
}
document.getElementById('showProfile').onclick=()=>{
 if(openUser?.m?.profile)openProfile(openUser.name,openUser.m.profile)
}
