const clientWindow=$('clientWindow')
const clientDate=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Toronto',month:'short',day:'numeric',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'})
const clientSort=new Intl.Collator(undefined,{sensitivity:'base',numeric:true})
let refreshPending=false
let clients=null,clientOrder='lastSeen',ascending=false,loadingClients=false,clientStamp=0
function lifetime(entry){
 if(entry.seconds==null)return 'Unavailable'
 const seconds=entry.seconds+(entry.online?Math.floor((performance.now()-clientStamp)/1000):0)
 return (entry.measured!==entry.connections?'≥ ':'')+connectedTime(seconds)
}
function drawClients(){
 if(!clientWindow.open||!clients)return
 const needle=$('clientFilter').value.trim().toLowerCase()
 const list=clients.filter(c=>(!$('clientOnline').checked||c.online)&&c.nickname.toLowerCase().includes(needle))
 list.sort((a,b)=>{
  const x=a[clientOrder],y=b[clientOrder]
  if(x==null||y==null)return Number(x==null)-Number(y==null)
  let order=clientOrder==='nickname'?clientSort.compare(x,y):x-y
  if(clientOrder==='lastSeen'&&a.online!==b.online)order=Number(a.online)-Number(b.online)
  return (ascending?order:-order)||clientSort.compare(a.nickname,b.nickname)
 })
 const focused=document.activeElement?.closest('#clientRows .profileLink')
 const previous=focused?.profileRef
 let restore
 const fragment=document.createDocumentFragment()
 for(const c of list){
  const row=tag('tr',''),name=tag('td',''),presence=ico(c.online?'person active':'offline')
  presence.title=c.online?'Online':'Offline'
  const button=tag('button','')
  button.className='profileLink'
  button.profileRef=c.profile
  if(previous&&previous===c.profile)restore=button
  button.title='Client Stats – '+c.nickname
  button.setAttribute('aria-haspopup','dialog')
  button.setAttribute('aria-controls','profileWindow')
  button.setAttribute('aria-label','Client Stats for '+c.nickname)
  button.append(presence,tag('span',c.nickname))
  name.append(button)
  row.onclick=()=>openProfile(c.nickname,c.profile,c)
  const first=tag('td',c.firstConnected?clientDate.format(c.firstConnected*1000):'Unknown')
  const seen=tag('td',c.online?'Online now':!c.lastSeen?'Unknown':clientDate.format(c.lastSeen*1000)+(c.loginOnly?' (login)':''))
  if(c.online)seen.className='now'
  const total=tag('td',lifetime(c))
  total.title=total.textContent+' · '+c.measured+' of '+c.connections+' connections timed'
  if(c.online)total.dataset.entry=String(clients.indexOf(c))
  const count=tag('td',c.connections.toLocaleString())
  for(const cell of [first,seen,count])cell.title=cell.textContent
  row.append(name,count,first,seen,total)
  fragment.append(row)
 }
 $('clientRows').replaceChildren(fragment)
 restore?.focus({preventScroll:true})
 $('clientEmpty').hidden=!!list.length
 $('clientEmpty').textContent=clients.length?'No matching clients.':'No recorded connections.'
 const partial=list.filter(c=>c.measured!==c.connections)
 $('coverage').hidden=!partial.length
 $('coverage').textContent='≥ means partial duration. Unavailable means no timed sessions. (login) marks the last sign-in when no disconnect was recorded.'
 $('clientSummary').textContent=list.length+' of '+clients.length+' clients · '+list.filter(c=>c.online).length+' online'
}
function needsHistory(){
 return clientWindow.open||$('communityWindow')?.open||(profileWindow.open&&profileView?.entry&&profileView.ref)
}
async function loadClients(){
 if(!needsHistory()||document.hidden)return
 if(loadingClients){refreshPending=true;return}
 loadingClients=true
 $('clientRefresh').disabled=true
 try{
  const res=await fetch(endpoint+'?clients=1',{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(14000)})
  if(!res.ok)throw Error()
  const entries=await res.json()
  if(!Array.isArray(entries)||entries.some(c=>typeof c.nickname!=='string'))throw Error()
  if(!needsHistory())return
  clients=entries
  clientStamp=performance.now()
  drawClients()
  if(profileWindow.open&&profileView?.entry&&profileView.ref){
   const entry=clients.find(c=>c.profile===profileView.ref)
   if(entry)paintHistory(entry)
  }
  window.drawCommunity?.()
 }catch{
  clients=null
  window.drawCommunity?.(true)
  $('clientRows').replaceChildren()
  $('clientEmpty').hidden=false
  $('clientEmpty').textContent='Client list unavailable. Retrying shortly.'
  $('coverage').hidden=true
  $('clientSummary').textContent=''
 }finally{
  loadingClients=false
  $('clientRefresh').disabled=false
  if(refreshPending){refreshPending=false;loadClients()}
 }
}
for(const button of clientWindow.querySelectorAll('[data-sort]')){
 button.onclick=()=>{
  const field=button.dataset.sort
  ascending=field===clientOrder?!ascending:field==='nickname'
  clientOrder=field
  clientWindow.querySelector('[aria-sort]')?.removeAttribute('aria-sort')
  button.parentElement.setAttribute('aria-sort',ascending?'ascending':'descending')
  drawClients()
 }
}
$('clientFilter').oninput=drawClients
$('clientOnline').onchange=drawClients
$('clientRefresh').onclick=loadClients
clientWindow.addEventListener('close',()=>{
 if(!needsHistory())clients=null
 $('clientRows').replaceChildren()
 $('clientEmpty').hidden=false
 $('clientEmpty').textContent='Loading clients…'
 $('clientSummary').textContent=''
 $('coverage').hidden=true
})
setInterval(()=>{
 if(!clientWindow.open||!clients||document.hidden)return
 for(const cell of $('clientRows').querySelectorAll('[data-entry]')){
  const c=clients[cell.dataset.entry],value=lifetime(c)
  if(cell.textContent===value)continue
  cell.textContent=value
  cell.title=value+' · '+c.measured+' of '+c.connections+' connections timed'
 }
},1000)

// Keep column sizing independent of sorting, live row replacements and window grips.
function setupColumns(table,reset,initialKey){
 const all=Array.from(table.tHead.rows[0].cells)
 const handles=new Map()
 let storageKey,widths=null,headers=[]
 const min=th=>th.dataset.minWidth?Number(th.dataset.minWidth):58
 const max=1200
 const measured=()=>headers.map(th=>Math.round(th.getBoundingClientRect().width))
 function apply(values){
  widths=values
  table.style.width=values?values.reduce((sum,v)=>sum+v,0)+'px':''
  headers.forEach((th,i)=>{
   th.style.width=values?values[i]+'px':''
   if(values)handles.get(th).setAttribute('aria-valuenow',values[i])
  })
  reset.disabled=!values
 }
 function sync(key=initialKey){
  for(const th of all){
   const label=th.querySelector('span').textContent.replace(/ [▲▼]$/,'')
   handles.get(th).setAttribute('aria-label','Resize '+label)
   const target=th.querySelector('button')||th
   target.title=label
  }
  const next='lounge.'+key+'.v1'
  if(next===storageKey)return
  storageKey=next
  headers=all.filter(th=>!th.hidden)
  let saved
  try{saved=JSON.parse(localStorage.getItem(storageKey))}catch{}
  const valid=Array.isArray(saved)&&saved.length===headers.length&&
   saved.every((n,i)=>Number.isInteger(n)&&n>=min(headers[i])&&n<=max)
  apply(valid?saved:null)
 }
 function save(){
  try{
   if(widths)localStorage.setItem(storageKey,JSON.stringify(widths))
   else localStorage.removeItem(storageKey)
  }catch{} // Resizing still works in browsers with storage disabled.
 }
 function resize(th,width){
  const i=headers.indexOf(th)
  if(i<0)return
  const values=widths||measured()
  values[i]=Math.max(min(th),Math.min(max,Math.round(width)))
  apply(values)
 }
 function autoFit(th){
  const i=headers.indexOf(th)
  const range=document.createRange()
  function measure(node){
   range.selectNodeContents(node)
   return range.getBoundingClientRect().width
  }
  let width=measure(th.querySelector('span'))+(th.querySelector('button')?36:22)
  for(const row of table.tBodies[0].rows){
   const cell=row.cells[i]
   if(!cell||cell.colSpan>1)continue
   const label=cell.querySelector('.profileLink span:last-child')||cell.lastChild
   if(label)width=Math.max(width,measure(label)+(cell.querySelector('.ico')?44:22))
  }
  resize(th,Math.ceil(width))
  save()
 }
 for(const th of all){
  const target=th.querySelector('button')||th
  if(!target.querySelector('span'))target.replaceChildren(tag('span',target.textContent))
  const handle=tag('span','')
  handles.set(th,handle)
  handle.className='columnGrip'
  handle.tabIndex=0
  handle.title='Drag to resize · Double-click to fit'
  handle.setAttribute('role','separator')
  handle.setAttribute('aria-orientation','vertical')
  handle.setAttribute('aria-valuemin',min(th))
  handle.setAttribute('aria-valuemax',max)
  handle.onpointerdown=e=>{
   if(!e.isPrimary||e.button!==0)return
   e.preventDefault()
   const start=th.getBoundingClientRect().width
   handle.setPointerCapture(e.pointerId)
   handle.classList.add('dragging')
   handle.onpointermove=ev=>{
    if(ev.pointerId===e.pointerId)resize(th,start+ev.clientX-e.clientX)
   }
   handle.onlostpointercapture=()=>{
    handle.onpointermove=null
    handle.classList.remove('dragging')
    save()
   }
  }
  handle.ondblclick=()=>autoFit(th)
  handle.onkeydown=e=>{
   if(e.key==='Enter')return autoFit(th)
   if(!['ArrowLeft','ArrowRight'].includes(e.key))return
   e.preventDefault()
   resize(th,th.getBoundingClientRect().width+(e.key==='ArrowLeft'?-1:1)*(e.shiftKey?1:10))
   save()
  }
  th.append(handle)
 }
 reset.onclick=()=>{apply(null);save()}
 sync()
 new ResizeObserver(()=>{
  if(!widths&&table.offsetWidth)measured().forEach((w,i)=>handles.get(headers[i]).setAttribute('aria-valuenow',w))
 }).observe(table)
 return sync
}
setupColumns(clientWindow.querySelector('table'),$('resetColumns'),'clientColumns')
const profileColumns=setupColumns($('profileGrid').querySelector('table'),$('resetProfileColumns'),'channelColumns')
const rankColumns=setupColumns($('communityWindow').querySelector('table'),$('resetRankColumns'),'rankColumns')
