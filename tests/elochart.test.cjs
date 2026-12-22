const test=require('node:test')
const assert=require('node:assert/strict')
const vm=require('node:vm')
const fs=require('node:fs')
const source=fs.readFileSync(__dirname+'/../dist/elochart.js','utf8')
const start=Date.UTC(2025,0,1,1)/1000
function chart(matches,selected){
 const box={width:260,height:145,left:20,top:30},picked=[]
 let resize,observing
 function element(namespaceURI,type){
  return {namespaceURI,type,children:[],style:{},attr:{},
   append(child){child.parent=this;this.children.push(child)},
   replaceChildren(...items){this.children=[];items.forEach(item=>this.append(item))},
   remove(){this.parent.children=this.parent.children.filter(node=>node!==this)},
   setAttribute(name,value){this.attr[name]=String(value)},
   getBoundingClientRect:()=>box}
 }
 const root=element('','div')
 const context=vm.createContext({
  document:{createElementNS:element},
  ResizeObserver:class{
   constructor(callback){resize=callback}
   observe(node){observing=node}
   disconnect(){observing=null}
  }
 })
 vm.runInContext(source,context)
 const view=context.drawEloChart(root,matches,selected,id=>picked.push(id))
 const svg=root.children[0]
 const points=()=>svg.children.find(n=>n.type==='polyline').attr.points.split(' ').map(pair=>pair.split(',').map(Number))
 return {root,svg,picked,view,points,box,resize,observed:()=>observing}
}
const game=(id,played,before,after)=>({id,played,before,after,change:after-before})

test('single draw keeps an initial point and readable Toronto timestamp on a flat scale',()=>{
 const {svg,points}=chart([game(9,start,1000,1000)])
 const [initial,result]=points()
 assert.ok(initial[0]<result[0]&&initial[1]>0&&initial[1]<145)
 assert.equal(initial[1],result[1])
 assert.equal(svg.attr['aria-valuenow'],'1')
 assert.match(svg.attr['aria-valuetext'],/#9.*Dec.*31.*2024.*20:00:00.*1000 Elo/)
})

test('time determines x position; hover previews, clicks and keys pick, and selection does not call back',()=>{
 const matches=[game(5,start,1000,1016),game(2,start+60,1016,1000),game(10,start+240,1000,1015)]
 const {svg,view,points,box,picked}=chart(matches,5)
 const [initial,a,b,c]=points()
 assert.equal((b[0]-a[0])/(c[0]-a[0]),.25)
 assert.equal(initial[1],b[1])
 assert.ok(a[1]<c[1]&&c[1]<initial[1])
 svg.onpointermove({clientX:box.left+initial[0],clientY:box.top+initial[1]})
 assert.match(svg.children.at(-1).textContent,/Starting Elo · 1000/)
 const pointer={clientX:box.left+b[0],clientY:box.top+b[1]}
 svg.onpointermove(pointer)
 assert.match(svg.children.at(-1).textContent,/#2.*1000 Elo \(-16\)/)
 assert.equal(svg.attr['aria-valuenow'],'1')
 assert.deepEqual(picked,[])
 svg.onclick(pointer)
 assert.equal(svg.attr['aria-valuenow'],'2')
 for(const key of ['ArrowRight','Home','End','ArrowLeft'])svg.onkeydown({key,preventDefault(){}})
 assert.deepEqual(picked,[2,10,5,10,2])
 view.select(5)
 assert.equal(svg.attr['aria-valuenow'],'1')
 assert.equal(picked.length,5)
})

test('dense equal-time results separate by match, survive resize and disconnect cleanly',()=>{
 const matches=Array.from({length:1500},(_,i)=>game(i+1,start,1000+i,1001+i))
 const {svg,root,points,box,resize,view,observed}=chart(matches,500)
 const before=points()
 assert.equal(before.length,1501)
 assert.ok(before.every(([x,y],i)=>Number.isFinite(y)&&(!i||x>before[i-1][0])))
 assert.ok(svg.children.length<30)
 box.width=905
 box.height=210
 resize()
 assert.ok(points().at(-1)[0]>before.at(-1)[0])
 assert.equal(svg.attr['aria-valuenow'],'500')
 assert.equal(observed(),svg)
 view.destroy()
 assert.equal(root.children.length,0)
 assert.equal(observed(),null)
})
