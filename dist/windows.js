// Independent non-modal windows. Store only geometry in this tab.
const desktop=document.getElementById('channels')
const viewer=document.getElementById('viewer')
const windows=[...desktop.querySelectorAll('.window')]
let topLayer=10
function front(win){win.style.zIndex=String(++topLayer)}
const bound=(n,min,max)=>Math.min(max,Math.max(min,n))
function place(win,x,y,w,h){
 const vw=desktop.clientWidth,vh=desktop.clientHeight
 w=bound(w,win===viewer?320:285,vw)
 h=bound(h,win===viewer?345:145,vh)
 win.classList.add('floating')
 const px=n=>Math.round(n)+'px'
 Object.assign(win.style,{width:px(w),height:px(h),left:px(bound(x,0,vw-w)),top:px(bound(y,0,vh-(win.classList.contains('mini')?33:h)))})
}
function fit(win){
 if(!win.classList.contains('floating')||win.classList.contains('full'))return
 place(win,...['left','top','width','height'].map(k=>parseFloat(win.style[k])))
}
function showWindow(win){
 win.classList.remove('mini')
 if(!win.open){
  win.show()
  if(!win.classList.contains('floating')){
   const n=desktop.querySelectorAll('dialog[open]').length-1
   const w=win.offsetWidth,h=win.offsetHeight
   place(win,(desktop.clientWidth-w)/2+28*n,(desktop.clientHeight-h)/2+28*n,w,h)
  }
 }
 fit(win)
 front(win)
 win.querySelector('.close').focus({preventScroll:true})
}
function mode(win,action){
 if(action==='close'){win.close();return}
 if(action==='max'){
  win.classList.remove('mini')
  win.classList.toggle('full')
 }else{
  win.classList.remove('full')
  win.classList.toggle('mini')
 }
 fit(win)
 front(win)
}
for(const win of windows){
 const bar=win.firstElementChild
 const max=bar.querySelector('[data-win=max],#max')
 const min=bar.querySelector('[data-win=min],#min')
 function sync(){
  for(const [btn,state,name] of [[max,'full','Maximize'],[min,'mini','Minimize']]){
   const label=win.classList.contains(state)?'Restore':name
   btn.title=label
   btn.setAttribute('aria-label',label)
   btn.textContent=label==='Restore'?'❐':btn===max?'□':'─'
  }
 }
 new MutationObserver(sync).observe(win,{attributes:true,attributeFilter:['class']})
 sync()
 bar.ondblclick=e=>{if(!e.target.closest('button,a'))mode(win,win.classList.contains('mini')?'min':'max')}
 win.addEventListener('click',e=>{
  const btn=e.target.closest('button')
  const command=btn?.dataset.win||(['min','max'].includes(btn?.id)?btn.id:null)
  if(command)mode(win,command)
 })
 for(const side of ['n','s','w','e','nw','ne','sw','se']){
  const edge=document.createElement('span')
  edge.className='grip '+side
  edge.dataset.side=side
  edge.style.cursor=side+'-resize'
  edge.setAttribute('aria-hidden','true')
  win.append(edge)
 }
 win.addEventListener('pointerdown',e=>{
  front(win)
  const side=e.target.dataset.side
  if(e.button!==0||!e.isPrimary||win.classList.contains('full')||(!side&&(!bar.contains(e.target)||e.target.closest('button,a'))))return
  const area=desktop.getBoundingClientRect()
  const r=win.getBoundingClientRect()
  const rect={left:r.left-area.left,top:r.top-area.top,right:r.right-area.left,bottom:r.bottom-area.top,width:r.width,height:r.height}
  const height=win.classList.contains('mini')?parseFloat(win.style.height)||Math.min(desktop.clientHeight,650):rect.height
  const target=e.target
  target.setPointerCapture(e.pointerId)
  const move=ev=>{
   if(ev.pointerId!==e.pointerId)return
   const dx=ev.clientX-e.clientX,dy=ev.clientY-e.clientY
   if(!side){place(win,rect.left+dx,rect.top+dy,rect.width,height);return}
   const minW=win===viewer?320:285,minH=win===viewer?345:145
   const left=side.includes('w')?bound(rect.left+dx,0,rect.right-minW):rect.left
   const top=side.includes('n')?bound(rect.top+dy,0,rect.bottom-minH):rect.top
   const right=side.includes('e')?bound(rect.right+dx,rect.left+minW,desktop.clientWidth):rect.right
   const bottom=side.includes('s')?bound(rect.bottom+dy,rect.top+minH,desktop.clientHeight):rect.bottom
   place(win,left,top,right-left,bottom-top)
  }
  target.addEventListener('pointermove',move)
  target.addEventListener('lostpointercapture',()=>target.removeEventListener('pointermove',move),{once:true})
 })
}
new ResizeObserver(()=>windows.forEach(fit)).observe(desktop)
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){
  const top=windows.filter(w=>w.open).sort((a,b)=>b.style.zIndex-a.style.zIndex)[0]
  if(top)top.close()
  else viewer.classList.remove('full','mini')
 }
})

// Open the dialog independently of the channel tree and history scripts.
function openCommunity(event){
 const dialog=document.getElementById('communityWindow')
 const menu=event.currentTarget.closest('details')
 if(menu)menu.open=false
 showWindow(dialog)
 try{
  drawCommunity()
  loadClients()
 }catch(error){
  console.error('Could not start Community Stats',error)
  const retry=document.createElement('button')
  retry.textContent='Reload viewer'
  retry.onclick=()=>location.reload()
  document.getElementById('communityNote').textContent='Community Stats could not load. Reload the viewer to try again.'
  dialog.querySelector('.communityFoot button').replaceWith(retry)
 }
}
for(const button of desktop.querySelectorAll('[data-do="community"]')){
 button.addEventListener('click',openCommunity)
}

// Let flex layout constrain the preferred height when the window becomes smaller.
function setupActivityDivider(divider,log,rooms){
 const key='lounge.feedHeight.v1'
 const min=42
 const max=()=>Math.max(min,log.offsetHeight+rooms.offsetHeight-68)
 let pinned=true
 function update(){
  if(!log.offsetHeight)return
  divider.setAttribute('aria-valuemax',max())
  divider.setAttribute('aria-valuenow',log.offsetHeight)
  if(pinned)log.scrollTop=log.scrollHeight
 }
 function setHeight(px,persist=true){
  const height=px==null?null:bound(Math.round(px),min,max())
  if(height==null)log.style.removeProperty('--feed-height')
  else log.style.setProperty('--feed-height',height+'px')
  if(!persist)return
  try{
   if(height==null)localStorage.removeItem(key)
   else localStorage.setItem(key,String(height))
  }catch{}
 }
 try{
  const saved=Number(localStorage.getItem(key))
  if(Number.isSafeInteger(saved)&&saved>=min&&saved<=10000)log.style.setProperty('--feed-height',saved+'px')
 }catch{}
 log.addEventListener('scroll',()=>{
  if(log.clientHeight)pinned=log.scrollHeight-log.clientHeight-log.scrollTop<2
 })
 divider.onpointerdown=e=>{
  if(!e.isPrimary||e.button!==0)return
  e.preventDefault()
  const start=log.offsetHeight
  divider.setPointerCapture(e.pointerId)
  divider.classList.add('dragging')
  let target=null
  divider.onpointermove=ev=>{
   if(ev.pointerId!==e.pointerId)return
   target=start+e.clientY-ev.clientY
   setHeight(target,false)
  }
  divider.onlostpointercapture=()=>{
   if(target!=null)setHeight(target)
   divider.onpointermove=null
   divider.classList.remove('dragging')
  }
 }
 divider.ondblclick=()=>setHeight(null)
 divider.onkeydown=e=>{
  if(e.key==='Enter')return setHeight(null)
  if(!['ArrowUp','ArrowDown'].includes(e.key))return
  e.preventDefault()
  setHeight(log.offsetHeight+(e.key==='ArrowUp'?16:-16))
 }
 const observer=new ResizeObserver(update)
 observer.observe(log)
 observer.observe(rooms)
}
const activityDivider=document.getElementById('activityDivider')
if(activityDivider)setupActivityDivider(activityDivider,document.getElementById('log'),document.getElementById('rooms'))
