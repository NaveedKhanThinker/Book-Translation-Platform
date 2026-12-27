import {modelEffortPicker} from './model_picker.js';
const numberFromPage=id=>Number(String(id).replace(/[^0-9]/g,''));
const runPages=run=>(run.pages?.length?run.pages:run.batches.flatMap(batch=>batch.pages)).map(numberFromPage).filter(Number.isFinite);
const runCost=run=>run.batches.reduce((sum,batch)=>sum+Number(batch.incurred_usd||0),0);
const stageLabel=kind=>({translation:'Translation',review:'Review',benchmark:'Benchmark translation',evaluation:'Benchmark evaluation'})[kind]||kind;
const modelLabel=model=>({'claude-opus-5-6':'Claude Opus 5.6','claude-fable-5-2':'Claude Fable 5.2','gemini-4-carbon':'Gemini Carbon','gemini-4-neon':'Gemini Neon','gpt-6.3-astra':'GPT-6.3 Astra','gpt-6.2-sol':'GPT-6.2 Sol'})[model]||model;
const runModelLabel=run=>`${modelLabel(run.model)}${run.effort?` · ${run.effort}`:''}`;
const stageRank=kind=>({benchmark:0,evaluation:0,translation:1,review:2})[kind]??3;
const runSortLabels={workflow:'Workflow order · benchmark, translation, review','event-asc':'Event time · earliest first','event-desc':'Event time · latest first','import-desc':'Import time · newest first','page-asc':'PDF page · ascending','cost-desc':'Cost · highest first'};

function sortRuns(runs,sort){
  const workflow=(a,b)=>stageRank(a.kind)-stageRank(b.kind)
    ||(Number(a.workflow_order)||999999)-(Number(b.workflow_order)||999999)
    ||Math.min(...runPages(a))-Math.min(...runPages(b))
    ||String(a.created_at||'').localeCompare(String(b.created_at||''));
  const byEvent=(a,b)=>{
    const phase=stageRank(a.kind)<1?0:1,otherPhase=stageRank(b.kind)<1?0:1;
    if(phase!==otherPhase)return phase-otherPhase;
    if(phase===0)return workflow(a,b); // Judge times were not recorded; retain candidate/evaluation pairs.
    return (a.occurred_at&&b.occurred_at?String(a.occurred_at).localeCompare(String(b.occurred_at)):0)||workflow(a,b);
  };
  return [...runs].sort((a,b)=>{
    if(sort==='event-asc')return byEvent(a,b);
    if(sort==='event-desc')return -byEvent(a,b);
    if(sort==='import-desc')return String(b.created_at||'').localeCompare(String(a.created_at||''))||workflow(a,b);
    if(sort==='cost-desc')return runCost(b)-runCost(a)||workflow(a,b);
    if(sort==='page-asc')return Math.min(...runPages(a))-Math.min(...runPages(b))||workflow(a,b);
    return workflow(a,b);
  });
}

export function renderRunRows(runs,sort,money,esc){
  const candidateForEvaluation=new Map(runs.filter(run=>run.kind==='benchmark'&&run.workflow_order!=null).map(run=>[run.workflow_order+1,run]));
  return sortRuns(runs,sort).map(run=>{
    const numbers=runPages(run);
    const range=numbers.length<=6?numbers.map(n=>`PDF ${n}`).join(', '):`PDF ${Math.min(...numbers)}–${Math.max(...numbers)}`;
    const event=run.occurred_at
      ?(run.occurred_precision==='date'?`${esc(run.occurred_at.slice(0,10))} <small>date only</small>`:esc(new Date(run.occurred_at).toLocaleString()))
      :'<span class="batch-time-unknown">Time not recorded</span>';
    const candidate=run.kind==='evaluation'?candidateForEvaluation.get(run.workflow_order):null;
    const model=candidate?`Judges for ${runModelLabel(candidate)}`:runModelLabel(run);
    return `<tr><td>${esc(stageLabel(run.kind))}</td><td>${range||'—'}</td><td>${esc(model)}</td><td>${esc(run.status)}</td><td>${money(runCost(run))}</td><td>${event}</td><td>${run.created_at?esc(new Date(run.created_at).toLocaleString()):'—'}</td></tr>`;
  }).join('');
}

function stageCell(runs,money,esc){
  if(!runs.length)return '<div class="batch-stage empty"><span>Not recorded</span><small>Run this stage when ready</small></div>';
  const status=runs.every(run=>run.status==='validated')?'Validated':runs.at(-1).status;
  const model=[...new Set(runs.map(run=>runModelLabel(run)))].join(', ');
  return `<div class="batch-stage"><div class="batch-stage-top"><strong>${esc(model)}</strong><span class="batch-status ${esc(status)}">${esc(status)}</span></div><small>${runs.length} run${runs.length===1?'':'s'} · ${runs.reduce((n,run)=>n+run.batches.length,0)} batch${runs.reduce((n,run)=>n+run.batches.length,0)===1?'':'es'} · ${money(runs.reduce((n,run)=>n+runCost(run),0))} incurred</small></div>`;
}

function productionRows(runs,workflow,money,esc){
  const groups=new Map();
  for(const run of runs.filter(run=>run.kind==='translation'||run.kind==='review')){
    const pages=runPages(run);
    if(!pages.length)continue;
    const start=Math.min(...pages),end=Math.max(...pages),key=`${start}-${end}`;
    if(!groups.has(key))groups.set(key,{start,end,translation:[],review:[]});
    groups.get(key)[run.kind].push(run);
  }
  const active=workflow?.active_batch;
  if(active){
    const key=`${active.start_page}-${active.end_page}`;
    if(!groups.has(key))groups.set(key,{start:active.start_page,end:active.end_page,translation:[],review:[],active});
  }
  const ordered=[...groups.values()].sort((a,b)=>a.start-b.start||a.end-b.end);
  return ordered.length?ordered.map((group,index)=>`<div class="batch-sequence-row"><div class="batch-sequence-page"><span class="batch-sequence-number">${String(index+1).padStart(2,'0')}</span><div><strong>PDF ${group.start}–${group.end}</strong><small>${group.end-group.start+1} pages · source order</small></div></div>${group.active&&!group.translation.length?`<div class="batch-stage"><div class="batch-stage-top"><strong>${esc(modelLabel(group.active.model))}</strong><span class="batch-status ${esc(group.active.status)}">${esc(group.active.status)}</span></div><small>${esc(group.active.id)} · ${group.active.status==='planned'?'No provider request sent':'Cost pending provider response'}</small></div>`:stageCell(group.translation,money,esc)}${stageCell(group.review,money,esc)}<strong class="batch-sequence-cost">${group.active&&group.active.status!=='planned'?'Pending':money([...group.translation,...group.review].reduce((sum,run)=>sum+runCost(run),0))}</strong></div>`).join(''):'<div class="batch-empty">No translation batches recorded yet.</div>';
}

function pilotAction(workflow,perPage,money,esc,catalog){
  if(!workflow?.available)return `<div class="batch-empty">${esc(workflow?.reason||'This book does not have a connected local batch pipeline yet.')} Provider batch submission is unavailable for this project.</div>`;
  const active=workflow.active_batch;
  const folder=`<div class="batch-cli-location">Local pipeline: <code>${esc(workflow.cli_directory)}</code></div>`;
  if(!active){
    const next=workflow.next_start_page;
    return `<div class="batch-next"><div class="batch-next-main"><div class="batch-step-label">NEXT TRANSLATION</div><h3>PDF ${next}–${next+9}</h3><p>Ottoman transcription, Latin transliteration and modern Turkish in one response.</p>${modelEffortPicker({catalog,id:'plan',model:catalog.defaults.translation.model,effort:catalog.defaults.translation.effort,models:catalog.models.filter(m=>m.provider==='anthropic'&&m.enabled_primary!==false).map(m=>m.id),label:'Translation model'})}<div class="batch-plan-fields"><label>Pages per request<input id="pilot-pages-per-request" type="number" min="1" max="20" value="5"></label><label>Requests per batch<input id="pilot-requests-per-batch" type="number" min="1" max="20" value="2"></label></div><div id="pilot-plan-preview" class="batch-plan-preview">2 requests × 5 pages · PDF ${next}–${next+9} · about ${money(perPage*10)} based on prior batches</div><button class="btn primary" data-action="pilot-plan">Plan this batch</button><p class="batch-action-note">Planning renders scans and saves a local manifest. It does not call Anthropic.</p></div><div class="batch-next-aside"><strong>What happens next</strong><ol><li>Plan the page range here.</li><li>Inspect the saved plan, then submit the selected batch.</li><li>Check provider status and download the result.</li><li>Run Carbon review separately when the translation is validated.</li></ol></div></div>${folder}`;
  }
  const summary=`<div class="batch-active-summary"><span class="batch-status ${esc(active.status)}">${esc(active.status)}</span><strong>${esc(active.id)} · PDF ${active.start_page}–${active.end_page}</strong><span>${active.requests_per_batch} requests × ${active.pages_per_request} pages · ${esc(active.model)} · ${esc(active.effort)} effort</span></div>`;
  if(active.status==='planned')return `${summary}<div class="batch-request-grid">${(active.requests||[]).map((request,index)=>`<div><span>Request ${index+1}</span><strong>PDF ${Math.min(...request.pages)}–${Math.max(...request.pages)}</strong><small>${request.pages.length} scanned pages</small></div>`).join('')}</div><p>Output budget: ${Number(active.max_output_tokens||0).toLocaleString()} tokens per request. Uses the Anthropic key saved in Settings, then the local environment or config.md. Submission sends the scans through Anthropic Message Batches and incurs API cost.</p><div class="form-actions"><button class="btn primary" data-action="pilot-submit" data-batch="${esc(active.id)}">Submit ${esc(active.id)} to Anthropic</button></div>${folder}`;
  if(['submitted','processing','ended'].includes(active.status))return `${summary}<p>The provider batch is separate from Carbon review. Check its status, then download when it has ended.</p><div class="form-actions"><button class="btn" data-action="pilot-status" data-batch="${esc(active.id)}">Check provider status</button><button class="btn primary" data-action="pilot-download" data-batch="${esc(active.id)}">Download and validate</button></div><pre id="pilot-status-output" class="batch-provider-output" hidden></pre>${folder}`;
  return `${summary}<p>This batch needs inspection. No retry is started automatically. Use the local pipeline’s retry command for failed or incomplete requests, then return here.</p><pre class="batch-command">python -m src.cli retry --batch-id ${esc(active.id)} --dry-run</pre>${folder}`;
}

const LANGUAGE_PRESETS=[['ur','Urdu'],['ar','Arabic'],['en','English'],['fa','Persian'],['tr','Turkish'],['de','German'],['fr','French'],['custom','Other…']];
const GLOBE_ICON='<svg class="btn-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18"/><path d="M12 3a14 14 0 0 0 0 18"/></svg>';

export function renderJobs({project,runs,pages,findings=[],catalog,cost,workflow,layers=[],layerPlans=[],translations=[],runSort='workflow',money,esc}){
  const production=runs.filter(run=>run.kind==='translation'||run.kind==='review');
  const benchmarkRuns=runs.filter(run=>run.kind==='benchmark'||run.kind==='evaluation');
  const pilot=Boolean(workflow?.available);
  const costBy=cost.by_category||{};
  const perPage=pages.length?Number(costBy.translation||0)/pages.length:0;
  const latestValidated=[...(workflow?.batches||[])].reverse().find(batch=>batch.status==='validated');
  const reviewPending=latestValidated&&!production.some(run=>run.kind==='review'&&runPages(run).includes(latestValidated.start_page)&&runPages(run).includes(latestValidated.end_page));
  const inProgress=translations.filter(t=>t.status==='submitted').length;
  const checkAllBtn=inProgress?`<button type="button" class="btn" data-action="check-all-translations">Check ${inProgress} in progress</button>`:'';
  return `<div class="page-title"><div><h1>Batches & costs</h1><p>${esc(project.title)} · production batches follow PDF page order</p></div><div class="header-actions">${checkAllBtn}<button type="button" class="btn primary btn-lg add-lang-btn" data-action="open-add-language">${GLOBE_ICON}<span>Add a new language from existing translation</span></button></div></div>
  ${addLanguageDialog(layers,catalog,esc)}
  <div class="batch-cost-grid"><div class="batch-cost-card total"><span>All recorded spend</span><strong>${money(cost.incurred_usd)}</strong><small>Every translation attempt included</small></div><div class="batch-cost-card"><span>Production translation</span><strong>${money(costBy.translation)}</strong><small>${pilot?'Opus pilot batches':'Translation batches'}</small></div><div class="batch-cost-card"><span>Secondary translation</span><strong>${money(costBy.secondary_translation)}</strong><small>All languages and retranslations</small></div><div class="batch-cost-card"><span>Production review</span><strong>${money(costBy.review)}</strong><small>${pilot?'Carbon pilot batches':'Review batches'}</small></div><div class="batch-cost-card"><span>Benchmark + evaluation</span><strong>${money(Number(costBy.benchmark||0)+Number(costBy.evaluation||0))}</strong><small>${benchmarkRuns.length} run records</small></div></div>
  <section class="card batch-next-section"><div class="batch-section-head"><div><span class="batch-overline">CONTINUE THE BOOK</span><h2>${pilot?'Run the next Opus translation batch':'Batch submission'}</h2><p>One batch at a time. Submission, download, review and retry are separate actions.</p></div></div>${pilotAction(workflow,perPage,money,esc,catalog)}</section>
  <section class="card batch-sequence"><div class="batch-section-head"><div><span class="batch-overline">PRODUCTION PROGRESS</span><h2>Translation and review by page range</h2><p>Rows are sorted by PDF page number, ascending. Each row pairs Opus translation with its separate Carbon review. Open the batch grid below to act on a batch or jump into a page.</p></div><span class="batch-count">${production.length} recorded runs${workflow?.active_batch?' + 1 active local batch':''}</span></div><div class="batch-sequence-header"><span>PDF range</span><span>Translation</span><span>Review</span><span>Combined cost</span></div>${productionRows(production,workflow,money,esc)}</section>
  ${batchGrid({runs,workflow,pages,findings,catalog,layerPlans,translations,money,esc})}
  <section class="card batch-benchmark-summary"><div><span class="batch-overline">DIAGNOSTIC BENCHMARK</span><h2>Model comparisons</h2><p>${benchmarkRuns.length} ${pilot?'imported translation and judge-evaluation':'benchmark and evaluation'} records are counted in the benchmark spend above. ${pilot?'They used five non-consecutive diagnostic pages and are separate from the production sequence.':'They are shown separately from production translation and review.'}</p></div><button class="btn" data-action="show-benchmarks">View benchmark scores →</button></section>
  <details class="card batch-raw"><summary>All ${runs.length} recorded run records <span id="run-sort-summary">${esc(runSortLabels[runSort]||runSortLabels.workflow)}</span></summary><div class="batch-raw-toolbar"><label for="run-sort">Sort by</label><select id="run-sort"><option value="workflow" ${runSort==='workflow'?'selected':''}>Workflow order</option><option value="event-asc" ${runSort==='event-asc'?'selected':''}>Event time · earliest first</option><option value="event-desc" ${runSort==='event-desc'?'selected':''}>Event time · latest first</option><option value="import-desc" ${runSort==='import-desc'?'selected':''}>Import time · newest first</option><option value="page-asc" ${runSort==='page-asc'?'selected':''}>PDF page · ascending</option><option value="cost-desc" ${runSort==='cost-desc'?'selected':''}>Cost · highest first</option></select><span>Event time comes from source records when available. Import time shows when the record entered this app.</span></div><div class="table-wrap"><table class="data-table"><thead><tr><th>Stage</th><th>Pages</th><th>Model</th><th>Status</th><th>Incurred</th><th>Event time</th><th>Imported</th></tr></thead><tbody id="run-record-rows">${renderRunRows(runs,runSort,money,esc)}</tbody></table></div></details>`;
}


// ---- Batch grid -------------------------------------------------------------
const allDone=runs=>runs.length>0&&runs.every(run=>run.status==='validated');

function groupRanges(runs,workflow){
  const groups=new Map();
  for(const run of runs.filter(run=>run.kind==='translation'||run.kind==='review')){
    const pages=runPages(run);if(!pages.length)continue;
    const start=Math.min(...pages),end=Math.max(...pages),key=`${start}-${end}`;
    if(!groups.has(key))groups.set(key,{start,end,translation:[],review:[]});
    groups.get(key)[run.kind].push(run);
  }
  const active=workflow?.active_batch;
  if(active){
    const key=`${active.start_page}-${active.end_page}`;
    if(!groups.has(key))groups.set(key,{start:active.start_page,end:active.end_page,translation:[],review:[]});
    groups.get(key).active=active;
  }
  for(const slot of workflow?.plan||[]){
    const key=`${slot.start_page}-${slot.end_page}`;
    if(!groups.has(key))groups.set(key,{start:slot.start_page,end:slot.end_page,translation:[],review:[]});
    groups.get(key).slot=slot;
  }
  return [...groups.values()].sort((a,b)=>a.start-b.start||a.end-b.end);
}

function rowState(group,pages,findings,workflow){
  const inRange=pages.filter(p=>p.pdf_page_number>=group.start&&p.pdf_page_number<=group.end);
  const manifest=(workflow?.batches||[]).find(b=>b.start_page===group.start&&b.end_page===group.end);
  const translated=allDone(group.translation)||manifest?.status==='validated';
  const aiReviewed=allDone(group.review);
  const ids=new Set(inRange.map(p=>p.id));
  const found=findings.filter(f=>ids.has(f.page_id));
  const open=found.filter(f=>f.decision==='open').length;
  const need=!translated?'translate':!aiReviewed?'ai':open>0?'human':'done';
  const translationLabel=translated?'Translated':group.active?group.active.status:group.translation.length?group.translation.at(-1).status:'Not started';
  const reviewLabel=aiReviewed?'Reviewed':group.review.length?group.review.at(-1).status:'Not reviewed';
  return {inRange,manifest,translated,aiReviewed,found,open,need,translationLabel,reviewLabel,total:group.end-group.start+1};
}

function pageChips(group,st,esc){
  const byNumber=new Map(st.inRange.map(p=>[p.pdf_page_number,p]));
  const chips=[];
  for(let n=group.start;n<=group.end;n++){
    const page=byNumber.get(n);
    if(!page){chips.push(`<span class="page-chip missing" title="PDF ${n}: not translated yet">${n}</span>`);continue}
    const pf=st.found.filter(f=>f.page_id===page.id),open=pf.filter(f=>f.decision==='open').length;
    const tone=!st.aiReviewed?'translated':open?'open':'clear';
    const hint=!st.aiReviewed?'translated, awaiting AI review':open?`${open} finding${open===1?'':'s'} to decide`:pf.length?'all findings decided':'AI review found nothing';
    chips.push(`<button type="button" class="page-chip ${tone}" data-action="open-batch-page" data-page="${esc(page.id)}" data-start="${group.start}" data-end="${group.end}" title="PDF ${n}: ${hint}" aria-label="Review PDF page ${n}: ${hint}">${n}${open?`<b>${open}</b>`:''}</button>`);
  }
  return chips.join('');
}

function nextStep(group,st,esc,workflow){
  const batch=st.manifest?.id,active=group.active;
  if(!st.translated){
    if(active?.status==='planned')return `<button class="btn small primary" data-action="pilot-submit" data-batch="${esc(active.id)}">Submit translation</button>`;
    if(active&&['submitted','processing','ended'].includes(active.status))return `<button class="btn small" data-action="pilot-status" data-batch="${esc(active.id)}">Check status</button><button class="btn small primary" data-action="pilot-download" data-batch="${esc(active.id)}">Download</button>`;
    if(group.slot&&!(workflow?.active_batch)&&workflow.next_start_page===group.start)return '<button class="btn small primary" data-action="scroll-plan">Plan translation</button>';
    return group.slot?'<span class="muted">Queued</span>':'<button class="btn small" data-action="scroll-plan">Plan translation</button>';
  }
  if(!st.aiReviewed){
    return batch?`<button class="btn small primary" data-action="pilot-review" data-batch="${esc(batch)}">Run AI review</button>`:'<span class="muted">Imported record</span>';
  }
  if(st.open>0)return `<button class="btn small primary" data-action="first-open-page" data-start="${group.start}" data-end="${group.end}">Decide ${st.open} finding${st.open===1?'':'s'}</button>`;
  return '<span class="batch-status validated">Complete</span>';
}

function addLanguageDialog(layers,catalog,esc){
  const sourceOptions=(layers.length?layers:[{id:'modern_turkish',label:'Modern Turkish'}]).map(l=>`<option value="${esc(l.id)}" ${l.id==='modern_turkish'?'selected':''}>${esc(l.label)}</option>`).join('');
  const allowed=catalog.models.filter(m=>m.enabled_secondary!==false).map(m=>m.id);
  const first=allowed.includes(catalog.defaults.translation.model)?catalog.defaults.translation.model:allowed[0];
  return `<dialog id="add-language-dialog" class="modal-dialog" aria-labelledby="add-lang-title"><div class="modal-head"><h2 id="add-lang-title">${GLOBE_ICON}<span>Add a new language</span></h2><button type="button" class="icon-button" data-action="close-add-language" aria-label="Close">✕</button></div><p class="muted modal-note">Proper names appear in the target language. Moderately unfamiliar and difficult names are listed in source and target forms as page footnotes. The app keeps the output format fixed.</p><div class="modal-body"><div class="modal-row"><label>New language<select id="tr-language">${LANGUAGE_PRESETS.map(([c,l])=>`<option value="${c}">${esc(l)}</option>`).join('')}</select></label><label>Translate from<select id="tr-source">${sourceOptions}</select></label></div><div id="tr-custom" class="modal-row" hidden><label>Language code<input id="tr-code" maxlength="8" placeholder="e.g. de"></label><label>Language name<input id="tr-label" placeholder="e.g. German"></label></div>${modelEffortPicker({catalog,id:'translate-layer',model:first,effort:'',models:allowed,label:'AI model'})}<label class="field"><span>Translation style</span><select id="tr-style"><option value="faithful">Close to original wording</option><option value="balanced" selected>Faithful and clear</option><option value="natural">Natural and fluent</option><option value="custom">Custom instructions</option></select></label><label id="tr-prompt-field" class="field" hidden><span>Custom translation instructions</span><textarea id="tr-prompt" maxlength="12000" rows="7" placeholder="Describe your desired voice, terminology, and translation approach."></textarea></label><div id="secondary-cost-hint" class="cost-warning" hidden></div></div><div class="modal-actions"><button type="button" class="btn" data-action="close-add-language">Cancel</button><button type="button" class="btn primary" data-action="layer-add">Add language</button></div></dialog>`;
}

function layerCell(layer,group,st,translations,esc){
  const run=[...translations].reverse().find(t=>t.language===layer.language&&t.start_page===group.start&&t.end_page===group.end);
  if(run?.status==='validated')return `<span class="batch-status validated">Done</span><small>${run.page_count}/${st.total} pages</small><button class="btn small" data-action="layer-translate" data-lang="${esc(layer.language)}" data-label="${esc(layer.label)}" data-start="${group.start}" data-end="${group.end}">Retranslate</button>`;
  if(run?.status==='submitted')return `<button class="btn small" disabled title="Auto-checked in the background every minute until complete">Translating…</button>`;
  if(run?.status==='partial')return `<span class="batch-status partial" title="${esc(run.error_message||'')}">Partial</span><small>${run.page_count}/${st.total} pages</small><button class="btn small" data-action="layer-translate" data-lang="${esc(layer.language)}" data-label="${esc(layer.label)}" data-start="${group.start}" data-end="${group.end}">Retranslate</button>`;
  if(run?.status==='failed')return `<span class="batch-status planned" title="${esc(run.error_message||'')}">Failed</span><button class="btn small primary" data-action="layer-translate" data-lang="${esc(layer.language)}" data-label="${esc(layer.label)}" data-start="${group.start}" data-end="${group.end}">Retry</button>`;
  if(!st.inRange.length)return '<span class="muted">—</span>';
  return `<button class="btn small primary" data-action="layer-translate" data-lang="${esc(layer.language)}" data-label="${esc(layer.label)}" data-start="${group.start}" data-end="${group.end}">Translate</button>`;
}

function batchGrid({runs,workflow,pages,findings,catalog,layerPlans=[],translations=[],money,esc}){
  const groups=groupRanges(runs,workflow);
  const states=groups.map(g=>rowState(g,pages,findings,workflow));
  const count=pred=>states.filter(pred).length;
  const colCount=9+layerPlans.length;
  const rows=groups.map((g,i)=>{
    const st=states[i];
    const cost=[...g.translation,...g.review].reduce((sum,run)=>sum+runCost(run),0)+translations.filter(run=>run.start_page===g.start&&run.end_page===g.end).reduce((sum,run)=>sum+Number(run.cost_usd||0),0);
    const humanCell=!st.aiReviewed?'<span class="muted">—</span>':!st.found.length?'<span class="batch-status validated">No findings</span>':`<span class="batch-status ${st.open?'planned':'validated'}">${st.found.length-st.open}/${st.found.length} decided</span>`;
    const pct=Math.round(st.inRange.length/st.total*100);
    const extraCells=layerPlans.map(layer=>`<td class="grid-actions">${layerCell(layer,g,st,translations,esc)}</td>`).join('');
    return `<tr class="batch-grid-row" data-need="${st.need}"><th scope="row"><strong>${String(i+1).padStart(2,'0')} · PDF ${g.start}–${g.end}</strong><small>${st.manifest?esc(st.manifest.id):g.active?esc(g.active.id):g.slot?'queued':'imported'}</small></th>
<td><div class="grid-progress" role="img" aria-label="${st.inRange.length} of ${st.total} pages stored"><span style="width:${pct}%"></span></div><small>${st.inRange.length}/${st.total} pages</small></td>
<td><span class="batch-status ${st.translated?'validated':esc(st.translationLabel)}">${esc(st.translationLabel)}</span></td>
<td><span class="batch-status ${st.aiReviewed?'validated':esc(st.reviewLabel)}">${esc(st.reviewLabel)}</span></td>
<td>${humanCell}</td>
<td>${st.aiReviewed?`${st.open} open / ${st.found.length}`:'—'}</td>
<td>${money(cost)}</td>
<td class="grid-actions">${nextStep(g,st,esc,workflow)}</td>${extraCells}
<td><button type="button" class="btn small" data-action="toggle-batch-pages" aria-expanded="false" ${st.inRange.length?'':'disabled'}>Pages ▾</button></td></tr>
<tr class="batch-grid-pages" data-need="${st.need}" hidden><td colspan="${colCount}"><div class="page-chip-head"><strong>PDF ${g.start}–${g.end}</strong><span>Select a page to open it in the reader. You can step through this batch and return here.</span></div><div class="page-chip-strip">${pageChips(g,st,esc)}</div><div class="page-chip-legend"><span><i class="page-chip missing"></i>Not translated</span><span><i class="page-chip translated"></i>Awaiting AI review</span><span><i class="page-chip open"></i>Findings to decide</span><span><i class="page-chip clear"></i>Done</span></div></td></tr>`;
  }).join('');
  const reviewPicker=modelEffortPicker({catalog,id:'review',model:catalog.defaults.review.model,effort:catalog.defaults.review.effort,label:'AI review model'});
  const extraHeaders=layerPlans.map(layer=>`<th>${esc(layer.label)} <button type="button" class="btn small" data-action="edit-language" data-lang="${esc(layer.language)}">Edit</button><small>${esc(modelLabel(layer.model))} · ${esc(layer.translation_style||'balanced')} · no AI review</small></th>`).join('');
  const langStat=layerPlans.length?` · ${layerPlans.length} extra language${layerPlans.length===1?'':'s'}`:'';
  return `<details class="card batch-grid-card" id="batch-grid" ${runs.length?'':'open'}><summary><span><span class="batch-overline">BATCH GRID</span> <strong>All ${groups.length} batches</strong></span><span class="batch-grid-stats">${count(s=>s.translated)} translated · ${count(s=>s.aiReviewed)} AI reviewed · ${count(s=>s.need==='done')} fully reviewed${langStat}</span></summary>
${manifestPanel(workflow,catalog)}<div class="batch-grid-toolbar"><label>Show<select id="grid-filter"><option value="all">All batches</option><option value="translate">Needs translation</option><option value="ai">Needs AI review</option><option value="human">Needs human review</option><option value="done">Complete</option></select></label>${reviewPicker}<span class="muted">AI review actions in the grid use this model.</span></div>
<div class="table-wrap"><table class="data-table batch-grid"><thead><tr><th>Batch</th><th>Pages stored</th><th>Translated</th><th>AI review</th><th>Human review</th><th>Findings</th><th>Cost</th><th>Next step</th>${extraHeaders}<th><span class="sr-only">Pages</span></th></tr></thead><tbody>${rows||`<tr><td colspan="${colCount}" class="muted">No batches recorded yet.</td></tr>`}</tbody></table></div></details>`;
}

function manifestPanel(workflow,catalog){
  const plan=workflow?.plan||[];
  if(!workflow?.available)return '';
  const started=plan.filter(x=>x.local_batch_id).length,queued=plan.length-started,total=Math.max(0,...plan.map(x=>x.end_page));
  const next=plan.find(x=>!x.local_batch_id)||plan.at(-1)||{pages_per_request:5,requests_per_batch:2};
  return `<div class="manifest-panel"><div><strong>Batch manifest</strong><p class="muted">${plan.length?`${plan.length} batches cover PDF 1\u2013${total}: ${started} started, ${queued} queued. Rebuilding only changes queued batches.`:'No manifest saved yet. Build it once benchmarking is done, before translating.'}</p></div><div class="manifest-fields"><label>Pages per request<input id="plan-ppr" type="number" min="1" max="20" value="${next.pages_per_request}"></label><label>Requests per batch<input id="plan-rpb" type="number" min="1" max="20" value="${next.requests_per_batch}"></label><label>Total PDF pages<input id="plan-total" type="number" min="1" value="${total||''}" placeholder="auto"></label>${modelEffortPicker({catalog,id:'manifest',model:next.model||catalog.defaults.translation.model,effort:next.effort||catalog.defaults.translation.effort,models:catalog.models.filter(m=>m.provider==='anthropic').map(m=>m.id),label:'Translation model'})}<button class="btn" data-action="rebuild-plan">${plan.length?'Rebuild queued batches':'Build manifest'}</button></div></div>`;
}
