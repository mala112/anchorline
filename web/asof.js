// 草稿只在页面内存里，切走页面时废弃未完成的响应。
(() => {
  'use strict';
  const empty = () => ({cutoff: '', evidence: [{}]});
  const fields = [
    ['id', '材料名称', 'text', 90, '如初版报告'],
    ['published', '首次公开日', 'date'],
    ['version', '所用版本公开日', 'date'],
    ['family', '共同来源', 'text', 90, '同一批数据填同名'],
    ['why', '核对依据', 'text', 360, '如存档时间、版本记录或原文说明']
  ];
  let draft = empty(), epoch = 0;

  window.renderAsOf = (app, get, esc) => {
    function results(r) {
      const groups = [
        ['当时可用', r.eligible.map(id => ({id})), 'eligible'],
        ['仅供事后复盘', r.hindsight, 'later'],
        ['尚待核实', r.unverified, 'unknown']
      ];
      const sources = r.sharedSources.map(ids =>
        `<p class="sample">同源材料 · ${ids.map(esc).join('、')}。评估证据强度时请合并考虑。</p>`).join('');
      return `<h3>截至 ${esc(r.cutoff)}</h3><div class="asof-groups">
        ${groups.map(([label, rows, cls]) => `<section class="${cls}">
          <h4>${label} · ${rows.length}</h4>
          ${rows.length ? rows.map(row => `<p><b>${esc(row.id)}</b>
            ${row.reason ? `<br><small>${esc(row.reason)}</small>` : ''}</p>`).join('')
            : '<p class="muted">无</p>'}</section>`).join('')}
        </div>${sources}
        ${r.unknownSources.length ? `<p class="warn">来源关系未填 · ${r.unknownSources.map(esc).join('、')}</p>` : ''}
        <p class="muted">${esc(r.limitation)}</p>`;
    }

    function draw() {
      ++epoch;
      app.innerHTML = `<article class="card asof">
        <div class="asof-head"><div><h2>当时能看到哪些材料？</h2>
          <p class="muted">按引用的版本分组，找出共用同一来源的材料。</p></div>
          <button type="button" id="timeline-demo">试用模拟数据</button></div>
        <form id="timeline" autocomplete="off">
          <label class="cutoff">判断截止日（含当天）<input type="date" name="cutoff" required value="${esc(draft.cutoff)}"></label>
          <p class="muted">所有日期使用同一时区。若引用初版，请再填一次首次公开日。无法核实的日期留空。</p>
          <div class="actions">
            <button class="primary" type="submit">检查材料</button>
            <button type="button" id="timeline-add" ${draft.evidence.length >= 24 ? 'disabled' : ''}>添加材料</button>
            <button type="button" id="timeline-clear">清空</button></div>
          <div id="timeline-result" aria-live="polite" role="status"></div>
          ${draft.evidence.map((row, i) => `<fieldset><legend>材料 ${i + 1}</legend>
            <div class="asof-row">${fields.map(([key, label, type, size, hint]) => `
              <label>${label}<input name="${key}" data-row="${i}" type="${type}"
                aria-label="材料${i + 1} ${label}" value="${esc(row[key])}" ${key === 'id' ? 'required' : ''}
                ${size ? `maxlength="${size}" placeholder="${hint}"` : ''}></label>`).join('')}
              <button type="button" data-del="${i}" aria-label="移除材料${i + 1}"
                ${draft.evidence.length === 1 ? 'disabled' : ''}>移除</button>
            </div></fieldset>`).join('')}
        </form>
        <p class="muted">当前页暂存，刷新后清空。不会访问外部链接或写入记忆。</p>
      </article>`;
      const form = app.querySelector('#timeline');
      const result = app.querySelector('#timeline-result');
      const changed = () => draft.cutoff || draft.evidence.some(row => Object.values(row).some(Boolean));
      form.oninput = event => {
        const el = event.target;
        if (el.name === 'cutoff') draft.cutoff = el.value;
        else if (el.hasAttribute('data-row')) draft.evidence[Number(el.dataset.row)][el.name] = el.value;
        ++epoch;
        result.textContent = '';
      };
      form.querySelectorAll('[data-del]').forEach(el => el.onclick = () => {
        draft.evidence.splice(Number(el.dataset.del), 1);
        draw();
      });
      form.querySelector('#timeline-add').onclick = () => {
        draft.evidence.push({});
        draw();
        app.querySelector('fieldset:last-of-type input').focus();
      };
      form.querySelector('#timeline-clear').onclick = () => { draft = empty(); draw(); };
      app.querySelector('#timeline-demo').onclick = async () => {
        if (changed() && !window.confirm('用模拟材料替换当前草稿？')) return;
        const mark = ++epoch;
        try {
          const example = await get('/api/asof-example');
          if (mark !== epoch || !form.isConnected) return;
          draft = example;
          draw();
          app.querySelector('#timeline').requestSubmit();
        } catch (e) { if (mark === epoch) result.textContent = e.message; }
      };
      form.onsubmit = async event => {
        event.preventDefault();
        const mark = ++epoch;
        result.textContent = '正在核对时间…';
        const evidence = draft.evidence.map(row => ({
          ...row, published: row.published || null, version: row.version || null
        }));
        try {
          const data = await get('/api/asof', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({cutoff: draft.cutoff, evidence})
          });
          if (mark === epoch && form.isConnected) result.innerHTML = results(data);
        } catch (e) { if (mark === epoch) result.textContent = e.message; }
      };
    }
    draw();
  };
})();
