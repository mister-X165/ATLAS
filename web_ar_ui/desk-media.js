import {$,add,button,notify} from "./desk-common.js"
const windows=new Set()
const chosen=new Map()
let files=[],request,active=false,offline=false,polling=false,layer=120
const viewerStyle=`
.viewer{display:grid;grid-template-rows:46px minmax(0,1fr) 42px;box-sizing:border-box;min-width:280px;min-height:210px;background:#0b0f12;border:1px solid #46565e;color:#f1f3f2;border-radius:8px;overflow:hidden;font:13px 'Segoe UI',sans-serif;box-shadow:0 10px 45px #0007}
.viewer.floating{position:fixed;resize:both;width:min(560px,94vw);height:min(400px,78vh);max-width:98vw;max-height:96vh}
.viewer .topline,.viewer .bottomline{display:flex;align-items:center;gap:7px;padding:7px 10px;background:#171f23}
.viewer .topline{touch-action:none}
.viewer.floating .topline{cursor:move}
.viewer .screen{position:relative;overflow:hidden;display:grid;place-items:center}
.viewer img,.viewer video{width:100%;height:100%;position:absolute;inset:0;object-fit:contain}
.viewer button,.viewer select{background:#273238;border:1px solid #38484f;color:#ecf0ef;padding:5px 8px;border-radius:4px;cursor:pointer;font-size:12px;width:auto}
.viewer button:hover{color:#ffa474}
.viewer .labelText,.viewer .state{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex:1;min-width:0}
.viewer .state{font:11px Consolas;color:#a9cac8}
.viewer .bad{color:#f2aa77}`
add(document.head,"style",viewerStyle)
function drag(panel,handle){
  panel.onpointerdown=()=>panel.style.zIndex=++layer
  handle.onpointerdown=e=>{
    if(e.target.closest("button"))return
    const dx=e.clientX-panel.offsetLeft,dy=e.clientY-panel.offsetTop
    handle.setPointerCapture(e.pointerId)
    handle.onpointermove=event=>{
      panel.style.left=Math.max(0,Math.min(innerWidth-panel.offsetWidth,event.clientX-dx))+"px"
      panel.style.top=Math.max(0,Math.min(innerHeight-52,event.clientY-dy))+"px"
    }
    handle.onlostpointercapture=()=>handle.onpointermove=null
  }
}
function show(entry,detached=false){
  if(!active)return
  if(entry.url&&offline){notify("Для медиа по ссылке отключите локальный режим");return}
  let popup=null
  if(detached){
    popup=window.open("","_blank","popup=yes,width=780,height=520")
    if(!popup){notify("Браузер заблокировал новое окно");return}
  }
  const doc=popup?.document||document
  if(popup){
    doc.title=entry.name+" · ATLAS"
    doc.body.style.cssText="margin:0;background:#0b0f12"
    add(doc.head,"style",viewerStyle)
  }
  const panel=add(doc.body,"div","","viewer"+(popup?"":" floating"))
  if(popup)panel.style.height="100dvh"
  else{
    panel.style.zIndex=++layer
    panel.style.left=Math.max(5,Math.min(innerWidth-570,innerWidth*.16+windows.size%6*36))+"px"
    panel.style.top=Math.max(9,Math.min(innerHeight-330,90+windows.size%6*32))+"px"
  }
  const top=add(panel,"div","","topline")
  const label=add(top,"span",entry.name,"labelText")
  label.title=entry.name
  const screen=add(panel,"div","","screen")
  const bottom=add(panel,"div","","bottomline")
  const state=add(bottom,"span","Загрузка…","state")
  const interval=add(bottom,"select")
  interval.setAttribute("aria-label","Обновление медиа")
  for(const [value,title] of [[0,"Вручную"],[5,"5 с"],[15,"15 с"],[60,"1 мин"],[300,"5 мин"]]){
    const option=add(interval,"option",title)
    option.value=value
  }
  interval.value=entry.url?(entry.kind==="video"?0:60):entry.file&&!entry.handle?0:5
  if(entry.file&&!entry.handle)interval.disabled=true
  let version=null,shown=null,objectUrl=null,timer,disposed=false,busy=false
  const view={close,entry}
  windows.add(view)
  function close(){
    if(disposed)return
    disposed=true
    clearTimeout(timer)
    windows.delete(view)
    if(shown?.tagName==="VIDEO")shown.pause()
    if(objectUrl)URL.revokeObjectURL(objectUrl)
    panel.remove()
    if(popup&&!popup.closed)popup.close()
  }
  if(popup)popup.addEventListener("pagehide",close,{once:true})
  else{
    drag(panel,top)
    button(top,"↗",()=>{if(show(entry,true))close()},"Отдельное окно")
  }
  button(top,"✕",close,"Закрыть")
  function schedule(){
    clearTimeout(timer)
    if(!disposed&&Number(interval.value)>0)timer=setTimeout(()=>refresh(false),Number(interval.value)*1000)
  }
  interval.onchange=schedule
  function status(text,bad=false){
    state.textContent=text
    state.title=text
    state.classList.toggle("bad",bad)
  }
  async function refresh(force){
    if(busy||disposed)return
    if(popup?.closed){close();return}
    busy=true
    let freshUrl=null
    try{
      let src,next
      if(entry.token){
        const item=files.find(f=>f.token===entry.token)
        if(!item)throw new Error("Файл временно недоступен")
        next=item.version
        src="/asset/"+entry.token+"/"+encodeURIComponent(item.name)+"?v="+next
      }else if(entry.url){
        const remote=new URL(entry.url)
        if(version!==null)remote.searchParams.set("_atlas",Date.now())
        src=remote.href
        next=Date.now()
      }else{
        const file=entry.handle?await entry.handle.getFile():entry.file
        next=file.lastModified+"-"+file.size
        if(force||next!==version)src=freshUrl=URL.createObjectURL(file)
      }
      if(!force&&next===version){status("Проверено "+new Date().toLocaleTimeString("ru"));return}
      if(disposed)return
      const video=entry.kind==="video"
      const element=doc.createElement(video?"video":"img")
      element.referrerPolicy="no-referrer"
      if(video){element.controls=true;element.playsInline=true;element.preload="auto"}
      else element.alt=entry.name
      await new Promise((resolve,reject)=>{
        const timeout=setTimeout(()=>reject(new Error("Истекло время загрузки")),30000)
        element[video?"onloadeddata":"onload"]=()=>{clearTimeout(timeout);resolve()}
        element.onerror=()=>{clearTimeout(timeout);reject(new Error("Проверьте формат или доступ к источнику"))}
        element.src=src
      })
      if(disposed)return
      const resume=video&&shown&&!shown.paused
      if(video&&shown){
        element.volume=shown.volume
        element.muted=shown.muted
        element.playbackRate=shown.playbackRate
        if(Number.isFinite(element.duration)&&shown.currentTime<element.duration)element.currentTime=shown.currentTime
        shown.pause()
      }
      screen.replaceChildren(element)
      if(objectUrl)URL.revokeObjectURL(objectUrl)
      objectUrl=freshUrl;freshUrl=null
      version=next;shown=element
      if(resume)element.play().catch(()=>status("Нажмите воспроизведение"))
      status((entry.file&&!entry.handle?"Копия · ":"Обновлено ")+new Date().toLocaleTimeString("ru"))
    }catch(error){status(error.message,true)}
    finally{
      if(freshUrl)URL.revokeObjectURL(freshUrl)
      busy=false
      schedule()
    }
  }
  button(bottom,"↻",async()=>{if(entry.token)await poll();refresh(true)},"Обновить")
  refresh(true)
  return view
}
function list(){
  const entries=[...files,...chosen.values()]
  $("#mediaCount").textContent=entries.length
  $("#mediaHelp").hidden=entries.length>0
  const container=$("#library")
  container.replaceChildren()
  for(const item of entries){
    const row=add(container,"div","","asset")
    add(row,"em",item.kind==="video"?"▶":"▧")
    const open=button(row,item.name,()=>show(item),item.name)
    open.className="openAsset"
    button(row,"↗",()=>show(item,true),"Открыть отдельно")
    if(!item.token)button(row,"×",()=>{chosen.delete(item.id);list()},"Убрать из списка")
  }
}
async function poll(){
  if(polling||!active)return
  polling=true
  try{
    const latest=await request("library")
    if(!active)return
    const signature=rows=>rows.map(item=>item.token).join()
    const changed=signature(files)!==signature(latest)
    files=latest
    if(changed)list()
  }catch(error){if(active)notify(error.message)}
  finally{polling=false}
}
setInterval(poll,4000)
function register(entry){
  entry.id=crypto.randomUUID()
  chosen.set(entry.id,entry)
  list();show(entry)
}
function fileEntry(file,handle){
  if(!file.type.match(/^(image|video)\//)){notify("Поддерживаются фото и видео");return}
  register({file,handle,name:file.name,kind:file.type.split("/")[0]})
}
$("#openMedia").onclick=async()=>{
  if(!window.showOpenFilePicker){$("#fileMedia").click();return}
  try{
    const handles=await window.showOpenFilePicker({multiple:true,types:[{description:"Фото и видео",accept:{"image/*":[".png",".jpg",".jpeg",".webp",".gif"],"video/*":[".mp4",".webm",".mov"]}}]})
    for(const handle of handles)fileEntry(await handle.getFile(),handle)
  }catch(error){if(error.name!=="AbortError")$("#fileMedia").click()}
}
$("#fileMedia").onchange=e=>{
  for(const file of e.target.files)fileEntry(file)
  e.target.value=""
}
$("#addUrl").onclick=()=>$("#urlDialog").showModal()
$("#cancelUrl").onclick=()=>$("#urlDialog").close()
$("#urlForm").onsubmit=e=>{
  e.preventDefault()
  try{
    const url=new URL($("#mediaUrl").value)
    if(url.protocol!=="https:"||url.username||url.password)throw new Error()
    $("#urlDialog").close()
    register({name:url.hostname+url.pathname,url:url.href,kind:$("#mediaKind").value})
    $("#mediaUrl").value=""
  }catch{notify("Введите прямую HTTPS-ссылку")}
}
window.addEventListener("pagehide",stopMedia)
export function stopMedia(){
  active=false
  for(const view of [...windows])view.close()
  chosen.clear();files=[];list()
}
export function mediaMode(value){
  offline=value
  $("#addUrl").disabled=offline
  if(offline)for(const view of [...windows])if(view.entry.url)view.close()
}
export function initMedia(rpc){
  request=rpc;active=true;poll()
}
export const openMedia=entry=>show(entry)
