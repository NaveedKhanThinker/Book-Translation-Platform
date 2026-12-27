import {renderJobs,renderRunRows} from './jobs.js';
import {readPicker,wirePickers} from './model_picker.js';

export function createJobsController({state,app,api,json,setNav,closeScan,money,esc,toast,openBatchPage}){
  const projectPath=()=>`/projects/${state.project.id}`;
  let runSort='workflow';
  let layerPlans=[];
  let editingLanguage=null;

  function updatePlanPreview(){
    const pagesInput=document.querySelector('#pilot-pages-per-request');
    const requestsInput=document.querySelector('#pilot-requests-per-batch');
    const preview=document.querySelector('#pilot-plan-preview');
    if(!pagesInput||!requestsInput||!preview||!state.pilotWorkflow)return;
    const pages=Math.max(1,Math.min(20,Number(pagesInput.value)||1));
    const requests=Math.max(1,Math.min(20,Number(requestsInput.value)||1));
    const start=state.pilotWorkflow.next_start_page;
    const total=pages*requests;
    preview.textContent=`${requests} request${requests===1?'':'s'} × ${pages} page${pages===1?'':'s'} · PDF ${start}–${start+total-1} · about ${money(state.pilotCostPerPage*total)} based on prior batches`;
  }

  async function jobs(){
    if(!state.project)return;
    setNav('jobs');closeScan();
    const [cost,workflow,catalog,findings,trans]=await Promise.all([
      api(`${projectPath()}/costs`),
      api(`${projectPath()}/pilot-workflow`).catch(error=>({available:false,reason:error.message})),
      api('/catalog').catch(()=>state.catalog),
      api(`${projectPath()}/findings`).catch(()=>state.findings),
      api(`${projectPath()}/translations`).catch(()=>({layer_plans:[],translations:[]})),
    ]);
    state.catalog=catalog;state.findings=findings;
    layerPlans=trans.layer_plans||[];
    state.pilotWorkflow=workflow;
    state.pilotCostPerPage=state.pages.length?Number(cost.by_category?.translation||0)/state.pages.length:0;
    app.innerHTML=renderJobs({project:state.project,runs:state.runs,pages:state.pages,findings:state.findings,catalog:state.catalog,cost,workflow,layers:trans.layers||[],layerPlans:trans.layer_plans||[],translations:trans.translations||[],runSort,money,esc});
    wirePickers(app,state.catalog);
    document.querySelector('#tr-language')?.addEventListener('change',e=>{const c=document.querySelector('#tr-custom');if(c)c.hidden=e.target.value!=='custom'});
    document.querySelector('#tr-style')?.addEventListener('change',e=>{document.querySelector('#tr-prompt-field').hidden=e.target.value!=='custom'});
    document.querySelector('[data-picker="translate-layer"] [data-role="model"]')?.addEventListener('change',updateSecondaryCostHint);
    updateSecondaryCostHint();
    document.querySelector('#grid-filter')?.addEventListener('change',event=>{
      document.querySelectorAll('#batch-grid tbody tr').forEach(row=>{row.dataset.hiddenByFilter=event.target.value!=='all'&&row.dataset.need!==event.target.value?'1':'';row.classList.toggle('filtered-out',row.dataset.hiddenByFilter==='1')});
    });
    document.querySelectorAll('#pilot-pages-per-request,#pilot-requests-per-batch').forEach(input=>input.addEventListener('input',updatePlanPreview));
    document.querySelector('#run-sort')?.addEventListener('change',event=>{
      runSort=event.target.value;
      document.querySelector('#run-sort-summary').textContent=runSort==='workflow'?'Workflow order · benchmark, translation, review':event.target.selectedOptions[0].textContent;
      const rows=document.querySelector('#run-record-rows');
      if(rows)rows.innerHTML=renderRunRows(state.runs,runSort,money,esc);
    });
  }

  async function planPilot(){
    const pages=Number(document.querySelector('#pilot-pages-per-request')?.value);
    const requests=Number(document.querySelector('#pilot-requests-per-batch')?.value);
    if(!Number.isInteger(pages)||pages<1||pages>20||!Number.isInteger(requests)||requests<1||requests>20)throw Error('Enter 1–20 pages per request and 1–20 requests per batch.');
    const picker=document.querySelector('[data-picker="plan"]');
    const choice=picker?readPicker(picker):state.catalog.defaults.translation;
    const result=await api(`${projectPath()}/pilot-workflow/plan`,json('POST',{pages_per_request:pages,requests_per_batch:requests,...choice}));
    toast(`Planned ${result.active_batch.id}; no provider request sent.`);
    await jobs();
  }

  async function submitPilot(batchId){
    await api(`${projectPath()}/pilot-workflow/${encodeURIComponent(batchId)}/submit`,json('POST',{}));
    toast(`Submitted ${batchId} to Anthropic.`);
    await jobs();
  }

  async function checkPilot(batchId){
    const result=await api(`${projectPath()}/pilot-workflow/${encodeURIComponent(batchId)}/status`,json('POST',{}));
    const output=document.querySelector('#pilot-status-output');
    if(output){output.textContent=result.output;output.hidden=false}
  }

  async function downloadPilot(batchId){
    await api(`${projectPath()}/pilot-workflow/${encodeURIComponent(batchId)}/download`,json('POST',{}));
    [state.pages,state.runs]=await Promise.all([api(`${projectPath()}/pages`),api(`${projectPath()}/runs`)]);
    toast(`Downloaded ${batchId}; validated pages and cost were added.`);
    await jobs();
  }

  function confirmModal({title,body,confirmLabel='Confirm',badge=''}){
    return new Promise(resolve=>{
      document.querySelector('#studio-confirm-dialog')?.remove();
      const dlg=document.createElement('dialog');
      dlg.id='studio-confirm-dialog';dlg.className='modal-dialog confirm-dialog';
      dlg.innerHTML=`<div class="modal-head"><h2>${esc(title)}</h2><button type="button" class="icon-button" data-res="cancel" aria-label="Close">✕</button></div>${badge?`<div class="confirm-badge">${esc(badge)}</div>`:''}<p class="modal-note">${body}</p><div class="modal-actions"><button type="button" class="btn" data-res="cancel">Cancel</button><button type="button" class="btn primary" data-res="ok">${esc(confirmLabel)}</button></div>`;
      document.body.appendChild(dlg);
      const done=val=>{dlg.close();dlg.remove();resolve(val)};
      dlg.querySelectorAll('[data-res]').forEach(b=>b.onclick=()=>done(b.dataset.res==='ok'));
      dlg.addEventListener('cancel',e=>{e.preventDefault();done(false)});
      dlg.showModal();
    });
  }

  async function reviewPilot(batchId){
    const picker=document.querySelector('[data-picker="review"]');
    const choice=picker?readPicker(picker):state.catalog.defaults.review;
    const ok=await confirmModal({title:`Run AI review for ${batchId}?`,body:`Send <b>${esc(batchId)}</b> to <b>${esc(choice.model)}</b> at <b>${esc(choice.effort)}</b> reasoning effort. This submits a paid provider batch request.`,confirmLabel:'Run AI review',badge:'Paid batch request'});
    if(!ok)return;
    await api(`${projectPath()}/pilot-workflow/${encodeURIComponent(batchId)}/review`,json('POST',choice));
    [state.pages,state.runs,state.findings]=await Promise.all([api(`${projectPath()}/pages`),api(`${projectPath()}/runs`),api(`${projectPath()}/findings`)]);
    toast(`Review submitted for ${batchId}.`);
    await jobs();
  }

  async function rebuildPlan(){
    const num=id=>Number(document.querySelector(id)?.value)||undefined;
    const t=readPicker(document.querySelector('[data-picker="manifest"]')),r=readPicker(document.querySelector('[data-picker="review"]'));
    const result=await api(`${projectPath()}/batch-plan`,json('POST',{total_pages:num('#plan-total'),pages_per_request:num('#plan-ppr'),requests_per_batch:num('#plan-rpb'),model:t.model,effort:t.effort,review_model:r.model,review_effort:r.effort}));
    toast(`Manifest saved: ${result.plan.length} batches covering PDF 1\u2013${result.total_pages}.`);
    await jobs();
    document.querySelector('#batch-grid').open=true;
  }

  // Grid interactions that do not need the server.
  function gridClick(button){
    const action=button.dataset.action;
    if(action==='toggle-batch-pages'){
      const row=button.closest('tr'),pages=row.nextElementSibling,open=pages.hidden;
      pages.hidden=!open;button.setAttribute('aria-expanded',String(open));button.textContent=open?'Pages ▴':'Pages ▾';return true;
    }
    if(action==='scroll-plan'){document.querySelector('.batch-next-section')?.scrollIntoView({behavior:'smooth'});return true}
    if(action==='open-batch-page'){openBatchPage(button.dataset.page,+button.dataset.start,+button.dataset.end);return true}
    if(action==='first-open-page'){
      const start=+button.dataset.start,end=+button.dataset.end;
      const page=state.pages.find(p=>p.pdf_page_number>=start&&p.pdf_page_number<=end&&state.findings.some(f=>f.page_id===p.id&&f.decision==='open'));
      if(page)openBatchPage(page.id,start,end);return true;
    }
    return false;
  }

  async function translateLayer(language,label,start,end,button){
    const trans=await api(`${projectPath()}/translations`).catch(()=>({layer_plans:[]}));
    const lp=(trans.layer_plans||[]).find(x=>x.language===language);
    const mInfo=lp?(state.catalog.models||[]).find(m=>m.id===lp.model):null;
    const price=(mInfo&&mInfo.batch_input_per_million!=null&&mInfo.batch_output_per_million!=null)?` ($${mInfo.batch_input_per_million}/$${mInfo.batch_output_per_million} per 1M batch)`:'';
    const detail=lp?` using <b>${esc(mInfo?.label||lp.model)}</b> (${esc(lp.effort)} effort)${esc(price)}`:'';
    const ok=await confirmModal({
      title:`Translate PDF ${start}–${end} to ${label}?`,
      body:`Submits a Batch API request for <b>PDF ${start}–${end}</b> into <b>${esc(label)}</b>${detail}. A completed retranslation replaces the displayed text for these pages. Each attempt adds its cost to the project total.<br><br>Results are checked and imported automatically in the background.`,
      confirmLabel:'Submit batch',
      badge:'Batch API · 50% rate',
    });
    if(!ok)return;
    // Immediately lock the button before the HTTPS submission begins.
    const prevText=button?.textContent||'Translate';
    if(button){button.disabled=true;button.textContent='Translating…';button.classList.remove('primary')}
    try{
      await api(`${projectPath()}/translation-layers/${encodeURIComponent(language)}/translate`,json('POST',{start_page:start,end_page:end}));
      toast(`Submitted ${label} translation for PDF ${start}–${end}. It will import automatically when ready.`);
      await jobs();
      document.querySelector('#batch-grid').open=true;
    }catch(err){
      if(button){button.disabled=false;button.textContent=prevText;button.classList.add('primary')}
      throw err;
    }
  }

  async function downloadLayer(id){
    const r=await api(`${projectPath()}/translations/${encodeURIComponent(id)}/download`,json('POST',{}));
    toast(r.imported?`Imported ${r.translation.page_count} page(s) (${r.translation.status}).`:`Provider still working (${r.provider_state}).`);
    await jobs();
    document.querySelector('#batch-grid').open=true;
  }

  function updateSecondaryCostHint(){
    const hint=document.querySelector('#secondary-cost-hint');
    const picker=document.querySelector('[data-picker="translate-layer"]');
    if(!hint||!picker)return;
    const selectedId=picker.querySelector('[data-role="model"]').value;
    const model=(state.catalog.models||[]).find(m=>m.id===selectedId);
    if(!model||model.cost_tier!=='expensive'){hint.hidden=true;hint.innerHTML='';return}
    const fmtBatch=m=>(m.batch_input_per_million!=null&&m.batch_output_per_million!=null)?` ($${m.batch_input_per_million}/$${m.batch_output_per_million} batch)`:'';
    const cheaper=(state.catalog.models||[]).filter(m=>m.enabled_secondary!==false&&m.cost_tier==='cheaper').sort((a,b)=>(a.batch_output_per_million??999)-(b.batch_output_per_million??999));
    if(!cheaper.length){hint.innerHTML=`<strong>Expensive model selected.</strong> Secondary translations usually don't need an expensive model — you can enable cheaper models in <b>Models</b>.`;hint.hidden=false;return}
    const rec=cheaper[0];
    hint.innerHTML=`<div><strong>Consider a cheaper model:</strong> ${esc(model.label)}${fmtBatch(model)} is categorized as <b>expensive</b>. For secondary text-to-text translations, cheaper options like ${cheaper.slice(0,3).map(m=>esc(m.label)+fmtBatch(m)).join(', ')} cost much less.</div><button type="button" class="btn small" data-action="pick-cheaper-model" data-model="${esc(rec.id)}">Switch to ${esc(rec.label)}</button>`;
    hint.hidden=false;
  }

  function pickCheaperModel(modelId){
    const sel=document.querySelector('[data-picker="translate-layer"] [data-role="model"]');
    if(!sel)return;
    sel.value=modelId;
    sel.dispatchEvent(new Event('change'));
  }

  function openAddLanguage(){
    const dlg=document.querySelector('#add-language-dialog');
    if(dlg&&!dlg.open){editingLanguage=null;document.querySelector('#add-lang-title span').textContent='Add a new language';document.querySelector('[data-action="layer-add"]').textContent='Add language';const language=document.querySelector('#tr-language');language.disabled=false;language.selectedIndex=0;document.querySelector('#tr-custom').hidden=true;document.querySelector('#tr-source').value='modern_turkish';document.querySelector('#tr-style').value='balanced';document.querySelector('#tr-prompt').value='';document.querySelector('#tr-prompt-field').hidden=true;updateSecondaryCostHint();dlg.showModal();}
  }

  function editLanguage(language){
    const plan=layerPlans.find(x=>x.language===language);
    const dlg=document.querySelector('#add-language-dialog');
    if(!plan||!dlg)return;
    editingLanguage=language;
    document.querySelector('#add-lang-title span').textContent=`Edit ${plan.label}`;
    document.querySelector('[data-action="layer-add"]').textContent='Save settings';
    const langSel=document.querySelector('#tr-language');
    if(![...langSel.options].some(x=>x.value===language))langSel.add(new Option(plan.label,language));
    langSel.value=language;langSel.disabled=true;
    document.querySelector('#tr-custom').hidden=true;
    document.querySelector('#tr-source').value=plan.source_layer;
    document.querySelector('#tr-style').value=plan.translation_style||'balanced';
    document.querySelector('#tr-prompt').value=plan.custom_prompt||'';
    document.querySelector('#tr-prompt-field').hidden=plan.translation_style!=='custom';
    const picker=document.querySelector('[data-picker="translate-layer"]');
    picker.querySelector('[data-role="model"]').value=plan.model;
    picker.querySelector('[data-role="model"]').dispatchEvent(new Event('change'));
    picker.querySelector('[data-role="effort"]').value=plan.effort;
    updateSecondaryCostHint();dlg.showModal();
  }

  function closeAddLanguage(){
    const dlg=document.querySelector('#add-language-dialog');
    if(dlg?.open)dlg.close();
  }

  async function addLayer(){
    const langSel=document.querySelector('#tr-language');
    let language=langSel.value,label=editingLanguage?layerPlans.find(x=>x.language===editingLanguage).label:[...langSel.selectedOptions][0].textContent;
    if(language==='custom'){language=document.querySelector('#tr-code').value.trim().toLowerCase();label=document.querySelector('#tr-label').value.trim()}
    if(!/^[a-z]{2,8}$/.test(language)||!label)throw Error('Enter a language code (e.g. de) and name.');
    const source_layer=document.querySelector('#tr-source').value;
    const choice=readPicker(document.querySelector('[data-picker="translate-layer"]'));
    const translation_style=document.querySelector('#tr-style').value;
    const custom_prompt=document.querySelector('#tr-prompt').value.trim();
    if(translation_style==='custom'&&!custom_prompt)throw Error('Enter custom translation instructions.');
    const payload={language,label,source_layer,...choice,translation_style,custom_prompt};
    await api(`${projectPath()}/translation-layers${editingLanguage?`/${encodeURIComponent(editingLanguage)}`:''}`,json(editingLanguage?'PUT':'POST',payload));
    closeAddLanguage();
    toast(editingLanguage?`Saved translation settings for ${label}.`:`Added ${label}. Click Translate on any batch in the grid to start.`);
    await jobs();
    document.querySelector('#batch-grid').open=true;
  }

  async function checkAllTranslations(){
    const r=await api(`${projectPath()}/translations/check-all`,json('POST',{}));
    const parts=[`Checked ${r.checked}`];
    if(r.imported)parts.push(`${r.imported} imported`);
    if(r.still_running)parts.push(`${r.still_running} still running`);
    if(r.errors?.length)parts.push(`${r.errors.length} error(s)`);
    toast(parts.join(' · '));
    await jobs();
    document.querySelector('#batch-grid').open=true;
  }

  return {jobs,planPilot,submitPilot,checkPilot,downloadPilot,reviewPilot,gridClick,rebuildPlan,openAddLanguage,editLanguage,closeAddLanguage,pickCheaperModel,addLayer,translateLayer,downloadLayer,checkAllTranslations};
}
