// Matches run oldest to newest. The first marker is the rating before play.
function drawEloChart(root,matches,selectedId,onPick){
 const first=matches[0],last=matches.at(-1),elapsed=last.played-first.played
 const format=options=>new Intl.DateTimeFormat('en-CA',{timeZone:'America/Toronto',hourCycle:'h23',...options})
 const day=format({month:'short',day:'numeric',year:'numeric'})
 const clock=format({hour:'2-digit',minute:'2-digit',second:'2-digit'})
 const sameDay=day.format(first.played*1000)===day.format(last.played*1000)
 const stamp=m=>day.format(m.played*1000)+' '+clock.format(m.played*1000)
 const caption=m=>'#'+m.id+' · '+stamp(m)+' · '+m.after+' Elo ('+(m.change>0?'+':'')+m.change+')'
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg')
 function set(node,attrs){
  for(const [key,value] of Object.entries(attrs))node.setAttribute(key,value)
 }
 function add(type,attrs,text){
  const node=document.createElementNS(svg.namespaceURI,type)
  set(node,attrs)
  if(text!=null)node.textContent=text
  svg.append(node)
  return node
 }
 set(svg,{width:'100%',height:'100%',tabindex:0,role:'slider','aria-label':'Elo over time, select match (Toronto time)',
  'aria-valuemin':1,'aria-valuemax':matches.length,'font-size':11,fill:'#383838'})
 svg.style.display='block'
 svg.style.cursor='pointer'
 root.replaceChildren(svg)

 let low=first.before,high=low
 for(const m of matches){
  low=Math.min(low,m.after)
  high=Math.max(high,m.after)
 }
 if(low===high){low-=2;high+=2}
 const raw=Math.max(1,(high-low)/4),unit=10**Math.floor(Math.log10(raw))
 const step=[1,2,5,10].map(n=>n*unit).find(n=>n>=raw)
 low=Math.floor(low/step)*step
 high=Math.ceil(high/step)*step
 let points=[],initial,marker,guide,hover,tooltip,readout
 let index=matches.findIndex(m=>m.id===selectedId)
 if(index<0)index=matches.length-1
 function highlight(){
  if(!points.length)return
  const [cx,cy]=points[index]
  set(marker,{cx,cy})
  set(guide,{x1:cx,x2:cx})
  set(svg,{'aria-valuenow':index+1,'aria-valuetext':caption(matches[index])})
 }
 function render(){
  const {width,height}=svg.getBoundingClientRect()
  if(!width||!height)return
  svg.replaceChildren()
  const left=38,right=width-10,top=11,bottom=height-24
  const start=left+Math.min(68,(right-left)/3)
  const y=n=>bottom-(n-low)/(high-low)*(bottom-top)
  for(let n=low;n<=high;n+=step){
   add('line',{x1:left,x2:right,y1:y(n),y2:y(n),stroke:n===low?'#898989':'#dde1e7'})
   add('text',{x:left-6,y:y(n)+4,'text-anchor':'end'},n)
  }
  add('line',{x1:left,x2:left,y1:top,y2:bottom,stroke:'#898989'})
  const label=(x,text,align='middle')=>add('text',{x,y:height-6,'text-anchor':align},text)
  label(left,'Start')
  // Equal timestamps have no time span. Space those results by play order.
  const x=(m,i)=>elapsed?start+(right-start)*(m.played-first.played)/elapsed:
   left+(right-left)*(i+1)/matches.length
  initial=[left,y(first.before)]
  points=matches.map((m,i)=>[x(m,i),y(m.after)])
  if(elapsed){
   const axis=sameDay?clock:day
   const count=Math.max(1,Math.floor((right-start)/115))
   let previous=''
   for(let i=0;i<count;i++){
    const tick=axis.format((first.played+i*elapsed/count)*1000)
    if(tick!==previous&&tick!==axis.format(last.played*1000))label(start+(right-start)*i/count,tick)
    previous=tick
   }
   label(right,axis.format(last.played*1000),'end')
  }else label(right,stamp(last),'end')
  guide=add('line',{y1:top,y2:bottom,stroke:'#b7b7b7','stroke-dasharray':'2 3'})
  add('polyline',{points:[initial,...points].join(' '),fill:'none',stroke:'var(--ink)','stroke-width':1.7,'stroke-linejoin':'round'})
  add('circle',{cx:left,cy:y(first.before),r:3,fill:'white',stroke:'var(--ink)'})
  if(points.length<(right-left)/7)for(const [cx,cy] of points)add('circle',{cx,cy,r:2.6,fill:'var(--ink)'})
  marker=add('circle',{r:4.5,fill:'var(--accent)',stroke:'white','stroke-width':1.2})
  hover=add('circle',{r:6,fill:'none',stroke:'var(--ink)',display:'none'})
  tooltip=add('rect',{x:1,width:width-2,height:18,fill:'#ffffe1',stroke:'#888',display:'none'})
  readout=add('text',{x:width/2,'text-anchor':'middle',display:'none'})
  highlight()
 }
 function nearest(event){
  const rect=svg.getBoundingClientRect(),x=event.clientX-rect.left,y=event.clientY-rect.top
  let best=-1,dx=Math.abs(initial[0]-x),dy=Math.abs(initial[1]-y)
  points.forEach(([px,py],i)=>{
   const a=Math.abs(px-x),b=Math.abs(py-y)
   if(a<dx||a===dx&&b<dy){best=i;dx=a;dy=b}
  })
  return best
 }
 function hide(){
  if(hover)for(const node of [hover,tooltip,readout])set(node,{display:'none'})
 }
 svg.onpointerleave=svg.onpointercancel=hide
 svg.onpointermove=event=>{
  if(!points.length||event.pointerType==='touch')return
  const i=nearest(event),[cx,cy]=points[i]||initial,height=svg.getBoundingClientRect().height
  const y=cy<height/2?height-20:1
  set(hover,{cx,cy,display:'inline'})
  set(tooltip,{y,display:'inline'})
  set(readout,{y:y+13,display:'inline'})
  readout.textContent=i<0?'Starting Elo · '+first.before:caption(matches[i])
 }
 function pick(i){
  hide()
  index=Math.min(matches.length-1,Math.max(0,i))
  highlight()
  onPick(matches[index].id)
 }
 svg.onclick=event=>pick(nearest(event))
 svg.onkeydown=event=>{
  const keys={ArrowLeft:index-1,ArrowDown:index-1,ArrowRight:index+1,ArrowUp:index+1,Home:0,End:matches.length-1}
  if(!Object.hasOwn(keys,event.key))return
  event.preventDefault()
  pick(keys[event.key])
 }
 const observer=new ResizeObserver(render)
 observer.observe(svg)
 render()
 return {
  select(id){
   const i=matches.findIndex(m=>m.id===id)
   if(i<0)return
   hide()
   index=i
   highlight()
  },
  destroy(){observer.disconnect();svg.remove()}
 }
}
