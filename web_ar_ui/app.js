const $=s=>document.querySelector(s),all=s=>document.querySelectorAll(s)
const log=$('#log'),input=$('textarea'),audio=new Audio(),metrics={},canvas=$('#camera')
let hasImage=false,micRequest=0,ws,mode='fast',active,voice=false,recorder,recording=false
function add(parent,tag,text,cls=''){
 const el=document.createElement(tag);el.textContent=text;el.className=cls;parent.append(el);return el
}
function send(obj){if(ws.readyState===1)ws.send(JSON.stringify({role:$('#role').value,mode,...obj}))}
let sequence=0,playing=false
const speech=[]
function silence(){
 sequence++
 speech.length=0
 playing=false
 audio.pause()
 if(!$('#lock').open)send({mute:true})
}
function speak(text){
 silence()
 send({speak:text,sequence})
}
function playNext(){
 playing=speech.length>0
 if(!playing)return
 audio.src='data:audio/wav;base64,'+speech.shift()
 audio.play().catch(()=>{playing=false;$('#hint').textContent='Включите звук'})
}
audio.onended=playNext
function message(role,text){
 $('.welcome')?.remove()
 const el=add(log,'div','','msg '+role)
 add(el,'div',role==='user'?'ВЫ':'ATLAS','who')
 const body=add(el,'div',text)
 log.scrollTop=log.scrollHeight
 return body
}
function welcome(){
 const w=add(log,'div','','welcome')
 add(w,'div','ATLAS   /   AI','label')
 add(w,'h1','Чем могу помочь?')
 for(const [icon,title,cmd] of [['⌁','Проверить нагрузку системы','/status'],['▤','Открыть список документов','/read'],['⌘','Показать инструменты','/help']]){
 const b=add(w,'button','','suggest');add(b,'b',icon);add(b,'span',title)
 b.onclick=()=>ask(cmd)
 }
}
function ask(text){
 if(active||!text.trim()||ws.readyState!==1)return
 if(text.length>16000){message("assistant","Лимит одного запроса — 16 000 символов. Сохраните диалог в Markdown.");return}
 silence()
 message('user',text.startsWith('/yes ')?'Подтвердить':text.startsWith('/no ')?'Отклонить':text)
 active=message('assistant','Принято, выполняю…');active.dataset.wait='1'
 input.value='';send({text});$('#submit').disabled=true
}
function finish(text){
 if(active)active.textContent=text
 else message('assistant',text)
 active=null;$('#submit').disabled=false;log.scrollTop=log.scrollHeight
}
function connect(){
 ws=new WebSocket('ws://'+location.host+'/ws')
 ws.onopen=()=>send({history:true})
 ws.onclose=()=>{micRequest++;if(recording){recorder.onstop=null;endMic()}silence();$('#wake').classList.remove('on');canvas.hidden=true;$('#vision').value='off';$('#status').textContent='Нет связи';if(active)finish('Соединение потеряно');setTimeout(connect,2200)}
 ws.onmessage=({data})=>{
 const d=JSON.parse(data)
 if(d.deskId==="case-status") {
   const label=d.result?.title
   $("#openCase").textContent=label?"Кейс · "+label:"Кейс"
   return
 }
 if(d.locked||d.stop)$("#casePanel").close()
 if(d.locked){input.value='';$('#lockHint').textContent=$('#lock').open?'Проверка не пройдена':'';if(!$('#lock').open)$('#lock').showModal();log.replaceChildren()}
 if(d.locked===false&&$('#lock').open){$('#lock').close();send({history:true})}
 if('cpu' in d){
 $('footer span:last-child').textContent=d.hotkey?'CTRL + SHIFT + F12　 ■ СТОП':'Горячая клавиша занята · Стоп вверху'
 $('#status').textContent=d.online?'LM Studio в сети':'LLM недоступна'
 $('#status').style.color=d.online?'':'#ff9966'
 for(const key in metrics)metrics[key](d[key])
 }
 if(d.uploaded){message('assistant','Документ загружен: '+d.uploaded+'\nДля анализа введите /research вопрос | '+d.uploaded)}
 if(d.history){refreshCase();log.replaceChildren();for(const [r,t] of d.history)message(r,t);if(!d.history.length)welcome()}
 if(d.delta&&active){if(active.dataset.wait){active.textContent='';delete active.dataset.wait}active.textContent+=d.delta;log.scrollTop=log.scrollHeight}
 if('text' in d){
 finish(d.text)
 refreshCase()
 if(d.confirmation){
 const group=add(log.lastChild,'div','')
 for(const [label,cmd] of [['Подтвердить','/yes '],['Отклонить','/no ']])add(group,'button',label).onclick=()=>{if(!active){group.remove();ask(cmd+d.confirmation)}}
 log.scrollTop=log.scrollHeight
 }else if(voice)speak(d.text)
 }
 if(d.note){const notice=message('assistant',d.note);if(d.offerTelegram)add(notice.parentElement,'button','Подготовить Telegram').onclick=()=>ask('/telegram '+d.note);if(voice&&d.speak)speak(d.note)}
 if(d.error){if(d.channel==='chat')finish(d.error);else message('assistant',d.error);if(d.channel==='wake')$('#wake').classList.remove('on');$('#hint').textContent='Enter ↵'}
 if(d.interrupt)silence()
 if(d.wakeState)$('#hint').textContent=d.wakeState
 if(d.spoken&&!active)ask(d.spoken)
 if(d.paused&&!d.locked)$('#resume').hidden=false
 if(d.resumed)$('#resume').hidden=true
 if(d.stop){hasImage=false;canvas.getContext('2d').clearRect(0,0,640,480);micRequest++;document.querySelectorAll('.msg button').forEach(b=>b.disabled=true);$('#resume').hidden=d.locked;$('#wake').classList.remove('on');$('#hint').textContent='Enter ↵';silence();voice=false;$('#voice').classList.remove('on');if(recording){recorder.onstop=null;endMic()}if(active)finish('Остановлено');$('#vision').value='off';canvas.hidden=true}
 if(d.sound&&voice&&!recording&&sequence===d.sequence){speech.push(d.sound);if(!playing)playNext()}
 if('transcript' in d){input.value=d.transcript;$('#hint').textContent=d.transcript?'Enter ↵':'Речь не распознана'}
 if(d.frame&&!canvas.hidden)frame(d)
 if(d.off){hasImage=false;canvas.hidden=true;$('#vision').value='off'}
 }
}
function frame(d){
 const img=new Image(),ctx=canvas.getContext('2d')
 img.onload=()=>{
 if(canvas.hidden)return
 hasImage=true;ctx.drawImage(img,0,0)
 ctx.fillStyle='#ff9966';ctx.strokeStyle='#ff9966';ctx.lineWidth=3
 for(const [x,y] of d.points)ctx.fillRect(x*640,y*480,5,5)
 for(const corners of d.markers){
 drawMarker(ctx,corners)
 }
 }
 img.src='data:image/jpeg;base64,'+d.frame
 if(d.gesture){
 $('#gesture').textContent=d.gesture
 if(d.gesture==='palm_stop')send({stop:true})
 if(d.gesture==='pinch')silence()
 if(d.gesture.startsWith('swipe'))log.scrollBy({top:d.gesture.endsWith('left')?300:-300,behavior:'smooth'})
 }
}
for(const [key,label,color] of [['cpu','CPU','#ff9966'],['ram','RAM','#8dcdbc'],['disk','SSD D','#acbac9']]){
 const el=add($('#metrics'),'div','','metric'),row=add(el,'div',label),value=add(row,'b','—')
 const chart=add(el,'canvas',''),ctx=chart.getContext('2d'),values=[]
 chart.width=360;chart.height=85
 metrics[key]=n=>{
 value.textContent=n.toFixed(1)+'%'
 values.push(n);if(values.length>61)values.shift()
 ctx.clearRect(0,0,360,85);ctx.fillStyle=color;ctx.strokeStyle=color;ctx.lineWidth=2
 ctx.beginPath()
 values.forEach((v,i)=>{const x=358-(values.length-1-i)*5.9,y=81-v*.78;ctx.lineTo(x,y);ctx.globalAlpha=.24;ctx.fillRect(x,y,3,85-y);ctx.globalAlpha=1})
 ctx.stroke();ctx.fillRect(355,79-n*.78,5,5)
 }
}
setInterval(()=>$('time').textContent=new Date().toLocaleTimeString('ru'),1000)
for(const button of all('[data-page]'))button.onclick=()=>{
 const page=button.dataset.page
 all('[data-page]').forEach(b=>b.classList.toggle('on',b===button))
 $('#catalog').hidden=page!=='skills';$('#globe').hidden=page!=='home'
 $('#controls').hidden=page!=='vision';$('#scene').classList.toggle('expanded',page!=='home')
 if(page!=='vision'){$('#vision').value='off';$('#vision').onchange()}
}
$('#vision').onchange=()=>{hasImage=false;const camera=$('#vision').value;canvas.hidden=camera==='off';canvas.getContext('2d').clearRect(0,0,640,480);send({camera})}
for(const [cmd,title] of Object.entries({reader:'Листать страницу жестами в отдельном Chrome',investigate:'Исследование компании и источники',verify:'Проверка годовых показателей SEC',verifytext:'Проверка утверждения по адресу источника',geo:'Координаты, расстояние, анализ слоя',news:'Лента ТАСС, BBC и USGS',map:'Яндекс Карты',weather:'Погода в городе',media:'Управление медиаплеером',papers:'Пять статей Crossref по теме',http:'Чтение без JavaScript',pdf:'Скачать PDF в workspace',study:'Исследовать веб-источники',browse:'Изолированный Chrome или Brave',export:'Отчёт в DOCX, Markdown, JSON или CSV',plot:'График из CSV',draft:'Черновик на основе публикаций X',publish:'Публикация в X с подтверждением',status:'Ресурсы компьютера',read:'Файл из workspace',research:'Тема | файл.pdf | файл.docx',write:'Файл и текст с новой строки',dev:'status, diff, log, lint, test, code',win:'Открой, сверни или разверни приложение',web:'Чтение HTTPS-страницы',search:'Поиск в интернете',recall:'Поиск по истории',telegram:'Сообщение владельцу',x:'Поиск публикаций'})){
 const b=add($('#list'),'button','');add(b,'b','/'+cmd);add(b,'span',title)
 b.onclick=()=>{input.value='/'+cmd+' ';input.focus()}
}
for(const b of all('[data-mode]'))b.onclick=()=>{
 if(active)return
 mode=b.dataset.mode
 all('[data-mode]').forEach(el=>el.classList.toggle('on',el===b))
 $('#model').textContent=mode==='smart'?'Облако → локальная':mode==='deep'?'Расширенная локальная':'Лёгкая локальная'
 send({history:true})
}
$('#role').onchange=()=>{if(active)send({stop:true});send({history:true})}
$('#save').onclick=()=>{
 const report=[...log.querySelectorAll('.msg')].map(el=>el.innerText).join('\n\n')
 if(!report)return
 const format=$('#format').value
 if(format!=='md'){ask('/export ATLAS-'+Date.now()+'.'+format+'\n'+report);return}
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([log.innerText],{type:'text/markdown'}));a.download='ATLAS.md';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),500)}
$('form').onsubmit=e=>{e.preventDefault();ask(input.value)}
input.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();ask(input.value)}}
$('#help').onclick=()=>$('[data-page=skills]').click()
$('#voice').onclick=()=>{voice=!voice;$('#voice').classList.toggle('on',voice);silence()}
$('#stop').onclick=()=>send({stop:true})
function endMic(){recorder.stop();recorder.stream.getTracks().forEach(t=>t.stop());recording=false;$('#mic').classList.remove('on')}
$('#mic').onclick=async()=>{
 if($('#wake').classList.contains('on'))wake(false);if(recording){endMic();return}
 silence()
 try{
 const request=++micRequest
 const stream=await navigator.mediaDevices.getUserMedia({audio:true})
 if(request!==micRequest||ws.readyState!==1){stream.getTracks().forEach(t=>t.stop());return}
 recorder=new MediaRecorder(stream)
 const chunks=[]
 recorder.ondataavailable=e=>chunks.push(e.data)
 recorder.onstop=()=>{
 $('#hint').textContent='Распознаю…'
 const reader=new FileReader()
 reader.onload=()=>send({audio:reader.result.split(',')[1]})
 reader.readAsDataURL(new Blob(chunks))
 }
 recorder.start();recording=true;$('#mic').classList.add('on');$('#hint').textContent='Нажмите для остановки'
 const current=recorder;setTimeout(()=>{if(current===recorder&&recording)endMic()},60000)
 }catch{recorder?.stream.getTracks().forEach(t=>t.stop());$('#hint').textContent='Нет доступа к микрофону'}
}
$('#resume').onclick=()=>send({resume:true})
$('#face').onclick=()=>{if(confirm('Включить камеру для локальной проверки лица?'))send({face:true})}
$('#unlock').onclick=()=>{send({pin:$('#pin').value});$('#pin').value=''}
$('#lock').oncancel=e=>e.preventDefault()
$('#snap').onclick=()=>{
 if(canvas.hidden||active||!hasImage)return
 if(!confirm(mode==='smart'?'Разрешить отправку кадра в облачную модель?':'Обработать кадр локальной моделью?'))return
 active=message('assistant','Анализирую кадр…')
 send({snapshot:canvas.toDataURL('image/jpeg').split(',')[1]})
}
connect()

function refreshCase(){
  send({id:"case-status",desk:{op:"case_status",mode,role:$("#role").value}})
}
$("#openCase").onclick=()=>{
  $("#caseFrame").src="/case.html?"+new URLSearchParams({mode,role:$("#role").value})
  $("#casePanel").showModal()
}
$("#closeCase").onclick=()=>$("#casePanel").close()
$("#casePanel").addEventListener("close",()=>$("#caseFrame").removeAttribute("src"))

$("#caseBriefing").onclick=()=>{
  $("#casePanel").close()
  ask("/background /briefing")
}
