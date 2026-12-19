const wakeButton=document.querySelector('#wake')
function wake(on){
 wakeButton.classList.toggle('on',on)
 send({wake:on})
 $('#hint').textContent=on?'Включаю…':'Enter ↵'
}
wakeButton.onclick=()=>{
 if(recording)return
 if(wakeButton.classList.contains('on'))wake(false)
 else if(confirm('Включить локальное прослушивание микрофона до отключения? Команды после слова «Атлас» поступят в текущий чат.'))wake(true)
}
