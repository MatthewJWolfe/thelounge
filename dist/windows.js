// Independent non-modal windows. Store only geometry in this tab.
const desktop=document.getElementById('channels')
const viewer=document.getElementById('viewer')
const windows=[...desktop.querySelectorAll('.window')]
let topLayer=10
function front(win){win.style.zIndex=String(++topLayer)}
const bound=(n,min,max)=>Math.min(max,Math.max(min,n))
function place(win,x,y,w,h){
 const vw=document.documentElement.clientWidth,vh=window.innerHeight
 w=bound(w,win===viewer?320:285,vw)
 h=bound(h,win===viewer?345:145,vh)
 if(win===viewer&&!win.classList.contains('floating')){
  desktop.style.minHeight=Math.min(win.offsetHeight,vh)+'px'
 }
 win.classList.add('floating')
 const px=n=>Math.round(n)+'px'
 Object.assign(win.style,{width:px(w),height:px(h),left:px(bound(x,0,vw-w)),top:px(bound(y,0,vh-(win.classList.contains('mini')?33:h)))})
}
function fit(win){
 if(!win.classList.contains('floating')||win.classList.contains('full'))return
 place(win,...['left','top','width','height'].map(k=>parseFloat(win.style[k])))
}
function restoreViewer(){
 viewer.classList.remove('mini')
 fit(viewer)
}
function showWindow(win){
 win.classList.remove('mini')
 if(!win.open){
  win.show()
  if(!win.classList.contains('floating')){
   const n=desktop.querySelectorAll('dialog[open]').length-1
   const w=win.offsetWidth,h=win.offsetHeight
   place(win,(innerWidth-w)/2+28*n,(innerHeight-h)/2+28*n,w,h)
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
 win.addEventListener('click',async e=>{
  const btn=e.target.closest('button')
  const command=btn?.dataset.win||(['min','max'].includes(btn?.id)?btn.id:null)
  if(command==='copy'){
   try{
    await navigator.clipboard.writeText('thelounge.to')
    const note=document.getElementById('serverNote')
    note.textContent='Address copied'
    setTimeout(()=>{if(note.textContent==='Address copied')note.textContent=''},1800)
   }catch{window.prompt('Copy server address','thelounge.to')}
  }else if(command)mode(win,command)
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
  const rect=win.getBoundingClientRect()
  const height=win.classList.contains('mini')?parseFloat(win.style.height)||Math.min(innerHeight,650):rect.height
  const target=e.target
  target.setPointerCapture(e.pointerId)
  const move=ev=>{
   if(ev.pointerId!==e.pointerId)return
   const dx=ev.clientX-e.clientX,dy=ev.clientY-e.clientY
   if(!side){place(win,rect.left+dx,rect.top+dy,rect.width,height);return}
   const minW=win===viewer?320:285,minH=win===viewer?345:145
   const left=side.includes('w')?bound(rect.left+dx,0,rect.right-minW):rect.left
   const top=side.includes('n')?bound(rect.top+dy,0,rect.bottom-minH):rect.top
   const right=side.includes('e')?bound(rect.right+dx,rect.left+minW,document.documentElement.clientWidth):rect.right
   const bottom=side.includes('s')?bound(rect.bottom+dy,rect.top+minH,innerHeight):rect.bottom
   place(win,left,top,right-left,bottom-top)
  }
  target.addEventListener('pointermove',move)
  target.addEventListener('lostpointercapture',()=>target.removeEventListener('pointermove',move),{once:true})
 })
}
window.addEventListener('resize',()=>windows.forEach(fit))
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){
  const top=windows.filter(w=>w.open).sort((a,b)=>b.style.zIndex-a.style.zIndex)[0]
  if(top)top.close()
  else viewer.classList.remove('full','mini')
 }
})
