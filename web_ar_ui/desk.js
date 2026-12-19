import {$,add,connection,formatTime,link,notify,showView} from "./desk-common.js"
import {initMap,plotEvents,inBounds,showEvent,offlineMode} from "./desk-map.js"
import {initMedia,openMedia,stopMedia,mediaMode} from "./desk-media.js"

let news=[],filtered=[],cities=[],selected=null,active=false,busy=false
let offline=localStorage.getItem("atlas.offline")==="true"
let hours=24,kind="all",refreshTimer,request
const clock=()=>$("#clock").textContent=new Date().toLocaleTimeString("ru")
clock()
setInterval(clock,1000)
const normalize=text=>text.toLocaleLowerCase().replaceAll("ё","е")
function eventLocation(item){
  if(item.source==="USGS")return {lat:item.lat,lon:item.lon}
  const words=" "+normalize(item.title).replace(/[^\p{L}\d-]+/gu," ")+" "
  return cities.find(c=>c.aliases.some(name=>words.includes(name)))
}
function indexCities(places){
  return places.map(city=>{
    const names=new Set([normalize(city.name),normalize(city.english)])
    const ru=normalize(city.name)
    if(ru.endsWith("а"))for(const suffix of ["е","ы","у","ой"])names.add(ru.slice(0,-1)+suffix)
    else if(/[бвгджзклмнпрстфхцчшщ]$/.test(ru))for(const suffix of ["е","а","ом","у"])names.add(ru+suffix)
    return {...city,aliases:[...names].filter(x=>x.length>=4).map(x=>" "+x+" ")}
  }).sort((a,b)=>b.name.length-a.name.length)
}
function choose(item){
  selected=item.url
  for(const button of document.querySelectorAll(".event"))button.classList.toggle("selected",button.dataset.url===item.url)
  const related=item.location?.name?news.filter(n=>n.location?.name===item.location.name):[item]
  showEvent(item,related)
}
function render(){
  const now=Date.now()/1000
  const filter=normalize($("#filter").value)
  const relevant=news.filter(item=>
    (kind==="all"||kind===item.kind)&&
    normalize(item.title+" "+item.source+" "+(item.location?.name||"")).includes(filter)&&
    (!$("#inView").checked||inBounds(item))
  )
  filtered=relevant.filter(item=>item.stamp>=now-hours*3600)
  const target=$("#events")
  const scroll=target.scrollTop
  target.replaceChildren()
  const fragment=document.createDocumentFragment()
  for(const item of filtered){
    const row=add(fragment,"button","","event")
    row.dataset.url=item.url
    row.classList.toggle("selected",selected===item.url)
    const meta=add(row,"div","","at")
    add(meta,"strong",item.source,item.kind)
    if(item.location?.name)add(meta,"span","≈ "+item.location.name)
    if(item.image)add(meta,"span","▧")
    add(meta,"span",formatTime(item.stamp))
    add(row,"div",item.title)
    row.onclick=()=>choose(item)
  }
  target.append(fragment)
  target.scrollTop=scroll
  if(!filtered.length)add(target,"div","Нет событий. Измените фильтр или обновите источники.","event")
  $("#brief").disabled=!filtered.length
  $("#eventCount").textContent=filtered.length
  plotEvents(filtered,choose)
  const bars=$("#bars")
  bars.replaceChildren()
  const counts=Array.from({length:24},()=>[0,0])
  for(const item of relevant){
    const index=Math.min(23,23-Math.floor((now-item.stamp)/3600))
    if(index>=0)counts[index][item.kind==="news"?0:1]++
  }
  const peak=Math.max(1,...counts.map(([a,b])=>a+b))
  counts.forEach(([a,b],i)=>{
    const bar=add(bars,"i")
    bar.title=formatTime(now-(24-i)*3600)+" · Новости "+a+" · USGS "+b
    const split=100*a/(a+b||1)
    bar.style.background=a+b?"linear-gradient(to top,#71bdb6 "+split+"%,#f79d68 "+split+"%)":"#43555e"
    bar.style.height=100*(a+b)/peak+"%"
    bar.style.opacity=i>=24-hours?"1":".25"
  })
}
async function refresh(force=false){
  if(!active||busy)return
  busy=true
  $("#refresh").disabled=true
  try{
    const feeds=await request("sources",{refresh:force,offline})
    if(!active)return
    const now=Date.now()/1000
    news=feeds.flatMap(feed=>feed.items.map(item=>({
      ...item,kind:item.source==="USGS"?"quake":"news",location:eventLocation(item)
    }))).filter(n=>n.stamp&&n.stamp<=now+300).sort((a,b)=>b.stamp-a.stamp)
    const stale=feeds.filter(f=>f.stale).map(f=>f.source)
    const latest=Math.max(...feeds.map(f=>f.updated))
    $("#updated").textContent=(offline?"Локальный архив":stale.length?"Архив / нет связи · "+stale.join(", "):"Обновлено "+formatTime(latest)+" · каждые 5 мин")
    $("#sourceState").textContent=feeds.map(f=>f.source+" "+formatTime(f.updated)+(f.stale?"*":"")).join("   /   ")+"　·　WGS84"
    render()
  }catch(error){notify(error.message)}
  finally{
    busy=false
    $("#refresh").disabled=false
    clearTimeout(refreshTimer)
    if(active)refreshTimer=setTimeout(refresh,300000)
  }
}
function mode(){
  $("#offline").classList.toggle("active",offline)
  $("#offline").textContent=offline?"Локально ✓":"Локально"
  offlineMode(offline)
  mediaMode(offline)
}
$("#offline").onclick=()=>{
  offline=!offline
  localStorage.setItem("atlas.offline",String(offline))
  mode()
  refresh()
}
async function analyze(text,rows){
  const items=rows.slice(0,10)
  const content=text||items.map((n,i)=>"["+(i+1)+"] "+n.source+" "+new Date(n.stamp*1000).toLocaleString("ru")+" "+n.title).join("\n")
  const dialog=$("#analysis")
  if(dialog.open)return
  dialog.showModal()
  $("#summary").textContent="Анализирует локальная Qwen…"
  $("#references").replaceChildren()
  items.forEach((n,i)=>link($("#references"),"["+(i+1)+"] "+n.title,n.url))
  try{
    const result=await request("brief",{text:content.slice(0,6000)})
    if(active)$("#summary").textContent=result
  }catch(error){$("#summary").textContent=error.message}
}
$("#dismiss").onclick=()=>$("#analysis").close()
$("#brief").onclick=()=>analyze(null,filtered)
$("#brief").title="Сводка по десяти последним результатам текущего фильтра"
$("#refresh").onclick=()=>refresh(true)
$("#filter").oninput=render
$("#inView").onchange=render
for(const btn of document.querySelectorAll("[data-kind],[data-hours]"))btn.onclick=()=>{
  for(const sibling of btn.parentElement.children)sibling.classList.toggle("active",sibling===btn)
  if(btn.dataset.kind)kind=btn.dataset.kind
  if(btn.dataset.hours)hours=Number(btn.dataset.hours)
  render()
}
for(const btn of document.querySelectorAll("[data-tab]"))btn.onclick=()=>showView(btn.dataset.tab)
async function start(){
  active=true
  initMedia(request)
  mode()
  try{
    cities=indexCities(await initMap({request,render,open:openMedia,analyze}))
    await refresh()
  }catch(error){notify(error.message)}
}
function stop(){
  active=false
  clearTimeout(refreshTimer)
  stopMedia()
  offlineMode(true)
  $("#summary").replaceChildren()
  $("#references").replaceChildren()
  $("#mapInfo").hidden=true
}
request=connection(start,stop)
window.addEventListener("atlasPhotos",async event=>{
 const dialog=$("#analysis")
 if(dialog.open)return
 dialog.showModal()
 $("#summary").textContent="Поиск фотографий Wikimedia Commons…"
 $("#references").replaceChildren()
 try{
  const result=await request("photos",{text:event.detail})
  $("#summary").textContent=result.length?"Найденные изображения. Откройте страницу файла для проверки автора и лицензии.":"По этому заголовку фотографии не найдены."
  for(const item of result)link($("#references"),item.title,item.url)
 }catch(error){$("#summary").textContent="Поиск недоступен: "+error.message}
})
