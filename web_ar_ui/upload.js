const uploadButton=document.createElement('button')
uploadButton.type='button'
uploadButton.textContent='📎'
uploadButton.title='Загрузить документ'
const uploadInput=document.createElement('input')
uploadInput.type='file'
uploadInput.hidden=true
uploadInput.accept='.pdf,.docx,.txt,.md,.csv,.json'
document.querySelector('.actions').prepend(uploadButton,uploadInput)
uploadButton.onclick=()=>uploadInput.click()
uploadInput.onchange=()=>{
 const file=uploadInput.files[0]
 if(!file)return
 if(file.size>8000000){message('assistant','Максимальный размер документа — 8 МБ');return}
 const reader=new FileReader()
 reader.onload=()=>send({upload:{name:file.name,data:reader.result.split(',')[1]}})
 reader.readAsDataURL(file)
 uploadInput.value=''
}
const originalConnect=connect
