const $ = selector => document.querySelector(selector)
const tabs = ["records","graph","timeline","map"]
const scope = new URLSearchParams(location.search)
const ws = new WebSocket("ws://" + location.host + "/ws")
let id = 0, data = null, selected = "records", map, markers, baseLayer

function add(parent, tag, text = "") {
  const element = document.createElement(tag)
  element.textContent = text
  parent.append(element)
  return element
}

function review(parent, label, rows, render) {
  add(parent, "h2", label)
  if (!rows.length) add(parent, "p", "Пока пусто")
  for (const row of rows) render(add(parent, "article"), row)
}

function references(card, ids) {
  for (const item of data.evidence.filter(entry => ids.includes(entry.id))) {
    const details = add(card, "details")
    add(details, "summary", item.page_title || item.source_kind || "Источник")
    add(details, "blockquote", item.quote)
    if (/^https:\/\//i.test(item.source_url || "")) {
      const link = add(details, "a", "Открыть источник ↗")
      link.href = item.source_url
      link.target = "_blank"
      link.rel = "noopener noreferrer"
    }
    add(details,"small",item.run_id)
  }
}

function renderRecords() {
  const target = $("#records")
  target.replaceChildren()
  review(target,"Сущности",data.nodes,(card,node)=>{
    card.id = "record-" + node.id
    add(card,"strong",node.label)
    add(card,"p",node.type + " · " + node.id)
  })
  review(target,"Утверждения",data.claims,(card,item)=>{
    add(card,"strong",item.statement)
    add(card,"p",item.status+" · "+item.id)
    references(card,item.evidence_ids)
  })
  review(target,"Гипотезы",data.hypotheses,(card,item)=>{
    add(card,"strong",item.statement)
    add(card,"p",item.status+" · "+item.confidence.toFixed(2))
    add(card,"small","За: "+item.for_ids.join(", ")+" · против: "+item.against_ids.join(", "))
  })
  review(target,"Сводки",data.briefings||[],(card,item)=>{
    const entry=add(card,"details")
    add(entry,"summary",(item.task||"Сводка")+" · "+item.status)
    add(entry,"small",item.created_at+" · "+item.id)
    add(entry,"p",item.report).className="case-report"
  })
  review(target,"Заметки",data.memories,(card,item)=>add(card,"p",item.content))
}

function renderGraph() {
  const target=$("#graph")
  target.replaceChildren()
  const nodes=data.nodes.slice(0,60)
  const canvas=add(target,"canvas")
  const width=Math.max(320,target.clientWidth), height=440
  canvas.width=width
  canvas.height=height
  const ctx=canvas.getContext("2d")
  const coords=new Map(nodes.map((node,i)=>{
    const angle=2*Math.PI*i/Math.max(1,nodes.length)-Math.PI/2
    return [node.id,[width/2+Math.cos(angle)*(width/2-86), height/2+Math.sin(angle)*171]]
  }))
  for(const edge of data.edges){
    const from=coords.get(edge.source_id), to=coords.get(edge.target_id)
    if(!from||!to)continue
    ctx.strokeStyle=edge.status==="disputed"?"#ff875d":"#547478"
    ctx.beginPath()
    ctx.moveTo(...from)
    ctx.lineTo(...to)
    ctx.stroke()
  }
  ctx.font="12px system-ui"
  ctx.textAlign="center"
  for(const node of nodes){
    const [x,y]=coords.get(node.id)
    ctx.fillStyle="#81c8c0"
    ctx.fillRect(x-4,y-4,8,8)
    ctx.fillStyle="#eef5f5"
    ctx.fillText(node.label.slice(0,26),x,y-10)
  }
  if(data.nodes.length>nodes.length)add(target,"p","На схеме показаны первые 60 объектов. Полный список связей расположен ниже.")
  const labels=new Map(data.nodes.map(node=>[node.id,node.label]))
  review(target,"Связи",data.edges,(card,edge)=>{
    add(card,"strong",labels.get(edge.source_id)+" → "+labels.get(edge.target_id))
    add(card,"p",edge.relation_type+" · "+edge.status+" · "+edge.id)
    references(card,edge.evidence_ids)
  })
}

async function renderMap(){
  if (!map) {
    map=L.map("map").setView([30, 25],2)
    markers=L.layerGroup().addTo(map)
    fetch("world.json").then(response=>response.json()).then(world=>{
      baseLayer=L.geoJSON(world,{interactive:false,style:{color:"#42585a",fillColor:"#253536",weight:1,fillOpacity:.8}}).addTo(map)
      baseLayer.bringToBack()
    }).catch(()=>{})
  }
  markers.clearLayers()
  const points=[]
  for(const feature of data.geojson.features){
    const [lon,lat]=feature.geometry.coordinates
    points.push([lat,lon])
    const popup=document.createElement("div")
    add(popup,"strong",feature.properties.label)
    const button=add(popup,"button","Карточка")
    button.onclick=()=>{show("records");document.getElementById("record-"+feature.properties.id)?.scrollIntoView()}
    L.circleMarker([lat,lon],{radius:7,color:"#81c8c0",className:"case-point"}).addTo(markers).bindPopup(popup)
  }
  map.invalidateSize()
  if(points.length)map.fitBounds(points,{padding:[25,25],maxZoom:7})
}

function show(tab){
  selected=tab
  for(const name of tabs){
    $("#"+name).hidden=name!==tab
    document.querySelector(`[data-tab="${name}"]`).setAttribute("aria-pressed",String(name===tab))
  }
  if(!data)return
  if(tab==="records")renderRecords()
  if(tab==="graph")renderGraph()
  if(tab==="map")renderMap()
  if(tab==="timeline"){
    const target=$("#timeline")
    target.replaceChildren()
    review(target,"События",data.timeline,(card,item)=>{
      add(card,"time",item.date)
      add(card,"p",item.label)
    })
  }
}

function request(){
  if(ws.readyState!==WebSocket.OPEN)return
  ws.send(JSON.stringify({id:++id,desk:{op:"case",mode:scope.get("mode")||"fast",role:scope.get("role")||"atlas",as_of:$("#date").value}}))
}
ws.onmessage=event=>{
  const response=JSON.parse(event.data)
  if(response.locked||response.paused||response.stop)return reset("Доступ к кейсу приостановлен")
  if(response.locked===false||response.resumed)request()
  if(response.deskId!==id)return
  if(response.error)return reset(response.error)
  data=response.result
  if(!data)return reset("Откройте кейс в чате командой /case open название")
  $("#title").textContent=data.case.title
  $("#notice").textContent=data.members.length+" сущностей · "+data.claims.length+" утверждений"
  $("#workspace").hidden=false
  show(selected)
}
function reset(text){
  data=null
  $("#workspace").hidden=true
  $("#title").textContent="Кейс"
  $("#notice").textContent=text
  for(const tab of tabs)if(tab!=="map")$("#"+tab).replaceChildren()
  if(markers)markers.clearLayers()
}
ws.onclose=()=>reset("Соединение с ATLAS закрыто")
$("#reload").onclick=request
$("#date").onchange=request
for(const button of document.querySelectorAll("[data-tab]"))button.onclick=()=>show(button.dataset.tab)
