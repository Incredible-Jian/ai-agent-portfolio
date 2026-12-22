const demo = {
  jd:'AI 应用开发实习生\n熟悉 Python 与 FastAPI，能够开发 RAG 应用，了解向量检索及模型评测。熟悉 LangChain、LangGraph，有 Docker 部署经验优先。',
  resume:'课程项目 · 校园资料问答（示例）\n使用 Python 和 FastAPI 开发课程资料问答服务，支持按课程检索文档。\n基于 LangChain 搭建 RAG 流程，接入向量检索并返回原文段落。\n整理了 30 条常见问题，编写脚本计算检索召回率。\n技术学习：LangGraph、Git。'
}
const labels={strong:'有实践描述',weak:'仅提及',missing:'缺少证据'}
let job, timer, revision=0
const input=()=>({jd:$('jd').value.trim(),resume:$('cv').value.trim(),cloud:$('cloud').checked})
function renderMatrix({rows,facts}){
  const n=rows.length,a=rows.filter(r=>r.status==='strong').length,b=rows.filter(r=>r.status==='weak').length
  const ratio=x=>n?100*x/n:0
  $('summary').innerHTML='<div class="ring" style="background:conic-gradient(#0a7968 '+ratio(a)+'%,#e8ab58 0 '+ratio(a+b)+'%,#d9e5e2 0)"><div><strong>'+a+' / '+n+'</strong><small>实践覆盖</small></div></div>'+
    '<div class="legend">'+Object.keys(labels).map((k,i)=>'<div class="between"><span class="flex '+k+'"><i class="dot"></i>'+labels[k]+'</span><b>'+[a,b,n-a-b][i]+'</b></div>').join('')+'</div>'
  $('matrix').innerHTML=rows.map(r=>'<details><summary>'+esc(r.skill)+'<span class="tag '+r.status+'">'+labels[r.status]+'</span></summary>'+
    (r.ids.length?r.ids.map(id=>'<p>#'+id+'　'+esc(facts.find(f=>f.id===id).text)+'</p>').join(''):'<p>没有匹配原文。如果有相关实践，可在核对时补充。</p>')+'</details>').join('')||'<p class="note">请在岗位描述中输入具体技术，如 Python、RAG 或 LangGraph。</p>'
}
function preview(){
  const version=++revision
  clearTimeout(timer)
  $('jdLen').textContent=$('jd').value.length+' / 6000'
  $('cvLen').textContent=$('cv').value.length+' / 18000'
  timer=setTimeout(async()=>{
    const v=input()
    const data=v.jd.length>=2&&v.resume.length>=2?await api('preview',v):{rows:[],facts:[]}
    if(version===revision)renderMatrix(data)
  },200)
}
function stage(n){
  revision++
  clearTimeout(timer)
  ;['edit','review','done'].forEach((id,i)=>$(id).hidden=i!==n)
  document.querySelectorAll('.steps span').forEach((el,i)=>el.classList.toggle('current',i===n))
  $('headline').textContent=['把岗位要求，落到真实经历上','逐条核对，留下你能讲清的经历','带上证据，准备面试'][n]
  $('sub').textContent=['对照岗位描述，找出有实践支撑的技能和还需要补充的细节。','已保存核对进度。刷新页面也能回到当前步骤。','可直接复制项目描述，或导出包含原文和追问的准备稿。'][n]
  $('status').textContent=['实时预览','待确认','原始材料'][n]
  $('prompts').hidden=n!==2
  window.scrollTo(0,0)
}
function fill(data){
  $('cv').value=data.resume
  $('jd').value=data.jd
  preview()
}
const chosen=()=>[...document.querySelectorAll('#facts input:checked')].map(e=>Number(e.value))
function selection(){
  $('count').textContent='已选 '+chosen().length+' 条原文'+($('extra').value.trim()?' · 补充 1 条':'')
}
function render(data){
  job=data
  localStorage.setItem('ink.current',data.key)
  stage(job.pending?1:2)
  renderMatrix(job)
  if(job.pending){
    $('facts').innerHTML=job.facts.map(f=>'<label class="evidence"><input type="checkbox" value="'+f.id+'"><div>'+esc(f.text)+'<span class="note">#'+f.id+'　'+esc(f.skills.join(' · '))+(f.candidate?'　语义候选，不计入技能覆盖':f.strong?'':'　仅提及，请谨慎确认')+'</span>'+
      (f.related?'<span class="note strong">相关要求　'+esc(f.related)+'　·　余弦相似度 '+f.similarity+'</span>':'')+'</div></label>').join('')||'<p>没有找到直接对应的经历，可返回修改或手动补充。</p>'
    $('extra').value=''
    selection()
  }else{
    $('mode').textContent=job.mode+' · 请在投递前核实每条描述。'+job.warning
    $('bullets').innerHTML=job.result.map(i=>'<div><p>'+esc(i.bullet)+'</p><details><summary>'+(i.generated?'模型精炼':'原文整理')+' · '+(i.id?'证据 #'+i.id:'本人补充')+'</summary><small>'+esc(i.text)+'</small></details></div>').join('')
    $('prompts').innerHTML='<h2>模拟面试追问</h2>'+[...new Set(job.result.map(i=>i.question))].map(q=>'<p>'+esc(q)+'</p>').join('')
  }
}
async function discard(){
  if(job)await api('jobs/'+job.key,undefined,'DELETE')
  localStorage.removeItem('ink.current')
  job=null
  $('facts').replaceChildren()
  $('bullets').replaceChildren()
  $('prompts').replaceChildren()
  $('extra').value=''
  stage(0)
}
$('jd').oninput=$('cv').oninput=preview
$('facts').onchange=$('extra').oninput=selection
$('sample').onclick=()=>fill(demo)
$('upload').onclick=()=>$('file').click()
$('file').onchange=()=>busy($('upload'),async()=>{
  const file=$('file').files[0]
  if(!file)return
  $('file').value=''
  const form=new FormData()
  form.append('file',file)
  const {text}=await api('parse',form)
  if(text.length>18000)return toast('超过 18000 字，请精简后再导入。')
  $('cv').value=text
  preview()
})
$('start').onclick=()=>busy($('start'),async()=>{
  const v=input()
  if(v.jd.length<2||v.resume.length<2)return toast('请先填写岗位描述和简历正文。')
  render(await api('jobs',v))
})
$('finish').onclick=()=>busy($('finish'),async()=>{
  render(await api('jobs/'+job.key+'/review',{selected:chosen(),supplement:$('extra').value.trim()}))
},'正在整理…')
document.querySelectorAll('.back').forEach(btn=>btn.onclick=async()=>{
  const data=job
  await discard()
  fill(data)
})
$('reset').onclick=async()=>{
  if(!confirm('清除当前输入和本次本地核对记录？'))return
  await discard()
  fill({jd:'',resume:''})
  $('cloud').checked=false
  toast('已清除当前记录')
}
const lines=()=>job.result.map(i=>'- '+i.bullet).join('\n')
$('copy').onclick=async()=>{await navigator.clipboard.writeText(lines());toast('已复制项目描述')}
$('save').onclick=()=>download('简历项目与面试追问.md','# 项目描述\n\n'+lines()+'\n\n## 依据与追问\n\n'+job.result.map(i=>'### '+(i.id?'原文 #'+i.id:'本人补充')+'\n\n'+i.text+'\n\n- '+i.question).join('\n\n'))
async function init(){
  stage(0)
  const cfg=await api('config')
  modelSwitch(cfg.configured,'仅将确认的原文及补充发送至配置的模型')
  const key=localStorage.getItem('ink.current')
  if(key){
    try{render(await api('jobs/'+key));$('cloud').checked=cfg.configured&&job.cloud;return}
    catch{localStorage.removeItem('ink.current')}
  }
  fill(demo)
}
init()
