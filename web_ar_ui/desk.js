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
function choose(item,place=null){
  selected=item.url
  for(const button of document.querySelectorAll(".event"))button.classList.toggle("selected",button.dataset.url===item.url)
  const related=place?news.filter(n=>(n.locations||[]).some(c=>c.id===place.id&&c.name===place.name)):[item]
  showEvent(item,related,place)
}
function render(){
  const now=Date.now()/1000
  const filter=normalize($("#filter").value)
  const relevant=news.filter(item=>
    (kind==="all"||kind===item.kind)&&
    normalize(item.title+" "+item.source+" "+(item.locations||[]).map(c=>c.name).join(" ")).includes(filter)&&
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
    if(item.locations?.length)add(meta,"span","≈ "+item.locations.map(c=>c.name).join(", "))
    else if(item.ambiguous_locations?.length)add(meta,"span","Место неоднозначно")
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
      ...item,kind:item.source==="USGS"?"quake":"news",locations:item.source==="USGS"?[{lat:item.lat,lon:item.lon,name:"Эпицентр"}]:(item.locations||[])
    }))).filter(n=>n.stamp&&n.stamp<=now+300).sort((a,b)=>b.stamp-a.stamp)
    const stale=feeds.filter(f=>f.stale).map(f=>f.source)
    const geoProblem=feeds.some(f=>f.geotag_status && f.geotag_status!=="ready")
    const latest=Math.max(...feeds.map(f=>f.updated))
    $("#updated").textContent=(offline?"Локальный архив":stale.length?"Архив / нет связи · "+stale.join(", "):"Обновлено "+formatTime(latest)+" · каждые 5 мин")
    $("#sourceState").textContent=feeds.map(f=>f.source+" "+formatTime(f.updated)+(f.stale?"*":"")).join("   /   ")+"　·　WGS84"+(geoProblem?" · Справочник геотегов недоступен":"")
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
    await initMap({request,render,open:openMedia,analyze})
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
$("#imageSearch").onclick=()=>window.dispatchEvent(new CustomEvent("atlasPhotos",{detail:""}))
window.addEventListener("atlasPhotos",event=>{
 const dialog=$("#analysis")
 if(dialog.open)return
 dialog.showModal()
 const target=$("#references");target.replaceChildren()
 const form=add(target,"form"),input=add(form,"input"),submit=add(form,"button","Искать")
 input.value=event.detail;input.maxLength=180;input.setAttribute("aria-label","Запрос для поиска фото");submit.type="submit"
 const catalog=add(form,"select")
 catalog.setAttribute("aria-label","Источник фото")
 const labels={"":"Все настроенные источники", "Wikimedia Commons":"Wikimedia Commons",Openverse:"Openverse",NASA:"NASA","Library of Congress":"Library of Congress","Art Institute of Chicago":"Art Institute of Chicago","The Metropolitan Museum of Art":"The Met",Europeana:"Europeana","Brave Images":"Brave Images","Новости и публичные публикации":"Новости и публичные публикации"}
 for(const [value,label] of Object.entries(labels)){const option=add(catalog,"option",label);option.value=value}
 const results=add(target,"div")
 async function search(){
  if(offline){$("#summary").textContent="Поиск фото отключён в локальном режиме.";return}
  if(!input.value.trim()){$("#summary").textContent="Введите тему поиска фотографий.";input.focus();return}
  $("#summary").textContent="Поиск фотографий…"
  results.replaceChildren();submit.disabled=true
  try{
   const result=await request("photos",{text:input.value,name:catalog.value,offline})
   const items=result.items||[]
   const states=Object.entries({...result.sources,...result.public_sources}).filter(([,state])=>state.state!=="skipped")
     .map(([name,state])=>name+": "+(state.ok?state.count:({needs_key:"нужен ключ",quota:"лимит запросов",access:"нет доступа"}[state.state]||"недоступен"))).join(" · ")
   $("#summary").textContent=(items.length?"Результаты поиска. Проверяйте автора и условия лицензии на странице источника.":"Изображения не найдены или источники недоступны. Измените запрос.")+"\n"+states
   const grid=add(results,"div","","photoGrid")
   for(const item of items){
    const card=add(grid,"article","","photoCard")
    if(item.thumbnail||item.image){
     const image=document.createElement("img");image.src=item.thumbnail||item.image;image.alt=item.title;image.loading="lazy";image.referrerPolicy="no-referrer";card.append(image)
     image.onclick=()=>openMedia({name:item.title,url:item.image||item.thumbnail,kind:"image"})
    }
    add(card,"strong",item.title)
    add(card,"small",[item.provider,item.creator,item.license].filter(Boolean).join(" · "))
    link(card,"Страница источника ↗",item.url)
    if(item.license_url)link(card,"Условия лицензии ↗",item.license_url)
   }
  }catch(error){$("#summary").textContent="Поиск недоступен: "+error.message}
  finally{submit.disabled=false}
 }
 form.onsubmit=e=>{e.preventDefault();search()}
 search()
})

$("#publicSearch").onclick=()=>{
  const dialog=$("#analysis")
  if(dialog.open)return
  dialog.showModal()
  $("#summary").textContent="Введите тему исследования."
  const target=$("#references");target.replaceChildren()
  const form=add(target,"form","", "publicSearchForm")
  const input=add(form,"input");input.maxLength=300;input.required=true
  input.setAttribute("aria-label","Поисковый запрос")
  const scope=add(form,"select");scope.setAttribute("aria-label","Раздел поиска")
  for(const [value,label] of Object.entries({all:"Все разделы",web:"Веб",news:"Новости",forums:"Форумы",social:"Соцсети",research:"Научные публикации"})){
    add(scope,"option",label).value=value
  }
  const submit=add(form,"button","Найти");submit.type="submit"
  const output=add(target,"div")
  input.focus()
  form.onsubmit=async event=>{
    event.preventDefault()
    if(offline){$("#summary").textContent="Сетевой поиск отключён в локальном режиме.";return}
    submit.disabled=true
    output.replaceChildren()
    $("#summary").textContent="Проверяю подключённые источники…"
    try{
      const data=await request("search",{text:input.value,name:scope.value,offline})
      const states={needs_key:"нужен ключ",quota:"лимит запросов",access:"нет доступа",unavailable:"недоступен"}
      $("#summary").textContent=(data.items.length?"Найдено: "+data.items.length:"Совпадений нет")+"\n"+
        Object.entries(data.sources).map(([name,s])=>name+": "+(s.ok?s.count:states[s.state]||"недоступен")).join(" · ")
      for(const item of data.items){
        const card=add(output,"article","","publicResult")
        link(card,item.title,item.url)
        add(card,"small",[item.publisher,item.provider,item.date?.slice(0,10)].filter(Boolean).join(" · "))
        if(item.snippet)add(card,"p",item.snippet)
        if(item.discussion)link(card,"Связанный материал ↗",item.discussion)
        if(item.image){
          const photo=add(card,"button","Фото")
          photo.onclick=()=>{dialog.close();openMedia({name:item.title,url:item.image,kind:"image"})}
        }
      }
    }catch(error){$("#summary").textContent=error.message}
    finally{submit.disabled=false}
  }
}
