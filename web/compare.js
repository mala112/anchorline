// 新建的对照只保留在本页内存中。切换标签时保留，刷新后清除。
(() => {
  'use strict';
  const empty = () => ({subject:'', metric:'', source:'', mode:'试算',
     cases:[{name:''}, {name:''}, {name:''}]});
  const fields = {name:'样本', before:'改前', after:'改后', min:'下限', max:'上限'};
  let draft = empty(), epoch = 0;
  window.renderComparison = (app, get, esc) => {
    const draw = () => {
      ++epoch;
      app.innerHTML = `<article class="card compare">
        <h2>改前、改后，逐项对照</h2>
        <p>先找一个要保留的情况，再找一个最需要改善的情况。用同一指标，分别写出可以接受的范围。</p>
        <form id="comparison">
        <label>对象与版本<input name="subject" maxlength="160" placeholder="具体版本、运行条件和改动" value="${esc(draft.subject)}"></label>
        <div class="pair"><label>指标和单位<input name="metric" required maxlength="64" placeholder="如等待时间（秒）" value="${esc(draft.metric)}"></label>
        <label>数据性质<select name="mode"><option>试算</option><option ${draft.mode==='实测'?'selected':''}>实测</option></select></label></div>
        <label>依据和测量方法<input name="source" maxlength="300" placeholder="数值从哪里来，哪些条件保持一致" value="${esc(draft.source)}"></label>
        <p class="muted">未知值请留空。只需控制一边时，只填下限或上限。要保持原样，把两个限值都填成改前值。</p>
        ${draft.cases.map((row, i)=>`<fieldset><legend>样本 ${i+1}</legend><div class="compare-row">${Object.entries(fields).map(([key, name])=>
          `<label>${name}<input data-row="${i}" name="${key}" aria-label="样本${i+1} ${name}" maxlength="${key==='name'?60:30}" ${key==='name'?'placeholder="场景名称"':''} value="${esc(row[key])}"></label>`).join('')}
          <button type="button" aria-label="移除样本${i+1}" data-remove="${i}" ${draft.cases.length===1?'disabled':''}>移除</button></div></fieldset>`).join('')}
        <div class="actions">
          <button type="submit" class="primary">检查差异</button>
          <button type="button" id="more" ${draft.cases.length>=24?'disabled':''}>添加样本</button>
          <button type="button" id="demo">试用模拟数据</button>
          <button type="button" id="clear">清空</button>
        </div>
        </form>
        <p class="muted">仅在本页暂存，刷新后清空。对照不会修改实际参数或记忆。</p>
        <div id="findings" role="status" aria-live="polite"></div>
      </article>`;
      const form = app.querySelector('form'), findings = app.querySelector('#findings');
      const touched = () => draft.subject || draft.metric || draft.source || draft.cases.some(r=>Object.values(r).some(v=>String(v).trim()));
      form.oninput = ({target: t}) => {
        if (!t.name) return;
        const obj = t.hasAttribute('data-row') ? draft.cases[Number(t.dataset.row)] : draft;
        obj[t.name] = t.value;
        ++epoch;
        findings.textContent = '';
      };
      form.querySelectorAll('[data-remove]').forEach(el=>el.onclick=()=>{
        draft.cases.splice(Number(el.dataset.remove),1);
        draw();
      });
      form.querySelector('#more').onclick=()=>{draft.cases.push({});draw()};
      form.querySelector('#clear').onclick=()=>{draft=empty();draw()};
      form.querySelector('#demo').onclick=async()=>{
        if(touched() && !window.confirm('用模拟数据替换本页当前填写的内容？'))return;
        const mark=++epoch;
        try{
          const example=await get('/api/comparison-example');
          if(mark!==epoch || !form.isConnected)return;
          draft=example;draw();
          app.querySelector('form').requestSubmit();
        }catch(e){if(mark===epoch)findings.textContent=e.message}
      };
      form.onsubmit=async(event)=>{
        event.preventDefault();
        const mark=++epoch;
        findings.textContent='正在检查…';
        try{
          const cases=draft.cases.filter(r=>Object.values(r).some(v=>String(v).trim()));
          const r=await get('/api/compare',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...draft,cases})});
          if(mark!==epoch || !form.isConnected)return;
          findings.innerHTML=`<h3>${esc(r.mode)} · ${esc(r.metric)}</h3><p><b>${esc(r.summary)}</b></p>
            ${r.rows.map(row=>`<p class="${row.status==='范围内'?'sample':'warn'}"><b>${esc(row.name)}</b> · ${esc(row.status)}　${esc(row.note)}</p>`).join('')}
            ${r.gaps.map(s=>`<p class="warn">${esc(s)}</p>`).join('')}
            <p class="muted">${esc(r.limitation)}</p>`;
        }catch(e){if(mark===epoch)findings.textContent=e.message}
      };
    };
    draw();
  };
})();
