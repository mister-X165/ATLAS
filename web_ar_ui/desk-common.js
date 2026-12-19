export const $ = selector => document.querySelector(selector)
export function add(parent,tag,text="",cls=""){
  const element=parent.ownerDocument.createElement(tag)
  element.textContent=text
  element.className=cls
  parent.append(element)
  return element
}
export function button(parent,label,action,title=""){
  const b=add(parent,"button",label)
  b.type="button"
  b.title=title
  b.onclick=action
  return b
}
let timeout
export function notify(message){
  const box=$("#notice")
  box.textContent=message
  box.hidden=false
  clearTimeout(timeout)
  timeout=setTimeout(()=>box.hidden=true,5200)
}
export function link(parent,label,url){
  if(!/^https:\/\//i.test(url))return
  const a=add(parent,"a",label)
  a.href=url
  a.target="_blank"
  a.rel="noopener noreferrer"
  return a
}
export const formatTime=seconds=>seconds?new Date(seconds*1000).toLocaleTimeString("ru",{hour:"2-digit",minute:"2-digit"}):"—"
export const formatPoint=point=>point.lat.toFixed(5)+", "+point.lng.toFixed(5)
export function showView(name){
  $("main").dataset.view=name
  $("main").classList.remove("full")
  for(const b of document.querySelectorAll("[data-tab]"))b.classList.toggle("current",b.dataset.tab===name)
  window.dispatchEvent(new Event("resize"))
}
export function connection(onReady,onStop){
  const pending=new Map()
  let ws,serial=0,ready=false
  const block=$("#block")
  block.oncancel=e=>e.preventDefault()
  function pause(text,canResume=false){
    ready=false
    for(const item of pending.values()){
      clearTimeout(item.timer)
      item.reject(new Error(text))
    }
    pending.clear()
    onStop()
    $("#blockTitle").textContent=text
    $("#blockBody").textContent=canResume?"Обновления и воспроизведение приостановлены.":"Для работы нужен активный сеанс ATLAS."
    $("#restore").hidden=!canResume
    $("#linkState").textContent="Пауза"
    for(const d of document.querySelectorAll("dialog[open]"))if(d!==block)d.close()
    if(!block.open)block.showModal()
  }
  function connect(){
    ws=new WebSocket("ws://"+location.host+"/ws")
    ws.onclose=()=>{
      pause("Нет связи с ATLAS")
      setTimeout(connect,2400)
    }
    ws.onmessage=event=>{
      const data=JSON.parse(event.data)
      if(data.locked){pause("ATLAS заблокирован");return}
      if(data.stop||data.paused){pause("Остановлено",true);return}
      if((data.locked===false||data.resumed)&&!ready){
        block.close()
        ready=true
        $("#linkState").textContent="Подключено"
        onReady()
      }
      if(data.cpu!==undefined)$("#system").textContent="CPU "+data.cpu.toFixed(0)+"%　 RAM "+data.ram.toFixed(0)+"%"
      if(data.deskId!==undefined){
        const item=pending.get(data.deskId)
        if(!item)return
        pending.delete(data.deskId)
        clearTimeout(item.timer)
        if(data.error)item.reject(new Error(data.error))
        else item.resolve(data.result)
      }
    }
  }
  $("#halt").onclick=()=>ws.send(JSON.stringify({stop:true}))
  $("#restore").onclick=()=>ws.send(JSON.stringify({resume:true}))
  connect()
  return (op,params={})=>new Promise((resolve,reject)=>{
    if(!ready||ws.readyState!==1){reject(new Error("Нет подключения к ATLAS"));return}
    const id=++serial
    const timer=setTimeout(()=>{
      pending.delete(id)
      reject(new Error("Превышено время ожидания"))
    },op==="brief"?220000:45000)
    pending.set(id,{resolve,reject,timer})
    ws.send(JSON.stringify({id,desk:{op,...params}}))
  })
}
