let method='hybrid',last,active,request=0
const names={hybrid:'混合 RRF',bm25:'BM25',dense:'向量'}
$('bars').setAttribute('d',Array.from({length:53},(_,i)=>'M'+(4+i*5.5)+' 69v-'+(7+Math.abs(Math.sin(i*.46))*24+Math.abs(Math.cos(i*.16))*20)).join(' '))
const link=d=>'<a target="_blank" rel="noreferrer" href="'+esc(d.url)+'">'+esc(d.title)+' ↗</a>'
const meta=d=>esc(d.date)+'　/　'+esc(d.source)
async function library(){
  const {docs,configured}=await api('library')
  modelSwitch(configured,'将问题和候选片段发往配置的模型')
  const sources=[...new Set(docs.map(d=>d.source))]
  $('stats').textContent=docs.length+' 篇资料　·　'+sources.length+' 个来源　·　'+docs.at(-1).date+' 至 '+docs[0].date
  $('number').textContent=docs.length
  const prev=$('source').value
  $('source').innerHTML='<option value="">全部来源</option>'+sources.map(s=>'<option>'+esc(s)+'</option>').join('')
  if(sources.includes(prev))$('source').value=prev
  $('documents').innerHTML=docs.map(d=>'<article><div class="between"><small>'+meta(d)+'</small>'+
    (d.id.startsWith('user-')?'<button class="link" data-delete="'+esc(d.id)+'">移除</button>':'')+'</div>'+link(d)+'<p>'+esc(d.body)+'</p></article>').join('')
}
function display(r,q){
  last=r;active=q
  $('results').hidden=false
  $('answerMode').textContent=r.mode
  $('scope').textContent=q.question+'　·　'+(q.source||'全部来源')+'　·　'+(q.until?'截至 '+q.until:'全部日期')+'　·　'+r.eligible+' 个片段'
  $('method').textContent=names[q.strategy]
  $('answer').innerHTML=r.mode==='原文摘录'?r.evidence.map((h,i)=>'<p><b>['+(i+1)+']</b><small>'+esc(h.date)+'</small><br>'+esc(h.body)+'</p>').join('') :esc(r.answer)
  $('hint').textContent=r.warning||(r.mode==='模型综合'?'已核对引用片段。模型归纳仍需对照原文复核。':r.evidence.length?'本地摘录来自资料库正文，点击下方标题可打开发布原文。':'未生成推测性回答。')
  $('evidence').innerHTML=r.evidence.map((d,i)=>'<article class="cite"><small>['+(i+1)+']　'+meta(d)+'　·　第 '+d.chunk+' 段</small>'+link(d)+
    (d.quote?'<details class="note"><summary>核对引文</summary><p>'+esc(d.quote)+'</p></details>':'')+'</article>').join('')||'<small>没有引用资料</small>'
  $('ranking').innerHTML=r.hits.map((d,i)=>'<details><summary class="rank"><span>'+(i+1)+'. '+esc(d.title)+'</span><span>'+(d.bm25_rank||'—')+'</span><span>'+(d.dense_rank||'—')+'</span><span>'+d.score.toFixed(4)+'</span></summary><p>'+esc(d.body)+'</p><small>BM25 '+d.bm25+'　·　余弦 '+d.similarity+'</small></details>').join('')||'<small>没有候选片段</small>'
}
async function ask(){
  const n=++request
  const q={question:$('question').value.trim(),source:$('source').value,until:$('until').value||null,strategy:method,cloud:$('cloud').checked}
  if(q.question.length<2)return toast('请输入至少两个字的问题。')
  $('results').hidden=true
  $('loading').hidden=false
  $('ask').disabled=true
  try{
    const r=await api('ask',q)
    if(n===request)display(r,q)
  }finally{if(n===request){$('ask').disabled=false;$('loading').hidden=true}}
}
$('search').onsubmit=e=>{e.preventDefault();ask()}
document.querySelectorAll('[data-method]').forEach(b=>b.onclick=()=>{
  method=b.dataset.method
  document.querySelectorAll('[data-method]').forEach(t=>t.classList.toggle('active',t===b))
  if(!$('cloud').checked)ask()
  else toast('已切换策略，点击检索后调用模型。')
})
document.querySelectorAll('.examples button').forEach(b=>b.onclick=()=>{$('question').value=b.textContent;ask()})
$('library').onclick=()=>$('catalog').showModal()
document.querySelectorAll('.close').forEach(b=>b.onclick=()=>b.closest('dialog').close())
$('newDoc').onsubmit=e=>{
  e.preventDefault()
  busy($('submitArticle'),async()=>{
    await api('library',Object.fromEntries(new FormData($('newDoc'))))
    $('newDoc').reset();$('add').open=false
    await library()
    $('catalog').close()
    $('source').value='';$('until').value=''
    toast('已加入资料库')
    if(!$('cloud').checked)await ask()
    else $('results').hidden=true
  },'正在建立索引…')
}
$('documents').onclick=async e=>{
  const id=e.target.dataset.delete
  if(!id||!confirm('从本地资料库移除这篇文章？'))return
  await api('library/'+id,undefined,'DELETE')
  await library()
  if(!$('cloud').checked)await ask()
  else $('results').hidden=true
}
$('export').onclick=()=>download('新闻检索简报.md','# '+active.question+'\n\n'+names[active.strategy]+' · '+(active.source||'全部来源')+' · '+(active.until||'全部日期')+' · '+last.mode+'\n\n'+last.answer+'\n\n## 引用资料\n\n'+last.evidence.map((h,i)=>'['+(i+1)+'] '+h.date+' / '+h.source+' / ['+h.title+']('+h.url+')\n\n> '+(h.quote||h.body)).join('\n\n'))
$('metrics').onclick=async()=>{
  const r=await api('evaluation')
  const pct=v=>(v*100).toFixed(1)+'%'
  $('scores').innerHTML='<p>同一批 '+r.documents+' 篇内置新闻，20 道有答案问题与 6 道无答案问题。下表是随项目保存的回归测试结果，不包含自行录入的文章。</p><table><tr><th>策略</th><th>Recall@3</th><th>MRR@3</th><th>正确拒答</th></tr>'+
  Object.entries(r.methods).map(([k,v])=>'<tr><td>'+names[k]+'</td><td>'+pct(v.metrics['recall@3'])+'</td><td>'+v.metrics['mrr@3'].toFixed(3)+'</td><td>'+v.metrics.refused_negative+'/6</td></tr>').join('')+
  '</table><p class="note">Recall@3 衡量前三篇覆盖了多少标注文章，MRR@3 关注第一篇正确文章的名次。拒答检查使用共同的相关性规则。小样本仅用于开发回归，不代表实际问答准确率。</p>'+
  '<details><summary>逐题查看混合检索</summary>'+r.methods.hybrid.cases.map(c=>'<p>'+esc(c.q)+'</p><small>标注 '+esc(c.expected.join(', ')||'无')+'　·　前三 '+esc(c.top3.join(', ')||'无')+'　·　'+(c.abstained?'拒答':'提供资料')+'</small>').join('')+'</details>'
  const extra=r.challenge.methods
  $('scores').insertAdjacentHTML('beforeend','<h3 style="margin-top:18px">补充测试 · 10 道可答，4 道无答案</h3><table><tr><th>策略</th><th>Recall@3</th><th>MRR@3</th><th>正确拒答</th></tr>'+
    Object.entries(extra).map(([k,v])=>'<tr><td>'+names[k]+'</td><td>'+pct(v.metrics['recall@3'])+'</td><td>'+v.metrics['mrr@3'].toFixed(3)+'</td><td>'+v.metrics.refused_negative+'/4</td></tr>').join('')+
    '</table><p class="note">这组问题在阈值确定后加入，包含换一种说法的查询和主题相关但材料缺少细节的追问。</p>'+
    '<details><summary>查看遗漏与误答</summary>'+extra.hybrid.cases.filter(c=>c.expected.length?c.recall!==1||c.abstained:!c.abstained).map(c=>'<p>'+esc(c.q)+'</p><small>标注 '+esc(c.expected.join(', ')||'无')+'　·　前三 '+esc(c.top3.join(', ')||'无')+'　·　'+(c.abstained?'拒答':'提供资料')+'</small>').join('')+'</details>')
  $('report').showModal()
}
library().then(ask)
