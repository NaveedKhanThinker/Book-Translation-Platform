// Separate Models configuration screen: refresh curated registry via LLM, view batch (50%)
// pricing and cost tiers, and enable/disable models separately for primary and secondary translations.
export function createModelsController({state,app,api,json,setNav,closeScan,esc,toast}){
  const filter={provider:'all',tier:'all',search:''};
  const $=s=>document.querySelector(s);
  const fmt=v=>v==null?'—':'$'+Number(v).toFixed(2).replace(/\.00$/,'');

  async function models(){
    setNav('models');closeScan();
    state.catalog=await api('/models').catch(()=>state.catalog);
    render();
  }

  function filtered(){
    const q=filter.search.trim().toLowerCase();
    return (state.catalog.models||[]).filter(m=>{
      if(filter.provider!=='all'&&m.provider!==filter.provider)return false;
      if(filter.tier!=='all'&&m.cost_tier!==filter.tier)return false;
      if(q&&!`${m.id} ${m.label} ${m.provider}`.toLowerCase().includes(q))return false;
      return true;
    }).sort((a,b)=>(a.batch_output_per_million??9999)-(b.batch_output_per_million??9999)||a.label.localeCompare(b.label));
  }

  function syncSummaryHtml(){
    const last=state.catalog.last_catalog_sync;
    const sum=state.catalog.last_catalog_sync_summary;
    const when=last?new Date(last).toLocaleString():'Curated seed loaded';
    const badge=sum?.used_provider?`<span class="batch-status validated">Last refreshed via ${esc(sum.used_provider)} (${sum.added||0} new, ${sum.updated||0} updated)</span>`:'';
    return `<div class="sync-status"><div><strong>Manual refresh:</strong> click <b>Refresh via LLM now</b> to check for new models and update pricing using an available API key. Existing models are never removed. Last checked: <b>${esc(when)}</b>.</div>${badge?`<div class="sync-providers">${badge}</div>`:''}</div>`;
  }

  function rowHtml(m){
    const tierCls=m.cost_tier==='cheaper'?'tier-cheaper':m.cost_tier==='expensive'?'tier-expensive':'tier-unknown';
    const checked=m.last_checked_at?new Date(m.last_checked_at).toLocaleDateString():'—';
    const batchText=(m.batch_input_per_million!=null||m.batch_output_per_million!=null)
      ?`<strong>${fmt(m.batch_input_per_million)} / ${fmt(m.batch_output_per_million)}</strong><small class="model-id">std ${fmt(m.input_cost_per_million)} / ${fmt(m.output_cost_per_million)}</small>`
      :'<span class="muted">—</span>';
    return `<tr data-model-id="${esc(m.id)}">
<td><strong>${esc(m.label)}</strong><small class="model-id">${esc(m.id)}</small></td>
<td><span class="pill">${esc(m.provider)}</span></td>
<td><select data-field="default_effort" aria-label="Default effort for ${esc(m.label)}">${['low','medium','high'].map(e=>`<option value="${e}" ${m.default_effort===e?'selected':''}>${e[0].toUpperCase()+e.slice(1)}</option>`).join('')}</select></td>
<td><span class="tier-pill ${tierCls}">${esc(m.cost_tier)}</span><select data-field="cost_tier" aria-label="Cost tier for ${esc(m.label)}">${['cheaper','expensive','unknown'].map(t=>`<option value="${t}" ${m.cost_tier===t?'selected':''}>${t[0].toUpperCase()+t.slice(1)}</option>`).join('')}</select></td>
<td>${batchText}</td>
<td class="cost-inputs"><input type="number" min="0" step="0.01" data-field="input_cost_per_million" placeholder="In" value="${m.input_cost_per_million??''}" title="Standard input USD per 1M tokens"><input type="number" min="0" step="0.01" data-field="output_cost_per_million" placeholder="Out" value="${m.output_cost_per_million??''}" title="Standard output USD per 1M tokens"><button type="button" class="btn small" data-action="save-model-cost" data-id="${esc(m.id)}">Save</button></td>
<td class="center-cell"><input type="checkbox" data-field="enabled_primary" ${m.enabled_primary?'checked':''} aria-label="Allow ${esc(m.label)} for primary translation"></td>
<td class="center-cell"><input type="checkbox" data-field="enabled_secondary" ${m.enabled_secondary?'checked':''} aria-label="Allow ${esc(m.label)} for secondary translations"></td>
<td><small>${esc(m.source||'curated')}<br>${esc(checked)}</small></td>
</tr>`;
  }

  function render(){
    const list=filtered();
    const all=state.catalog.models||[];
    const cheaper=all.filter(m=>m.cost_tier==='cheaper').length;
    const expensive=all.filter(m=>m.cost_tier==='expensive').length;
    const threshold=state.catalog.cost_tier_threshold_usd??5;
    app.innerHTML=`<div class="page-title"><div><h1>Models</h1><p>${all.length} curated models · ${cheaper} cheaper · ${expensive} expensive · prices shown at <b>Batch API rate (50% of standard)</b></p></div><button type="button" class="btn primary" data-action="sync-models">Refresh via LLM now</button></div>
<section class="card pad models-meta">${syncSummaryHtml()}<form id="threshold-form" class="row threshold-row"><label>Cheaper threshold (batch $/1M output)<input id="cost-threshold" type="number" min="0.05" step="0.25" value="${Number(threshold)}"></label><button class="btn small">Save threshold &amp; re-categorize</button><span class="muted">Models at or below this batch output price per 1M tokens are categorized as cheaper.</span></form></section>
<section class="card pad models-card"><div class="models-toolbar"><label>Provider<select id="mf-provider"><option value="all">All providers</option><option value="anthropic" ${filter.provider==='anthropic'?'selected':''}>Anthropic</option><option value="google" ${filter.provider==='google'?'selected':''}>Google</option><option value="openai" ${filter.provider==='openai'?'selected':''}>OpenAI</option></select></label><label>Cost tier<select id="mf-tier"><option value="all">All tiers</option><option value="cheaper" ${filter.tier==='cheaper'?'selected':''}>Cheaper</option><option value="expensive" ${filter.tier==='expensive'?'selected':''}>Expensive</option><option value="unknown" ${filter.tier==='unknown'?'selected':''}>Unknown</option></select></label><label>Search<input id="mf-search" type="search" placeholder="Filter by model name or ID" value="${esc(filter.search)}"></label></div>
<div class="table-wrap"><table class="data-table models-table"><thead><tr><th>Model</th><th>Provider</th><th>Default effort</th><th>Cost tier</th><th>Batch price (50%)<small class="model-id">in / out per 1M</small></th><th>Std price ($/1M in / out)</th><th>Primary</th><th>Secondary</th><th>Source</th></tr></thead><tbody>${list.map(rowHtml).join('')||'<tr><td colspan="9" class="muted">No models match these filters.</td></tr>'}</tbody></table></div></section>`;
    $('#mf-provider').onchange=e=>{filter.provider=e.target.value;render()};
    $('#mf-tier').onchange=e=>{filter.tier=e.target.value;render()};
    $('#mf-search').oninput=e=>{filter.search=e.target.value;const pos=e.target.selectionStart;render();const s=$('#mf-search');s.focus();s.setSelectionRange(pos,pos)};
    $('#threshold-form').onsubmit=async e=>{
      e.preventDefault();
      try{
        state.catalog=await api('/models/threshold',json('PUT',{threshold_usd:Number($('#cost-threshold').value)}));
        toast('Cost threshold saved and models re-categorized.');render();
      }catch(err){toast(err.message)}
    };
    app.querySelectorAll('.models-table input[type="checkbox"], .models-table select').forEach(el=>{
      el.addEventListener('change',async()=>{
        const id=el.closest('tr').dataset.modelId,field=el.dataset.field;
        const val=el.type==='checkbox'?el.checked:el.value;
        try{
          const updated=await api(`/models/${encodeURIComponent(id)}`,json('PATCH',{[field]:val}));
          const idx=state.catalog.models.findIndex(m=>m.id===id);
          if(idx>=0)state.catalog.models[idx]=updated;
          toast(`Updated ${updated.label}.`);
          if(field==='cost_tier')render();
        }catch(err){toast(err.message);render()}
      });
    });
  }

  async function saveModelCost(id){
    const tr=app.querySelector(`tr[data-model-id="${CSS.escape(id)}"]`);
    if(!tr)return;
    const rawIn=tr.querySelector('[data-field="input_cost_per_million"]').value;
    const rawOut=tr.querySelector('[data-field="output_cost_per_million"]').value;
    const payload={};
    if(rawIn!=='')payload.input_cost_per_million=Number(rawIn);
    if(rawOut!=='')payload.output_cost_per_million=Number(rawOut);
    if(!Object.keys(payload).length){toast('Enter an input or output price first.');return}
    const updated=await api(`/models/${encodeURIComponent(id)}`,json('PATCH',payload));
    const idx=state.catalog.models.findIndex(m=>m.id===id);
    if(idx>=0)state.catalog.models[idx]=updated;
    toast(`Saved pricing for ${updated.label} (${updated.cost_tier}).`);
    render();
  }

  async function syncModels(){
    const res=await api('/models/sync',json('POST',{}));
    state.catalog=res;
    if(res.summary.status==='ok')toast(`Refreshed via ${res.summary.used_provider}: ${res.summary.added} new, ${res.summary.updated} updated.`);
    else toast(`Sync failed: ${Object.values(res.summary.errors||{}).join('; ')}`);
    render();
  }

  return {models,syncModels,saveModelCost};
}
