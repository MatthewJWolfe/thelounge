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
function updateUser(){
 if(!openUser)return
 const room=data?.find(r=>r.users.includes(openUser.name))
 const m=room?.details?.[room.users.indexOf(openUser.name)]
 openUser.m=m
 $('stats').hidden=!m
 $('notice').textContent=!data?'Live information unavailable.':!room?'This user has disconnected.':!m?'Waiting for connection details…':''
 if(!m)return
 $('nickname').textContent=openUser.name
 $('presence').replaceChildren(ico('person '+m.state),document.createTextNode(labels[m.state]))
 $('pingLabel').textContent=m.ping==null?'Server average ping':'Ping'
 $('ping').textContent=(m.ping??m.average)==null?'Unavailable':Number((m.ping??m.average).toFixed(1))+' ms'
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
  openUser={name:row.name}
  updateUser()
  showWindow($('info'))
 }else{
  $('roomTitle').textContent='Channel Description – '+row.name
  $('description').replaceChildren(bbcode(row.description||'No channel description.'))
  showWindow($('roomWindow'))
  $('description').scrollTop=0
 }
}
document.getElementById('info').addEventListener('close',()=>{openUser=null})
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
