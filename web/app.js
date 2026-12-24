(() => {
  'use strict';
  let state, tab='memory', selected, trial;
  const app=document.querySelector('#app');
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const get=async(path,options)=>{const r=await fetch(path,options);const x=await r.json();if(!r.ok)throw Error(x.error||'请求失败');return x};
  const badge=s=>`<span class="tag">${esc(s)}</span>`;
  async function load(){state=await get('/api/state');selected=selected&&state.records.some(x=>x.id===selected)?selected:state.records[0]?.id;render()}
  function nav(){document.querySelectorAll('.tab').forEach(b=>b.classList.toggle('active',b.dataset.tab===tab))}
  function memory(){
    const r=state.records.find(x=>x.id===selected),list=state.records.map(x=>`<button class="item ${x.id===selected?'selected':''}" data-pick="${esc(x.id)}"><b>${esc(x.title)}</b><br><small>${esc(x.scope)} · ${esc(x.kind)}${x.blocked?' · '+esc(x.blocked):''}</small></button>`).join('');
    app.innerHTML=`<div class="grid"><section class="card list">${list}</section><article class="card">${r?detail(r):'<p class="muted">暂无记录。</p>'}</article></div>`;
    document.querySelectorAll('[data-pick]').forEach(b=>b.onclick=()=>{selected=b.dataset.pick;memory()});
    app.querySelectorAll('[data-check]').forEach(button=>{
      if(!button.dataset.check){button.remove();return}
      button.onclick=()=>{
        tab='check';trial=null;render();
        app.querySelector('#text').value=button.dataset.check;
        run();
      };
    });
  }
  function detail(r){const tests=r.tests;return `<div class="tags">${badge(r.scope+' · '+r.kind)}${badge(r.blocked||'可参考')}</div><h2>${esc(r.title)}</h2><p>${esc(r.body)}</p>${r.blocked?`<p class="warn">${esc(r.blocked)}，当前不参与提醒。</p>`:''}${r.when?`<p><b>适用</b> ${esc(r.when)}</p>`:''}${r.except?`<p><b>例外</b> ${esc(r.except)}</p>`:''}${tests?`<h3>正反例对照</h3><div class="sample">应该提醒 · ${tests.positive?'通过':'需调整'}<br>${esc(r.positive)}</div><div class="sample">不应提醒 · ${tests.negative&&tests.near?'通过':'需调整'}<br>${esc(r.negative)}</div>`:''}<p class="muted">${esc(r.origin)} · ${esc(r.source)}</p><div class="actions"><button data-check="${esc(r.positive||'')}" class="primary">试正例</button><button data-check="${esc(r.negative||'')}">试反例</button></div>`}
  function check(){app.innerHTML=`<article class="card"><h2>试一句话</h2><p class="muted">只做本地预览，不保存输入。也可以点一句示例。</p>
    <div class="actions">
    <button data-check="回到试点当时，你会怎么判断这项技术会持续加速的预测？">回到当时</button>
    <button data-check="这项技术已经见顶了吗？">核对发展速度</button>
    <button data-check="多家报道能当作独立证据吗？">核对消息来源</button>
    </div><label>这次想说的话<textarea id="text" rows="4" placeholder="例如，先聊聊方法，暂时不动手。"></textarea></label><div class="actions"><button class="primary" id="run">查看预览</button></div><div id="answer">${trial?answer():''}</div></article>`;document.querySelector('#text').oninput=()=>{trial=null;document.querySelector('#answer').textContent=''};document.querySelector('#run').onclick=run;document.querySelectorAll('[data-check]').forEach(b=>b.onclick=()=>{document.querySelector('#text').value=b.dataset.check;run()})}
  function answer(){if(!trial)return '';return `<div class="card"><div class="tags">${badge(trial.intent)}${trial.hold?badge('先核对'):''}</div><p>${esc(trial.suggestion)}</p>${trial.reasons.concat(trial.cautions).map(x=>`<p class="warn">${esc(x)}</p>`).join('')}${trial.compareSuggested?'<button type="button" id="go-compare">对照改前与改后</button>':''}${trial.refs.some(r=>r.id==='method_asof'||r.id==='method_overlap')?'<button type="button" id="go-asof">检查版本与来源</button>':''}<h3>相关记录</h3>${trial.refs.map(r=>`<p><b>${esc(r.title)}</b> · ${esc(r.body)}</p>`).join('')||'<p class="muted">没有匹配的记录。直接看本次原话即可。</p>'}<p class="muted">${esc(trial.limitation)}</p></div>`}
  app.addEventListener('click',e=>{if(e.target.id==='go-asof')document.querySelector('[data-tab="asof"]').click();if(e.target.id==='go-compare')document.querySelector('[data-tab="compare"]').click()});
  async function run(){
    const input=app.querySelector('#text'), target=app.querySelector('#answer');
    const text=input.value.trim();
    if(!text)return;
    try{
      const result=await get('/api/trial',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});
      if(!target.isConnected || input.value.trim()!==text)return;
      trial=result;
      target.innerHTML=answer();
    }catch(e){if(target.isConnected && input.value.trim()===text)target.textContent=e.message}
  }
  function project(){app.innerHTML='<article class="card"><h2>项目复盘</h2><p>记录一项实验时，只写实际观察、验证依据和上次可用版本。出现退步时保留旧结果，再决定是否继续。</p><p class="muted">为了保持第一版简单，项目记录可用命令行 companion.py apply 操作，也可在「改动对照」试算不同样本。</p></article>'}
  function render(){nav();if(tab==='memory')memory();else if(tab==='check')check();else if(tab==='asof')window.renderAsOf(app,get,esc);else if(tab==='compare')window.renderComparison(app,get,esc);else project()}
  document.querySelectorAll('.tab').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;trial=null;render()});document.querySelector('#export').onclick=async()=>{const x=await get('/api/export');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(x,null,2)],{type:'application/json'}));a.download='anchorline-backup.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
  load().catch(e=>app.innerHTML=`<article class="card"><p class="warn">${esc(e.message)}</p></article>`);
})();
