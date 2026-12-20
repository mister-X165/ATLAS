import {$,add,button,formatPoint,notify,showView} from "./desk-common.js"
const amber="#ffa16f",mint="#7ed8c9",blue="#8fb8ef"
const map=L.map("map",{zoomControl:false,minZoom:2,maxZoom:18,preferCanvas:true,worldCopyJump:true,maxBounds:[[-87,-260],[87,260]],maxBoundsViscosity:.8})
map.setView([34,30],3)
L.control.zoom({position:"topright",zoomInTitle:"Приблизить",zoomOutTitle:"Отдалить"}).addTo(map)
L.control.scale({imperial:false,position:"bottomleft",maxWidth:110}).addTo(map)
map.attributionControl.setPrefix(false)
map.attributionControl.addAttribution('Границы · <a href="https://www.naturalearthdata.com/" target="_blank" rel="noopener">Natural Earth</a>')
const base=L.layerGroup().addTo(map)
const streets=L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png",{
  maxZoom:18,subdomains:"abcd",attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> © <a href="https://carto.com/attributions">CARTO</a>'
})
const graticule=L.layerGroup().addTo(map)
const lines={color:"#688490",weight:.65,opacity:.2,interactive:false}
for(let a=-180;a<=180;a+=15)L.polyline([[-85,a],[85,a]],lines).addTo(graticule)
for(let a=-75;a<=75;a+=15)L.polyline([[a,-180],[a,180]],lines).addTo(graticule)
const cities=L.layerGroup().addTo(map)
const tremors=L.layerGroup().addTo(map)
const headlines=L.layerGroup().addTo(map)
const manual=L.layerGroup().addTo(map)
const ruler=L.layerGroup().addTo(map)
const focus=L.layerGroup().addTo(map)
const groups=new Map()
let points=[],measuring=false,selection=null,customLayers=[],places=[],pins=[],ready=false
let rpc,renderFeed,openMedia,analyze
const field=(item,key)=>item.properties?.[key]
const options={bubblingMouseEvents:false,weight:1.25}
const storageKey="atlas.geo.v1"
const palette=["#9ad89d","#d3a7ff","#f0c575","#77befe"]
function layerControl(parent,name,layer,color,remove){
  const row=add(parent,"div","","layer")
  const input=add(row,"input")
  input.type="checkbox"
  input.checked=map.hasLayer(layer)
  input.setAttribute("aria-label",name)
  input.onchange=()=>input.checked?map.addLayer(layer):map.removeLayer(layer)
  const swatch=add(row,"i")
  swatch.style.color=color
  const label=add(row,"span",name)
  label.title=name
  label.style.cursor="pointer"
  label.onclick=()=>input.click()
  const count=add(row,"small")
  if(remove){
    button(row,"◎",()=>{if(!input.checked)input.click();fit(layer)},"Показать слой")
    button(row,"×",remove,"Удалить слой из карты")
  }
  groups.set(layer,{row,count,input})
}
layerControl($("#builtins"),"Города",cities,"#becacc")
layerControl($("#builtins"),"Упоминания в СМИ",headlines,mint)
layerControl($("#builtins"),"Землетрясения",tremors,amber)
layerControl($("#builtins"),"Мои метки",manual,blue)
layerControl($("#builtins"),"Сетка координат",graticule,"#879ea9")
layerControl($("#builtins"),"Улицы · CARTO",streets,"#889c94")
streets.on("add",()=>map.removeLayer(base))
streets.on("remove",()=>map.addLayer(base))
let tileErrors=0
streets.on("tileload",()=>tileErrors=0)
streets.on("tileerror",()=>{
  if(++tileErrors>=4&&map.hasLayer(streets)){
    groups.get(streets).input.click()
    notify("Нет связи с CARTO. Включена автономная подложка.")
  }
})
export function offlineMode(offline){
  const input=groups.get(streets).input
  if(offline&&input.checked)input.click()
  input.disabled=offline
}
function fit(layer){
  const bounds=layer.getBounds()
  if(bounds.isValid())map.fitBounds(bounds,{padding:[36,90],maxZoom:10})
}
function textNode(text){
  const span=document.createElement("span")
  span.textContent=text
  return span
}
function dot(layer,latlng,color,size,title,handler,fill=.85){
  const marker=L.circleMarker(latlng,{...options,radius:size,color,fillColor:color,fillOpacity:fill}).addTo(layer)
  marker.on("click",event=>{
    if(measuring)measurePoint(event.latlng)
    else handler(event.latlng)
  })
  if(title)marker.bindTooltip(textNode(title),{className:"item"})
  return marker
}
function redrawCities(){
  cities.clearLayers()
  const zoom=map.getZoom(),bounds=map.getBounds().pad(.2),occupied=[]
  let count=0
  for(const c of places){
    const ll=L.latLng(c.lat,c.lon)
    if(!bounds.contains(ll))continue
    const xy=map.latLngToContainerPoint(ll)
    const visible=zoom>=5||c.capital
    if(!visible&&zoom<3)continue
    const marker=dot(cities,ll,"#b8cbce",zoom>4?3:2,null,()=>showPlace(c,false),.8)
    count++
    const space=occupied.every(p=>Math.abs(p.x-xy.x)>85||Math.abs(p.y-xy.y)>29)
    if(visible&&space){
      occupied.push(xy)
      marker.bindTooltip(textNode(c.name),{permanent:true,direction:"right",className:"city",offset:[1,0]})
    }else marker.bindTooltip(textNode(c.name),{className:"item"})
  }
  groups.get(cities).count.textContent=count
}
function summaryText(){
  return [$("#infoType").textContent,$("#infoTitle").textContent,$("#infoBody").textContent].join("\n")
}
function info(type,title,details,point){
  selection=point
  focus.clearLayers()
  $("#mapInfo").hidden=false
  $("#infoType").textContent=type
  $("#infoTitle").textContent=title
  $("#infoBody").textContent=(point?formatPoint(point)+"\n":"")+details
  const actions=$("#infoActions")
  actions.replaceChildren()
  if(point){
    L.circleMarker(point,{radius:13,color:amber,weight:2,fill:false,interactive:false}).addTo(focus)
    button(actions,"＋ Метка",()=>pin(point,title))
    button(actions,"Координаты",async()=>{
      try{await navigator.clipboard.writeText(formatPoint(point));notify("Координаты скопированы")}catch{notify(formatPoint(point))}
    })
  }
  button(actions,"Анализ",()=>analyze(summaryText(),[]))
  return actions
}
function close(){
  $("#mapInfo").hidden=true
  selection=null
  focus.clearLayers()
}
$("#closeInfo").onclick=close
function showPlace(c,zoom=true){
  const point=L.latLng(c.lat,c.lon)
  if(zoom)map.setView(point,Math.max(5,map.getZoom()))
  info("МЕСТО",c.name,c.country||"",point)
}
function pin(point,defaultName){
  const name=prompt("Название метки",defaultName||"Метка "+(pins.length+1))
  if(!name?.trim())return
  pins.push({lat:point.lat,lng:point.lng,name:name.trim().slice(0,140)})
  renderPins()
  save()
}
function renderPins(){
  manual.clearLayers()
  $("#pins").replaceChildren()
  $("#emptyPins").hidden=pins.length>0
  $("#clearPins").hidden=!pins.length
  groups.get(manual).count.textContent=pins.length
  for(const item of pins){
    const point=L.latLng(item.lat,item.lng)
    function reveal(){
      info("МЕТКА",item.name,"",point)
      button($("#infoActions"),"Удалить",()=>{
        pins=pins.filter(p=>p!==item);renderPins();close();save()
      })
    }
    dot(manual,point,blue,6,item.name,reveal)
    const row=add($("#pins"),"div","","asset")
    button(row,"⌖  "+item.name,()=>{showView("map");map.panTo(point);reveal()})
  }
  $("#export").hidden=!pins.length&&!customLayers.length
}
$("#clearPins").onclick=()=>{
  if(confirm("Удалить все пользовательские метки?")){pins=[];renderPins();close();save()}
}
function measurePoint(point){
  points.push(point)
  redrawRuler()
}
function redrawRuler(){
  ruler.clearLayers()
  let length=0
  points.forEach((p,i)=>{
    if(i)length+=p.distanceTo(points[i-1])
    L.circleMarker(p,{radius:4,color:"#fff",interactive:false}).addTo(ruler)
  })
  L.polyline(points,{color:mint,weight:2,dashArray:"6 5",interactive:false}).addTo(ruler)
  $("#distance").textContent=points.length<2?"Выберите точки":length<1000?Math.round(length)+" м":(length/1000).toFixed(2)+" км"
}
$("#measure").onclick=()=>{
  measuring=!measuring
  $("#measure").classList.toggle("active",measuring)
  $("#measurePanel").hidden=!measuring
  points=[];redrawRuler();close()
}
$("#undo").onclick=()=>{points.pop();redrawRuler()}
$("#endMeasure").onclick=()=>$("#measure").click()
map.on("click",e=>{
  $("#suggestions").hidden=true
  if(measuring)measurePoint(e.latlng)
  else info("WGS84","Точка на карте","",e.latlng.wrap())
})
map.on("mousemove",e=>$("#coords").textContent=formatPoint(e.latlng.wrap()))
map.on("moveend",()=>{
  $("#coords").textContent=formatPoint(map.getCenter().wrap())
  redrawCities()
  if($("#inView").checked)renderFeed?.()
})
$("#home").onclick=()=>{close();map.setView([24,12],2)}
$("#expand").onclick=()=>{$("main").classList.toggle("full");map.invalidateSize()}
new ResizeObserver(()=>map.invalidateSize()).observe($("#canvas"))
function save(){
  const collection=customLayers.map(({name,data})=>({name,data}))
  try{localStorage.setItem(storageKey,JSON.stringify({pins,collection}))}
  catch{notify("Недостаточно места в браузере. Экспортируйте слой перед закрытием.")}
}
function importLayer(name,data){
  const color=palette[customLayers.length%palette.length]
  const style={color,weight:2,fillOpacity:.16,bubblingMouseEvents:false}
  const group=L.geoJSON(data,{
    style,
    pointToLayer:(f,ll)=>L.circleMarker(ll,{...style,radius:5,fillOpacity:.8}),
    onEachFeature:(f,l)=>{
      const title=field(f,"name")||field(f,"название")||field(f,"title")||field(f,"Name")||name
      l.bindTooltip(textNode(title),{className:"item"})
      l.on("click",e=>{
        if(measuring){measurePoint(e.latlng);return}
        const details=Object.entries(f.properties).map(([key,value])=>key+" · "+value).join("\n")
        info(name,title,details,e.latlng)
      })
    }
  }).addTo(map)
  customLayers.push({name,data,group})
  layerControl($("#custom"),name,group,color,()=>{
    if(!confirm("Удалить слой «"+name+"» с карты?"))return
    customLayers=customLayers.filter(item=>item.group!==group)
    groups.get(group).row.remove();groups.delete(group)
    map.removeLayer(group);close();renderPins();save()
  })
  groups.get(group).count.textContent=data.features.length
  $("#export").hidden=false
  return group
}
$("#upload").onclick=$("#import").onclick=()=>$("#fileGeo").click()
$("#fileGeo").onchange=async e=>{
  const files=[...e.target.files]
  e.target.value=""
  for(const file of files){
    try{
      if(file.size>8000000)throw new Error("Лимит слоя 8 МБ")
      const data=await rpc("import",{name:file.name,text:await file.text()})
      const group=importLayer(file.name,data)
      save();showView("map");fit(group)
      notify("Загружено объектов: "+data.features.length)
    }catch(error){notify(error.message)}
  }
}
$("#export").onclick=()=>{
  const features=customLayers.flatMap(l=>l.data.features)
  for(const p of pins)features.push({type:"Feature",geometry:{type:"Point",coordinates:[p.lng,p.lat]},properties:{name:p.name}})
  const a=document.createElement("a")
  a.href=URL.createObjectURL(new Blob([JSON.stringify({type:"FeatureCollection",features})],{type:"application/geo+json"}))
  a.download="ATLAS.geojson";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)
}
$("#searchForm").onsubmit=async e=>{
  e.preventDefault()
  const text=$("#query").value.trim()
  if(!text)return
  const results=$("#suggestions")
  results.hidden=true;results.replaceChildren()
  const pair=text.match(/^(-?\d+(?:\.\d+)?)[,;\s]+(-?\d+(?:\.\d+)?)$/)
  if(pair){
    const [,lat,lon]=pair.map(Number)
    if(Math.abs(lat)>90||Math.abs(lon)>180){notify("Координаты вне диапазона");return}
    showPlace({name:"Координаты",lat,lon});return
  }
  try{
    const matches=await rpc("locate",{text,offline:$("#offline").classList.contains("active")})
    if(!matches.length){notify("Совпадений нет");return}
    if(matches.length===1){showPlace(matches[0]);return}
    results.hidden=false
    for(const c of matches)button(results,c.name+" · "+c.country,()=>{showPlace(c);results.hidden=true})
  }catch(error){notify(error.message)}
}
export function showEvent(item,related,chosen=null){
  showView("map")
  const locations=item.locations||[]
  const place=chosen||(locations.length===1?locations[0]:null)
  const point=place?L.latLng(place.lat,place.lon):null
  if(point)map.setView(point,Math.max(map.getZoom(),4))
  const details=item.source==="USGS"?"Глубина "+item.depth+" км":[item.description||"",...locations.map(c=>"Упоминание: "+c.name+", "+(c.country||"")+" · "+(c.precision||"центр города")),...(item.ambiguous_locations||[]).map(a=>"Неоднозначно: «"+a.mention+"» — "+(a.choices||[]).map(c=>c.name+", "+c.country).join(" / "))].filter(Boolean).join("\n")||"Географические упоминания не найдены."
  const actions=info(item.source+"  /  "+new Date(item.stamp*1000).toLocaleString("ru"),item.title,details,point)
  if(item.url){const a=add(actions,"a","Источник ↗");a.href=item.url;a.target="_blank";a.rel="noopener noreferrer"}
  for(const c of locations)if(locations.length>1)button(actions,"⌖ "+c.name,()=>showEvent(item,related,c))
  for(const ambiguous of item.ambiguous_locations||[])for(const c of ambiguous.choices||[])button(actions,"? "+c.name+", "+c.country,()=>showEvent(item,related,c))
  if(item.image)button(actions,"Фото ↗",()=>openMedia({name:item.title,url:item.image,kind:"image"}))
  if(item.source!=="USGS")button(actions,"Найти фото",()=>window.dispatchEvent(new CustomEvent("atlasPhotos",{detail:item.title})))
  if(related.length>1)button(actions,"Сводка по месту",()=>analyze(null,related))
}
export function inBounds(item){return (item.locations||[]).some(c=>map.getBounds().contains([c.lat,c.lon]))}
export function plotEvents(items,select){
  tremors.clearLayers();headlines.clearLayers()
  const bundles=new Map()
  for(const item of items){
    if(item.source==="USGS"){
      const ll=[item.lat,item.lon],size=Math.max(3,item.mag*1.5)
      L.circleMarker(ll,{radius:size*2.1,weight:1,opacity:.36,color:amber,fillOpacity:.1,interactive:false}).addTo(tremors)
      dot(tremors,ll,amber,size,item.title,()=>select(item))
    }else for(const place of item.locations||[]){
      const key=place.id||place.name+"/"+place.country
      if(!bundles.has(key))bundles.set(key,{place,articles:[]})
      bundles.get(key).articles.push(item)
    }
  }
  for(const {place,articles} of bundles.values())dot(headlines,[place.lat,place.lon],mint,5+Math.min(6,articles.length),place.name+" · "+articles.length,()=>select(articles[0],place))
  groups.get(tremors).count.textContent=items.filter(i=>i.source==="USGS").length
  groups.get(headlines).count.textContent=bundles.size
}
export async function initMap(api){
  rpc=api.request;renderFeed=api.render;openMedia=api.open;analyze=api.analyze
  if(ready)return places
  const [world,locations]=await Promise.all(["world.json","cities.json"].map(file=>fetch(file).then(r=>r.json())))
  places=locations.sort((a,b)=>Number(b.capital)-Number(a.capital))
  L.geoJSON(world,{interactive:false,style:{fillColor:"#243238",color:"#536368",weight:.75,opacity:.83,fillOpacity:1}}).addTo(base)
  base.eachLayer(layer=>layer.bringToBack())
  map.setView([30,30],map.getSize().x>860?3:2)
  map.invalidateSize()
  redrawCities()
  try{
    const state=JSON.parse(localStorage.getItem(storageKey)||"{}")
    pins=state.pins||[]
    for(const layer of state.collection||[])importLayer(layer.name,layer.data)
  }catch{notify("Часть сохранённых слоёв недоступна")}
  renderPins()
  ready=true
  return places
}
