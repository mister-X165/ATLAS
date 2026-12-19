async function earth(){
const box=document.querySelector('#globe'),map=document.createElement('canvas')
map.width=1440;map.height=720
const ctx=map.getContext('2d'),data=await(await fetch('world.json')).json()
for(const {geometry:g} of data.features){
 for(const polygon of g.type==='Polygon'?[g.coordinates]:g.coordinates){
 ctx.beginPath()
 for(const ring of polygon)ring.forEach(([x,y],i)=>ctx[i?'lineTo':'moveTo']((x+180)*4,(90-y)*4))
 ctx.fill('evenodd')
 }
}
const mask=ctx.getImageData(0,0,1440,720).data,rad=Math.PI/180
const scene=new THREE.Scene(),cam=new THREE.PerspectiveCamera(38,1,.1,50)
const render=new THREE.WebGLRenderer({antialias:true,alpha:true})
box.append(render.domElement)
render.setPixelRatio(Math.min(devicePixelRatio,2))
const sphere=new THREE.Group()
scene.add(sphere)
sphere.rotation.order='XYZ'
sphere.rotation.x=.70;sphere.rotation.y=-.65
function pos(x,y,r=1){
 return new THREE.Vector3(Math.sin(x*rad)*Math.cos(y*rad),Math.sin(y*rad),Math.cos(x*rad)*Math.cos(y*rad)).multiplyScalar(r)
}
function line(points,color,opacity=1,parent=sphere){
 parent.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(points),new THREE.LineBasicMaterial({color,transparent:true,opacity})))
}
sphere.add(new THREE.Mesh(new THREE.SphereGeometry(.994,96,64),new THREE.MeshBasicMaterial({color:0x090e11})))
const dots=[],colors=[]
for(let y=-86;y<86;y+=.79){
 for(let x=-180;x<180;x+=.83/Math.cos(y*rad)){
 if(mask[4*(Math.floor((90-y)*4)*1440+Math.floor((180+x)*4))+3]>80){
 dots.push(...pos(x,y).toArray())
 const l=.36+.45*Math.random()
 colors.push(l*.86,l*.96,l)
 }
 }
}
const geo=new THREE.BufferGeometry()
geo.setAttribute('position',new THREE.Float32BufferAttribute(dots,3))
geo.setAttribute('color',new THREE.Float32BufferAttribute(colors,3))
const material=new THREE.PointsMaterial({vertexColors:true,sizeAttenuation:false})
sphere.add(new THREE.Points(geo,material))
for(let lat=-75;lat<=75;lat+=15)line(Array.from({length:181},(_,i)=>pos(i*2,lat)),0x92b9c6,.36)
for(let lon=0;lon<360;lon+=15)line(Array.from({length:91},(_,i)=>pos(lon,i*2-90)),0x92b9c6,.30)
const hub=pos(37.6,55.75,1.012)
for(const [x,y] of [[-74,41],[2,49],[77,28],[116,40],[139,36],[55,25],[104,1],[30,60],[12,42]]){
 const end=pos(x,y,1.01)
 const mid=hub.clone().add(end).normalize().multiplyScalar(1.15+hub.distanceTo(end)*.35)
 line(new THREE.QuadraticBezierCurve3(hub,mid,end).getPoints(80),0xff8852,.75)
 sphere.add(new THREE.Mesh(new THREE.SphereGeometry(.012),new THREE.MeshBasicMaterial({color:0xffad74})))
 sphere.children.at(-1).position.copy(end)
}
const beacon=new THREE.Mesh(new THREE.SphereGeometry(.022),new THREE.MeshBasicMaterial({color:0xff9355}))
beacon.position.copy(hub);sphere.add(beacon)
for(const r of [.045,.075,.105])line(Array.from({length:81},(_,i)=>new THREE.Vector3(Math.cos(i*Math.PI/40)*r,Math.sin(i*Math.PI/40)*r,0).applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0,0,1),hub.clone().normalize())).add(hub)),0xff8951,.8)
function resize(){
 const w=box.clientWidth,h=box.clientHeight
 if(!w||!h)return
 cam.aspect=w/h;cam.position.z=3.55/Math.min(1,cam.aspect);cam.updateProjectionMatrix()
 render.setSize(w,h);material.size=Math.max(1,Math.min(w,h)/310)*render.getPixelRatio()
}
new ResizeObserver(resize).observe(box);resize()
let drag=false
box.onpointerdown=e=>{drag=true;box.setPointerCapture(e.pointerId)}
box.onlostpointercapture=()=>drag=false
box.onpointermove=e=>{if(drag){sphere.rotation.y+=e.movementX*.006;sphere.rotation.x=THREE.MathUtils.clamp(sphere.rotation.x+e.movementY*.006,-1.5,1.5)}}
function draw(){
 if(!document.hidden&&!box.hidden){
 if(!drag)sphere.rotation.y-=.00045
 const deg=Math.round((-sphere.rotation.y/rad%360+540)%360-180)
 document.querySelector('#degrees').textContent=Math.abs(deg)+'° '+(deg<0?'W':'E')
 render.render(scene,cam)
 }
 setTimeout(draw,60)
}
draw()
}
earth()
