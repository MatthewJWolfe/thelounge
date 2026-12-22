const $=id=>document.getElementById(id)
const endpoint='https://ts.thelounge.to/api/channels'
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
function render(){
 const list=$('rooms')
 list.replaceChildren()
 if(!data)return
 for(const room of data){
  if($('occupied').checked&&!room.users.length)continue
  if(room.heading){list.append(tag('h3',room.name));continue}
  const row=tag('div',''), names=tag('div','')
  row.className='room'
  for(const name of room.users)names.append(tag('span',name))
  row.append(tag('b',room.name),names,tag('em',room.users.length))
  list.append(row)
 }
 if(!list.childElementCount)list.append(tag('p','No users are connected right now.'))
}
async function refresh(){
 if(busy||document.hidden)return
 busy=true
 try{
  const res=await fetch(endpoint,{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(14000)})
  if(!res.ok)throw Error()
  data=await res.json()
  const total=data.reduce((n,row)=>n+row.users.length,0)
  $('total').textContent=total
  $('state').textContent='Online'
  $('dot').className='online'
  $('update').textContent=total+' online · Updated '+toronto.format(new Date())+' ET'
 }catch{
  data=null
  $('state').textContent='Unavailable'
  $('total').textContent='—'
  $('dot').className=''
  $('update').textContent='Live viewer unavailable. Retrying shortly.'
 }finally{busy=false;render()}
}
function route(){
 const viewing=location.hash==='#channels'
 $('channels').hidden=!viewing
 $('home').hidden=viewing
 for(const link of document.querySelectorAll('nav a')){
  if(link.hash===(viewing?'#channels':'#home'))link.setAttribute('aria-current','page')
  else link.removeAttribute('aria-current')
 }
 window.scrollTo(0,0)
 refresh()
}
$('copy').onclick=async()=>{
 const label=$('copy').firstElementChild
 try{await navigator.clipboard.writeText('thelounge.to');label.textContent='Copied!'}
 catch{window.prompt('Copy the server address','thelounge.to')}
 clearTimeout(reset)
 reset=setTimeout(()=>label.textContent='thelounge.to',1800)
}
$('occupied').onchange=render
window.addEventListener('hashchange',route)
document.addEventListener('visibilitychange',refresh)
route()
setInterval(refresh,15000)
