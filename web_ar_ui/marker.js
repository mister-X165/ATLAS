function drawMarker(ctx,marker){
 const {base,top,id}=marker
 function outline(points){
  ctx.beginPath()
  for(const [x,y] of points)ctx.lineTo(x,y)
  ctx.closePath()
  ctx.stroke()
 }
 ctx.save()
 ctx.lineWidth=2
 ctx.strokeStyle='#ff9a6b'
 outline(base)
 outline(top)
 ctx.fillStyle='#ff976644'
 ctx.fill()
 base.forEach(([x,y],i)=>{ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(...top[i]);ctx.stroke()})
 ctx.fillStyle='white'
 ctx.font='14px Consolas'
 ctx.fillText('#'+id+'  CPU '+document.querySelector('.metric b').textContent,top[0][0],top[0][1]-8)
 ctx.restore()
}
