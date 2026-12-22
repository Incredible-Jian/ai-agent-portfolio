const colors={'api-01':'#3556d7','web-02':'#07887c','db-03':'#9960d2'}
const metrics={cpu:'CPU',memory:'内存',disk:'磁盘'}
const orders={peak:'峰值',average:'均值',breach:'超限点数'}
let current=null
const nice=t=>t.slice(5)
const pct=x=>Number(x.toFixed(2))+'%'
function plot(){
  if(!current||$('result').hidden)return
  const {data,plan}=current,svg=$('plot')
  const w=svg.clientWidth,h=svg.clientHeight, left=36,right=w-14,bottom=h-24
  const count=data.series[0].points.length
  const x=i=>left+i*(right-left)/(count-1),y=n=>bottom-(bottom-10)*n/100
  svg.setAttribute('viewBox','0 0 '+w+' '+h)
  let html=''
  for(const tick of [0,25,50,75,100]){
    html+='<path stroke="#e4eaf4" d="M'+left+' '+y(tick)+' H'+right+'"/><text x="0" y="'+(y(tick)+4)+'" font-size="11" fill="#687892">'+tick+'%</text>'
  }
  const steps=w<460?3:6
  for(let i=0;i<=steps;i++){
    const idx=Math.round(i*(count-1)/steps)
    const when=data.series[0].points[idx][0]
    const label=plan.hours>24?when.slice(5,10):when.slice(-5)
    html+='<text x="'+x(idx)+'" y="'+(h-3)+'" text-anchor="'+(i===0?'start':i===steps?'end':'middle')+'" font-size="11" fill="#687892">'+label+'</text>'
  }
  const limit=y(plan.threshold)
  html+='<path d="M'+left+' '+limit+' H'+right+'" stroke="#df7739" stroke-dasharray="5 5"/>'
  for(const s of data.series){
    const d=s.points.map((p,i)=>(i?'L':'M')+x(i)+' '+y(p[1])).join(' ')
    html+='<path d="'+d+'" stroke="'+colors[s.host]+'" stroke-width="2" fill="none" stroke-linejoin="round"/>'
  }
  html+='<path id="cursor" d="M0 8V'+bottom+'" stroke="#6379a3" stroke-dasharray="3 3" visibility="hidden"/>'
  svg.innerHTML=html
  const info=()=>{$('hover').textContent='移动到曲线上查看时间与各主机的区间峰值。';$('cursor').setAttribute('visibility','hidden')}
  svg.onpointermove=e=>{
    const pos=e.clientX-svg.getBoundingClientRect().left
    const i=Math.max(0,Math.min(count-1,Math.round((pos-left)/(right-left)*(count-1))))
    $('cursor').setAttribute('visibility','visible')
    $('cursor').setAttribute('transform','translate('+x(i)+' 0)')
    $('hover').textContent=nice(data.series[0].points[i][0])+'　'+data.series.map(s=>s.host+' '+pct(s.points[i][1])).join('　')
  }
  svg.onpointerleave=info
  info()
}
function render(r){
  if(r.error){
    $('result').hidden=true
    $('error').hidden=false
    $('error').textContent=r.error
    return
  }
  current=r
  $('result').hidden=false
  $('error').hidden=true
  const {data,plan}=r
  $('scope').textContent=data.start+' 至 '+data.end+'　·　'+data.sample_count.toLocaleString()+' 条采样　·　按'+orders[plan.order]+'排序'
  $('answer').textContent=r.answer
  $('metric').textContent=metrics[plan.metric]+' 使用率'
  $('resolution').textContent='每 '+data.bucket_minutes+' 分钟取峰值'
  $('legend').innerHTML=data.series.map(s=>'<span><i class="dot" style="color:'+colors[s.host]+'"></i>'+esc(s.host)+'</span>').join('')+'<span style="color:#b05623">┄ 阈值 '+plan.threshold+'%</span>'
  $('stats').innerHTML=data.stats.map(s=>'<tr><td>'+esc(s.host)+'</td><td>'+pct(s.peak)+'</td><td>'+pct(s.average)+'</td><td>'+s.breach+'</td></tr>').join('')
  $('count').textContent=r.windows.length+' 个窗口'
  $('windows').innerHTML=r.windows.map(s=>'<div class="event"><div class="between"><b>'+esc(s.host)+'</b><b>'+pct(s.peak)+'</b></div><small>'+nice(s.start)+' 至 '+(s.start.slice(0,10)===s.until.slice(0,10)?s.until.slice(-5):nice(s.until))+'　·　'+s.count+' 次</small></div>').join('')||'<p>没有连续 3 次超限的记录。</p>'
  $('rule').textContent='同一主机连续至少 3 次超过 '+plan.threshold+'% 才计入。窗口含起点、不含终点，单次尖峰仅计入超限点数。'
  $('mode').textContent=r.mode
  $('trace').innerHTML=r.trace.map((s,i)=>'<div><i>0'+(i+1)+'</i>'+esc(s)+'</div>').join('')
  $('audit').innerHTML=r.audit.map(a=>'<pre>'+esc(a.sql)+'\n\n'+esc(JSON.stringify(a.params))+'</pre>').join('')
  plot()
}
function run(){
  return busy($('ask'),async()=>{
    const q=$('question').value.trim()
    const response=await api('ask',{question:q,previous:current?.plan||null,cloud:$('cloud').checked})
    render({...response,question:q})
  },'分析中…')
}
$('search').onsubmit=e=>{e.preventDefault();run()}
document.querySelectorAll('.examples button').forEach(b=>b.onclick=()=>{
  if($('ask').disabled)return
  $('question').value=b.textContent
  run()
})
$('export').onclick=()=>{
 const {question,answer,audit,windows,plan,data}=current
 download('云资源分析记录.md','# '+question+'\n\n模拟数据 · '+data.start+' 至 '+data.end+'\n\n'+answer+
  '\n\n## 统计结果\n\n主机 | 峰值 | 均值 | 超限点数\n---|---|---|---\n'+data.stats.map(s=>[s.host,pct(s.peak),pct(s.average),s.breach].join(' | ')).join('\n')+
  '\n\n## 连续超限窗口（大于 '+plan.threshold+'%）\n\n'+(windows.map(w=>'- '+w.host+'　'+w.start+' 至 '+w.until+'，峰值 '+pct(w.peak)).join('\n')||'无')+
  '\n\n## 可复核的查询\n\n'+audit.map(a=>'    '+a.sql+'\n    '+JSON.stringify(a.params)).join('\n\n'))
}
window.addEventListener('resize',plot)
api('config').then(c=>modelSwitch(c.configured,'将问题和查询条件发送到模型'))
run()
