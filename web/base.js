const $ = id => document.getElementById(id)
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
async function api(path, body, method) {
  const options = {method: method || (body === undefined ? 'GET' : 'POST')}
  if (body instanceof FormData) options.body = body
  else if (body !== undefined) {
    options.headers = {'Content-Type':'application/json'}
    options.body = JSON.stringify(body)
  }
  const r = await fetch(path,options)
  const data = await r.json().catch(()=>({}))
  if (!r.ok) throw Error(typeof data.detail==='string' ? data.detail : '请检查输入是否完整、格式及长度是否正确。')
  return data
}
function toast(msg){
  const host=document.querySelector('dialog[open]')||document.body
  host.appendChild($('toast'))
  $('toast').textContent = msg
  $('toast').hidden = false
  clearTimeout(window.notice)
  window.notice = setTimeout(()=>$('toast').hidden=true,4400)
}
async function busy(button, fn, label='处理中…'){
  if(button.disabled)return
  const original=button.innerHTML
  button.disabled=true
  button.textContent=label
  try {await fn()} catch(e){toast(e.message)} finally {button.innerHTML=original;button.disabled=false}
}
function download(name,text){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([text], {type:'text/markdown;charset=utf-8'}))
  a.download=name
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
function modelSwitch(ok,msg){
  $('cloud').disabled=!ok
  $('cloudNote').textContent=ok?msg:'本地模式 · 未配置生成模型'
}
window.addEventListener('unhandledrejection', e=>toast(e.reason.message))
