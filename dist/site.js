const $=id=>document.getElementById(id)
const endpoint=location.hostname==='thelounge.to'?'/api/channels':'https://ts.thelounge.to/api/channels'
const toronto=new Intl.DateTimeFormat('en-US',{timeZone:'America/Toronto',hour:'numeric',minute:'2-digit',second:'2-digit'})
function tick(){$('clock').textContent=toronto.format(new Date())}
tick()
setInterval(tick,1000)
let data=null,busy=false,reset
function tag(type,text){
 const el=document.createElement(type)
 el.textContent=text
 return el
}
let selected='Default',folded=new Set(),snapshot=''
const pane=$('channels')
const logDate=new Intl.DateTimeFormat('en-US',{timeZone:'America/Toronto',month:'short',day:'numeric',year:'numeric'})
function eventLine(message,when){
 const log=$('log'),line=tag('div','')
 const date=when||new Date(),day=logDate.format(date)
 const label=(day===logDate.format(new Date())?'':day+' · ')+toronto.format(date)
 const stamp=tag('time','<'+label+'>')
 stamp.dateTime=date.toISOString()
 line.className=when?'serverEvent':'viewerNotice'
 line.append(stamp,document.createTextNode(message))
 log.append(line)
 const rows=log.getElementsByClassName(line.className)
 if(rows.length>(when?40:2))rows[0].remove()
 log.scrollTop=log.scrollHeight
}
function renderActivity(lines,replace){
 const log=$('log')
 if(replace)log.replaceChildren()
 for(const [seconds,message] of lines)eventLine(message,new Date(seconds*1000))
 if(!log.childElementCount)eventLine('Waiting for server activity…')
}
function ico(name){
 const icon=tag('span','')
 icon.className='ico '+name
 return icon
}
async function badge(encoded,button){
 try{
  const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0))
  const bitmap=await createImageBitmap(new Blob([bytes],{type:'image/png'}))
  const canvas=document.createElement('canvas')
  canvas.width=canvas.height=16
  canvas.getContext('2d').drawImage(bitmap,0,0,16,16)
  bitmap.close()
  button.append(canvas)
 }catch{}
}
function groupIcons(button,groups){
 const strip=tag('span','')
 strip.className='groupIcons'
 const titles=[]
 for(const group of groups){
  const title=(group.scope==='channel'?'Channel group':'Server group')+' · '+group.name
  const slot=tag('span','')
  slot.className='groupBadge'
  slot.title=title
  slot.dataset.art=group.art
  if(group.png)badge(group.png,slot)
  strip.append(slot)
  titles.push(title)
 }
 button.setAttribute('aria-label',[button.title,...titles].join(', '))
 button.append(strip)
}
function render(){
 const list=$('rooms'),query=$('search').value.trim().toLowerCase()
 const focused=list.contains(document.activeElement)?document.activeElement.focusKey:null
 list.replaceChildren()
 if(!data){list.textContent='Waiting for the server…';return}
 const rows=data.map((room,index)=>({...room,index,children:[]}))
 const roots=[]
 for(const row of rows){
  if(row.parent>=0&&row.parent<row.index)rows[row.parent].children.push(row)
  else roots.push(row)
 }
 const filter=$('occupied').checked
 const visible=row=>{
  const match=[row.name,...row.users].some(s=>s.toLowerCase().includes(query))
  return (match&&(!filter||row.users.length))||row.children.some(visible)
 }
 const root=tag('button','The Lounge')
 root.className='node'
 root.prepend(ico('server'))
 const mark=document.createElement('img')
 mark.src='logo.svg';mark.alt=''
 root.append(mark);root.dataset.do='server';root.title='Server Connection Info'
 list.append(root)
 function branch(parent,entries){
  const ul=tag('ul','')
  for(const row of entries){
   if(!row.person&&!visible(row))continue
   const li=tag('li',''),bar=tag('div',''),btn=tag('button','')
   const key=row.person?(row.session&&'user-'+row.session):row.index+'-'+row.name
   const nested=row.children.filter(visible)
   for(const [i,name] of row.users.entries()){
    if(query&&!row.name.toLowerCase().includes(query)&&!name.toLowerCase().includes(query))continue
    const detail=row.details?.[i]
    nested.push({name,person:true,session:sessionRef(detail),state:detail?.state,badges:detail?.badges,users:[],children:[]})
   }
   bar.className='branch'
   btn.className='node'+(row.heading?' rule':'')+(selected===row.name&&!row.heading&&!row.person?' selected':'')
   btn.focusKey=key
   btn.title=row.name||'Channel separator'
   if(row.person){
    const icon=ico('person '+(row.state||''))
    icon.title=labels[row.state]||'Status unavailable'
    btn.title=row.name+' — '+icon.title
    btn.setAttribute('aria-label',btn.title)
    btn.append(icon)
   }else if(!row.heading)btn.append(ico('channel'))
   if(row.name)btn.append(tag('span',row.name))
   if(row.badges?.length)groupIcons(btn,row.badges)
   if(row.icon)badge(row.icon,btn)
   if(row.default)btn.append(ico('house'))
   if(!row.heading&&!row.person){
    btn.onclick=()=>{
     selected=row.name
     $('choice').textContent=selected
     list.querySelector('.selected')?.classList.remove('selected')
     btn.classList.add('selected')
     showInfo(row)
    }
   }else if(row.person){
    btn.onclick=()=>showInfo(row)
   }else btn.disabled=true
   bar.append(btn);li.append(bar);ul.append(li)
   if(nested.length){
    const twist=tag('button','')
    twist.className='toggle'
    twist.focusKey='t'+key
    bar.prepend(twist)
    const subtree=branch(li,nested)
    function toggle(closed){
     subtree.hidden=closed
     twist.textContent=closed?'+':'−'
     twist.title=(closed?'Expand ':'Collapse ')+(row.name||'group')
     twist.setAttribute('aria-expanded',String(!closed))
    }
    toggle(!query&&folded.has(key))
    twist.onclick=()=>{
     if(subtree.hidden)folded.delete(key)
     else folded.add(key)
     toggle(!subtree.hidden)
    }

   }
  }
  parent.append(ul)
  return ul
 }
 if(!branch(list,roots).childElementCount)list.append(tag('p',query?'No matches.':'No users connected.'))
 if(focused)Array.from(list.querySelectorAll('button')).find(b=>b.focusKey===focused)?.focus({preventScroll:true})
}
function closeMenus(){
 for(const menu of pane.querySelectorAll('details'))menu.open=false
}
document.addEventListener('click',ev=>{
 const current=ev.target.closest('summary')?.parentElement
 for(const menu of pane.querySelectorAll('details'))if(current!==menu)menu.open=false
})
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeMenus()})


$('search').oninput=render
pane.addEventListener('click',async e=>{
 const action=e.target.closest('[data-do]')?.dataset.do
 if(!action)return
 switch(action){
  case 'clients':showWindow($('clientWindow'));loadClients();break
  case 'server':updateServer();showWindow($('serverWindow'));break
  case 'bookmark':{
   const value='https://thelounge.to/'
   try{await navigator.clipboard.writeText(value);eventLine('Copied '+value)}
   catch{window.prompt('Copy',value)}
   break
  }
  case 'expand':folded.clear();render();break
  case 'collapse':for(const t of document.querySelectorAll('.toggle[aria-expanded="true"]'))t.click();break
  case 'root':$('search').value='';$('occupied').checked=false;folded.clear();render();break
  case 'activity':$('bottom').hidden=!$('bottom').hidden;$('log').scrollTop=$('log').scrollHeight;break
  case 'clear':$('log').replaceChildren();break
  case 'latest':$('log').scrollTop=$('log').scrollHeight;break
  case 'jump':$('search').value='';$('occupied').checked=false;folded.clear();render();$('rooms').querySelector('.selected')?.scrollIntoView({block:'nearest'});break
  case 'find':$('search').focus();$('search').select();break
  case 'reload':eventLine('Refreshing The Lounge…');refresh();break
  case 'help':$('bottom').hidden=false;eventLine('Read-only viewer. Use + and − to open or close branches. Search by room or nickname.');eventLine('Click a user for connection info or a room for its description. Live channel updates. Voice status is checked about once a second. Join TeamSpeak to talk or send messages.');break
 }
})
let feed=null,retryTimer,watchdog,revision=0
function display(nextData){
  revision++
  data=nextData
  const total=data.reduce((n,row)=>n+row.users.length,0)
  $('total').textContent=total
  $('state').textContent='Online'
  $('dot').className='online'
  $('update').textContent='Connected · '+toronto.format(new Date())+' ET'
  $('count').textContent=total+' online'
  stamp=performance.now()
  updateUser();updateServer();refreshProfile();window.drawActivity?.()
  const next=JSON.stringify(data.map(({details,server,...row})=>[row,details?.map(d=>[d?.state,d?.badges,sessionRef(d)])]))
  if(snapshot!==next){snapshot=next;render()}
}

function unavailable(){
  if(data!==null||!$('log').childElementCount)eventLine('Server unavailable. Retrying…')
  snapshot=''
  $('count').textContent=''
  data=null
  updateUser();updateServer();refreshProfile();window.drawActivity?.()
  render()
  $('state').textContent='Unavailable'
  $('total').textContent='—'
  $('dot').className=''
  $('update').textContent='Live viewer unavailable. Retrying shortly.'
}

async function refresh(){
 if(busy||document.hidden)return
 const before=revision
 busy=true
 try{
  const res=await fetch(endpoint,{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(14000)})
  if(!res.ok)throw Error()
  const rows=await res.json()
  if(revision!==before)return
  display(rows)
  if(!feed){
   const seen=revision
   try{
    const response=await fetch(endpoint+'?activity=1',{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(4000)})
    if(!response.ok)return
    const lines=await response.json()
    if(revision===seen&&!feed)renderActivity(lines,true)
   }catch{} // Roster updates still work when the activity request fails.
  }
 }catch{
  if(revision===before)unavailable()
 }finally{busy=false}
}

function stopLive(){
 clearTimeout(retryTimer)
 clearTimeout(watchdog)
 feed?.close()
 feed=null
}

function startLive(){
 stopLive()
 if(document.hidden)return
 function retry(){
  stopLive()
  refresh()
  window.loadClients?.()
  retryTimer=setTimeout(startLive,5000)
 }
 if(!window.EventSource){retry();return}
 const source=feed=new EventSource(endpoint+'?events=1')
 function arm(){
  clearTimeout(watchdog)
  watchdog=setTimeout(retry,26000)
 }
 arm()
 source.onmessage=e=>{
  if(feed!==source)return
  try{
   display(JSON.parse(e.data))
   arm()
   window.loadClients?.()
  }catch{retry()}
 }
 for(const kind of ['recent','activity']){
  source.addEventListener(kind,e=>{
   if(feed===source)renderActivity(JSON.parse(e.data),kind==='recent')
  })
 }
 source.onerror=()=>{if(feed===source)retry()}
 source.addEventListener('unavailable',()=>{
  if(feed!==source)return
  unavailable()
  retry()
 })
}
$('copy').onclick=async()=>{
 const label=$('copy').firstElementChild
 try{await navigator.clipboard.writeText('thelounge.to');label.textContent='Copied!'}
 catch{window.prompt('Copy the server address','thelounge.to')}
 clearTimeout(reset)
 reset=setTimeout(()=>label.textContent='thelounge.to',1800)
}
$('occupied').onchange=render
document.addEventListener('visibilitychange',startLive)
window.addEventListener('pagehide',stopLive)
window.addEventListener('pageshow',startLive)
window.addEventListener('online',startLive)
