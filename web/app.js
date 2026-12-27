import {createJobsController} from './jobs_controller.js';
import {createCostExplorerController} from './cost_explorer.js';
import {createPreviewController} from './preview.js';
import {createModelsController} from './models.js';
import {FALLBACK_CATALOG,modelEffortPicker,readPicker,wirePickers,modelLabel} from './model_picker.js';
const API='/api';
const app=document.querySelector('#app');
const state={projects:[],project:null,view:'library',pages:[],page:0,findings:[],runs:[],benchmarks:[],pilotWorkflow:null,pilotCostPerPage:0,catalog:FALLBACK_CATALOG,batchScope:null};
const $=(s)=>document.querySelector(s);
const money=(n)=>'$'+Number(n||0).toFixed(4);
const esc=(v)=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function api(path,options={}){const r=await fetch(API+path,options);if(!r.ok){const body=await r.json().catch(()=>({}));throw Error(typeof body.detail==='string'?body.detail:`Request failed (${r.status})`)}return r.json()}
const json=(method,body)=>({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
const {preview,previewClick}=createPreviewController({state,app,api,setNav,closeScan,esc});
const {models,syncModels,saveModelCost}=createModelsController({state,app,api,json,setNav,closeScan,esc,toast});
const {jobs,planPilot,submitPilot,checkPilot,downloadPilot,reviewPilot,gridClick,rebuildPlan,openAddLanguage,editLanguage,closeAddLanguage,pickCheaperModel,addLayer,translateLayer,downloadLayer,checkAllTranslations}=createJobsController({state,app,api,json,setNav,closeScan,money,esc,toast,openBatchPage});
const {costExplorer}=createCostExplorerController({app,api,setNav,closeScan,esc});
function toast(message){const el=$('#toast');el.textContent=message;el.hidden=false;clearTimeout(window.toastTimer);window.toastTimer=setTimeout(()=>el.hidden=true,4500)}
function title(name,sub='',action=''){return `<div class="page-title"><div><h1>${esc(name)}</h1>${sub?`<p>${esc(sub)}</p>`:''}</div>${action}</div>`}
function setNav(view){state.view=view;saveRoute();for(const item of ['library','book','preview','benchmarks','jobs','costs','models','settings']){const el=$('#nav-'+item);el.classList.toggle('active',view===item);if(item==='book'||item==='preview'||item==='benchmarks'||item==='jobs')el.hidden=!state.project}const bar=$('#context-bar');bar.hidden=!state.project||view==='costs';bar.innerHTML=state.project?`Current book · <b>${esc(state.project.title)}</b>`:''}
async function refreshProjects(){state.projects=await api('/projects');if(state.project)state.project=state.projects.find(p=>p.id===state.project.id)||null}
async function library(){await refreshProjects();setNav('library');closeScan();const cost=await api('/portfolio/costs');app.innerHTML=title('Your library','One project per book. Costs stay with their book.',`<button class="btn primary" data-action="new-project">+ New book project</button>`)+`<div class="metric-grid"><div class="card pad"><div class="metric-label">All projects · incurred</div><div class="metric-value">${money(cost.incurred_usd)}</div></div><div class="card pad"><div class="metric-label">Books</div><div class="metric-value">${state.projects.length}</div></div></div><div class="library-list">${state.projects.map(p=>`<article class="card book-row"><div><h3>${esc(p.title)}</h3><p>${esc(p.source_language)} · ${p.uploaded?'Source uploaded':'Awaiting source'}</p></div><div class="row"><div><div class="muted tiny">Incurred</div><div class="cost">${money(p.cost_usd)}</div></div><button class="btn" data-action="open-project" data-id="${esc(p.id)}">Open book →</button></div></article>`).join('')||'<div class="card pad muted">Create a book project to begin.</div>'}</div>`}
async function openProject(id){
  await refreshProjects();
  const project=state.projects.find(p=>p.id===id);
  if(!project)throw Error('Project not found');
  await loadProject(project);
  await book();
}
async function loadProject(project){
  const {id}=project;
  state.project=project;
  [state.pages,state.findings,state.runs,state.benchmarks]=await Promise.all([api(`/projects/${id}/pages`),api(`/projects/${id}/findings`),api(`/projects/${id}/runs`),api(`/projects/${id}/benchmarks`)]);state.page=0;state.batchScope=null;
}
function pageImage(p){return `${API}/projects/${state.project.id}/pages/${p.id}/image`}
function findingCard(f){const d=f.detail||{};const impact=d.urdu_impact;const body=`<div class="block-head"><span class="pill">${esc(d.severity||'finding')}</span><span>${esc(d.issue_type||'Review comment')}</span></div><p><b>Reviewer:</b> ${esc(f.issue)}</p>${d.ottoman_evidence||d.source_evidence?`<p><b>Source evidence:</b> ${esc(d.ottoman_evidence||d.source_evidence)}</p>`:''}<p><b>Opus:</b> ${esc(f.original)}</p><p><b>Carbon suggestion:</b> ${esc(f.suggestion)}</p>${impact?`<details><summary>Meaning impact in Urdu</summary><pre>${esc(JSON.stringify(impact,null,2))}</pre></details>`:''}<div class="row"><select data-role="decision" aria-label="Decision"><option value="open">Undecided</option><option value="accepted" ${f.decision==='accepted'?'selected':''}>Accept</option><option value="rejected" ${f.decision==='rejected'?'selected':''}>Reject</option><option value="amended" ${f.decision==='amended'?'selected':''}>Amend</option></select><input data-role="amendment" placeholder="Amended wording" value="${esc(f.amendment)}"><button class="btn small" data-action="save-finding" data-id="${esc(f.id)}">Save decision</button></div>`;const decided=f.decision==='accepted'||f.decision==='rejected'||f.decision==='amended';if(!decided)return `<article class="finding ${esc(d.severity||'')}" data-finding="${esc(f.id)}">${body}</article>`;const label=f.decision[0].toUpperCase()+f.decision.slice(1);return `<details class="finding finding-decided decision-${esc(f.decision)}" data-finding="${esc(f.id)}"><summary><span class="decision-pill ${esc(f.decision)}">${label}</span><span class="pill">${esc(d.severity||'finding')}</span><span class="finding-summary-title">${esc(d.issue_type||'Review comment')}</span>${f.amendment?`<span class="muted finding-amend-preview">· ${esc(f.amendment)}</span>`:''}</summary><div class="finding-decided-body">${body}</div></details>`}
function showPage(index,keepScroll=false){if(!state.pages.length)return;state.page=Math.max(0,Math.min(index,state.pages.length-1));saveRoute(true);const p=state.pages[state.page],data=p.content||{},blocks=data.content_blocks||[];document.querySelectorAll('.page-index-list button').forEach((el,i)=>{el.classList.toggle('active',i===state.page);el.setAttribute('aria-current',i===state.page?'page':'false')});const fs=state.findings.filter(f=>f.page_id===p.id);$('#reader-content').innerHTML=scopeBanner(p)+`<div class="reader-header"><div><div class="eyebrow">${esc(state.project.title)} · ${esc(p.page_type)}</div><h2>PDF page ${p.pdf_page_number}${data.printed_page_label?' · printed '+esc(data.printed_page_label):''}</h2></div><div class="muted">${blocks.length} blocks · ${fs.length} findings</div></div>${p.image_available?`<div class="card scan-strip"><img class="scan-thumb" src="${pageImage(p)}" alt="Scan of PDF page ${p.pdf_page_number}" data-action="pin-scan"><div><strong>Original scanned page</strong><div class="muted">Click the thumbnail to pin a larger preview while you scroll.</div><button class="btn small" data-action="pin-scan">Open pinned scan</button></div></div>`:''}${blocks.map(b=>`<article class="card block"><div class="block-head"><span class="pill">${esc(b.type||'text')}</span><span>${esc(b.block_id||'')}</span></div><div class="language-grid"><div class="language ottoman"><b>Ottoman Arabic</b>${esc(b.ottoman_arabic||'')}</div><div class="language"><b>Latin transliteration</b>${esc(b.ottoman_latin||'')}</div><div class="language"><b>Modern Turkish</b>${esc(b.modern_turkish||'')}</div></div></article>`).join('')}<div class="section-head"><h2>Carbon review · ${fs.length} findings</h2></div>${fs.map(findingCard).join('')||'<div class="card pad muted">No findings recorded for this page.</div>'}<details class="card metadata"><summary>Glossary, translator notes and ambiguities</summary><pre>${esc(JSON.stringify({glossary:data.glossary,translator_notes:data.translator_notes,ambiguous_readings:data.ambiguous_readings,quality_assessment:data.quality_assessment},null,2))}</pre></details>`;if(!$('#scan-preview').hidden){$('#scan-preview-title').textContent=`PDF page ${p.pdf_page_number}`;$('#scan-preview-image').src=pageImage(p)}if(!keepScroll)window.scrollTo({top:0,behavior:'instant'})}
function pageStatus(p){const fs=state.findings.filter(f=>f.page_id===p.id);if(!fs.length)return {cls:'status-clean',open:0,hint:'No findings'};const open=fs.filter(f=>f.decision==='open').length;if(open)return {cls:'status-open',open,hint:`${open} open finding${open===1?'':'s'} of ${fs.length}`};if(fs.some(f=>f.decision==='amended'))return {cls:'status-amended',open:0,hint:`All ${fs.length} decided (amended)`};if(fs.some(f=>f.decision==='rejected'))return {cls:'status-rejected',open:0,hint:`All ${fs.length} decided (rejected)`};return {cls:'status-accepted',open:0,hint:`All ${fs.length} accepted`}}
function pageIndexHtml(){return state.pages.map((p,i)=>{const st=pageStatus(p);return `<button type="button" class="${st.cls}" data-action="page" data-index="${i}" title="PDF ${p.pdf_page_number}: ${esc(st.hint)}" aria-label="PDF page ${p.pdf_page_number}, ${esc(p.page_type.replaceAll('_',' '))}, ${esc(st.hint)}"><span class="page-number">${p.pdf_page_number}</span><span class="page-label">${esc(p.page_type.replaceAll('_',' '))}</span>${st.open?`<span class="page-open-badge">${st.open}</span>`:''}</button>`}).join('')}
async function book(){setNav('book');app.innerHTML=title(state.project.title,`${state.pages.length} pages in this project · ${state.project.source_language}`)+`<div class="reader-layout"><aside class="card page-index" aria-label="Page index"><h2>Page index <span class="muted">${state.pages.length}</span></h2><div class="page-status-legend"><span><i class="status-open"></i>Open</span><span><i class="status-accepted"></i>Accepted</span><span><i class="status-amended"></i>Amended</span><span><i class="status-rejected"></i>Rejected</span><span><i class="status-clean"></i>None</span></div><div class="page-index-list">${pageIndexHtml()}</div></aside><div class="reader" id="reader-content"></div></div>`;if(state.pages.length)showPage(state.page,true);else app.insertAdjacentHTML('beforeend',`<section class="card pad"><h2>Book source</h2>${state.project.uploaded?`<p>${esc(state.project.source_filename||'Source uploaded')}. Page extraction is not configured yet.</p>`:`<input id="upload-file" type="file"><button class="btn primary" data-action="upload">Upload source</button>`}</section>`)}
let scanZoom=1,scanBaseWidth=0;
function setScanZoom(value,refit=false){if(refit||!scanBaseWidth)scanBaseWidth=Math.max(1,$('#scan-preview-body').clientWidth-24);scanZoom=Math.max(1,Math.min(4,value));$('#scan-preview-image').style.width=`${Math.round(scanBaseWidth*scanZoom)}px`;$('#scan-zoom-out').disabled=scanZoom===1;$('#scan-zoom-in').disabled=scanZoom===4;$('#scan-zoom-reset').textContent=scanZoom===1?'Fit':`${Math.round(scanZoom*100)}%`}
function pinScan(){const p=state.pages[state.page];if(!p?.image_available)return;$('#scan-preview-title').textContent=`PDF page ${p.pdf_page_number}`;$('#scan-preview-image').src=pageImage(p);$('#scan-preview').hidden=false;setScanZoom(1,true)}
function startScanResize(e){if(e.button!==0)return;e.preventDefault();const panel=$('#scan-preview'),edge=e.currentTarget.dataset.resize,grip=e.currentTarget,rect=panel.getBoundingClientRect(),startX=e.clientX,startY=e.clientY;panel.style.left=`${rect.left}px`;panel.style.right='auto';panel.style.top=`${rect.top}px`;panel.style.width=`${rect.width}px`;panel.style.height=`${rect.height}px`;grip.setPointerCapture(e.pointerId);const clamp=(value,min,max)=>Math.max(min,Math.min(max,value));const move=event=>{const dx=event.clientX-startX,dy=event.clientY-startY,minWidth=Math.min(300,window.innerWidth-16),minHeight=Math.min(240,window.innerHeight-16);let left=rect.left,right=rect.right,top=rect.top,bottom=rect.bottom;if(edge.includes('w'))left=clamp(rect.left+dx,8,right-minWidth);if(edge.includes('e'))right=clamp(rect.right+dx,left+minWidth,window.innerWidth-8);if(edge.includes('n'))top=clamp(rect.top+dy,8,bottom-minHeight);if(edge.includes('s'))bottom=clamp(rect.bottom+dy,top+minHeight,window.innerHeight-8);panel.style.left=`${left}px`;panel.style.top=`${top}px`;panel.style.width=`${right-left}px`;panel.style.height=`${bottom-top}px`};const stop=()=>{grip.removeEventListener('pointermove',move);grip.removeEventListener('pointerup',stop);grip.removeEventListener('pointercancel',stop)};grip.addEventListener('pointermove',move);grip.addEventListener('pointerup',stop);grip.addEventListener('pointercancel',stop)}
function closeScan(){$('#scan-preview').hidden=true;$('#scan-preview-image').removeAttribute('src')}
function benchmarkTone(value){if(value==null)return 'unavailable';const n=Number(value);return n>=92?'excellent':n>=90?'strong':n>=85?'caution':n>=75?'weak':'poor'}
function benchmarkNumber(value,digits=0){return value==null?'—':Number(value).toFixed(digits).replace(/\.0$/,'')}
async function renderBenchmarks(){
  if(!state.project)return library();
  setNav('benchmarks');closeScan();
  const rows=[...state.benchmarks].sort((a,b)=>Number(b.mean_score)-Number(a.mean_score));
  const sample=rows[0]?.pages||[];
  const leader=rows[0];
  const valuePick=rows.filter(r=>Number(r.mean_score)>=90).sort((a,b)=>Number(a.translation_cost_usd)-Number(b.translation_cost_usd))[0]||null;
  const judge=(r,name)=>benchmarkNumber(r.judge_scores?.[name],1);
  const percent=v=>v==null?'—':`${benchmarkNumber(v,1)}%`;
  app.innerHTML=`<section class="benchmark-hero"><div><div class="benchmark-kicker">TRANSLATION QUALITY · URDU</div><h1>Benchmark results</h1><p>Compare API-key translations of ${esc(state.project.title)} across a diagnostic sample.</p></div><div class="benchmark-sample"><span>${sample.length} sample pages</span><span>3 independent judges</span><span>${rows.length} model configurations</span></div></section>`
    +(rows.length?`<div class="benchmark-highlights"><article class="benchmark-highlight best"><span class="benchmark-highlight-label">Highest three-judge score</span><strong>${benchmarkNumber(leader.mean_score,1)} <small>/ 100</small></strong><span>${esc(leader.model)} · ${esc(leader.effort)} effort</span></article>${valuePick?`<article class="benchmark-highlight value"><span class="benchmark-highlight-label">Lowest translation cost with score ≥ 90</span><strong>${money(Number(valuePick.translation_cost_usd)/sample.length)} <small>/ page</small></strong><span>${esc(valuePick.model)} · ${benchmarkNumber(valuePick.mean_score,1)} mean score</span></article>`:''}<article class="benchmark-highlight pages"><span class="benchmark-highlight-label">Diagnostic PDF pages</span><strong>${sample.length} <small>pages</small></strong><span>${sample.map(p=>p.pdf_page).join(' · ')}</span></article></div>`:'')
    +`<section class="benchmark-results card"><div class="benchmark-results-head"><div><h2>Model comparison</h2><p>Scores are out of 100. Costs are actual charges for the sample; the book estimate covers translation only.</p><span class="benchmark-scroll-hint">Scroll the table sideways to see all costs →</span></div><div class="benchmark-legend"><span><i class="excellent"></i>92–100</span><span><i class="strong"></i>90–91</span><span><i class="caution"></i>85–89</span><span><i class="weak"></i>75–84</span><span><i class="poor"></i>&lt;75</span></div></div>`
    +(rows.length?`<div class="benchmark-table-scroll"><table class="benchmark-table"><thead><tr><th scope="col">Translation model</th><th scope="col">Neon<br><small>Judge 1</small></th><th scope="col">Astra<br><small>Judge 2</small></th><th scope="col">Opus<br><small>Judge 3</small></th><th scope="col">Three-judge mean</th><th scope="col">Prose</th><th scope="col">Poetry</th><th scope="col">Translation<br><small>sample</small></th><th scope="col">Evaluation<br><small>sample</small></th><th scope="col">Total<br><small>sample</small></th><th scope="col">Full book<br><small>translation estimate</small></th></tr></thead><tbody>${rows.map((r,i)=>{const score=Number(r.mean_score),tone=benchmarkTone(score),best=r===leader,value=r===valuePick,full=Number(r.details?.full_book_translation_estimate_usd);return `<tr class="${best?'benchmark-row-best':value?'benchmark-row-value':''}"><th scope="row"><div class="benchmark-model"><span class="benchmark-rank">${String(i+1).padStart(2,'0')}</span><div><strong>${esc(r.model)}</strong><div class="benchmark-model-meta">${esc(r.effort)} effort · ${esc(r.api_model)}</div>${best?'<span class="benchmark-badge top">Top score</span>':value?'<span class="benchmark-badge economical">Best value ≥90</span>':''}</div></div></th><td class="benchmark-judge">${judge(r,'Neon')}</td><td class="benchmark-judge">${judge(r,'Astra')}</td><td class="benchmark-judge">${judge(r,'Claude Opus 5.6')}</td><td><div class="benchmark-score ${tone}" role="meter" aria-label="${esc(r.model)} three-judge mean" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${score}"><strong>${benchmarkNumber(score,1)}</strong><span class="benchmark-track"><span style="width:${Math.max(0,Math.min(100,score))}%"></span></span></div></td><td><span class="benchmark-accuracy ${benchmarkTone(r.prose_accuracy)}">${percent(r.prose_accuracy)}</span></td><td><span class="benchmark-accuracy ${benchmarkTone(r.poetry_accuracy)}">${percent(r.poetry_accuracy)}</span></td><td class="benchmark-money">${money(r.translation_cost_usd)}</td><td class="benchmark-money">${money(r.evaluation_cost_usd)}</td><td class="benchmark-money total">${money(r.total_cost_usd)}</td><td class="benchmark-money projection">${Number.isFinite(full)?'$'+full.toFixed(2):'—'}</td></tr>`}).join('')}</tbody></table></div>`:'<div class="benchmark-empty">No benchmark results have been recorded for this book.</div>')
    +`<div class="benchmark-footnote">Each judge has equal weight in the mean. Prose and poetry figures are separate accuracy measures from the benchmark. Full book figures are projections based on the sample’s translation cost.</div></section>`;
}
async function renderSettings(){
  setNav('settings');closeScan();
  const [creds,instructions]=await Promise.all([api('/settings/credentials'),api('/settings/language-instructions')]);
  const promptCards=instructions.map(item=>`<article class="card instruction-card" data-instruction="${esc(item.key)}"><div class="instruction-heading"><div><h3>${esc(item.key)}</h3><small>${esc(item.key.startsWith('sources/')?'Source language':item.key.startsWith('targets/')?'Target language':item.key.startsWith('pairs/')?'Language pair':'Shared guidance')}</small></div><label class="instruction-toggle"><input type="checkbox" data-instruction-enabled ${item.enabled?'checked':''}> Enabled</label></div><textarea data-instruction-text rows="6" aria-label="Instruction text for ${esc(item.key)}">${esc(item.text)}</textarea><div class="instruction-actions"><button type="button" class="btn small primary" data-action="save-instruction">Save instruction</button><button type="button" class="btn small" data-action="reset-instruction">Reset to original</button><span class="muted tiny">${item.text===item.original?'Using original Markdown':'Edited in app settings'}</span></div></article>`).join('');
  app.innerHTML=title('Settings','Provider connections and secondary translation instructions.')+`<section class="card pad section"><h2>API credentials</h2><p class="muted">Keys are encrypted by the local API and never shown again.</p><form id="key-form" class="row"><select id="provider"><option value="anthropic">Anthropic Claude</option><option value="google">Google Gemini</option><option value="openai">OpenAI</option></select><input id="secret" type="password" placeholder="API key" autocomplete="off" required><button class="btn primary">Save key</button></form></section><section class="card pad section"><h2>Configured providers</h2>${creds.map(c=>`<p>${esc(c.provider)} · configured · ${esc(c.updated_at)}</p>`).join('')||'<p class="muted">No keys saved.</p>'}</section><section class="section"><div class="section-head"><div><h2>Secondary translation language instructions</h2><p class="muted">Edit source, target, and language pair guidance. Enable each instruction independently.</p></div></div><div class="instruction-list">${promptCards}</div></section>`;
  $('#key-form').addEventListener('submit',async e=>{e.preventDefault();try{await api('/settings/credentials',json('PUT',{provider:$('#provider').value,api_key:$('#secret').value}));toast('Credential saved');settings()}catch(err){toast(err.message)}});
  app.querySelectorAll('[data-instruction]').forEach(card=>{const key=card.dataset.instruction,checkbox=card.querySelector('[data-instruction-enabled]'),textarea=card.querySelector('[data-instruction-text]');checkbox.onchange=async()=>{try{await api('/settings/language-instructions',json('PUT',{key,enabled:checkbox.checked,text:textarea.value}));toast('Instruction setting saved')}catch(err){checkbox.checked=!checkbox.checked;toast(err.message)}};card.querySelector('[data-action="save-instruction"]').onclick=async()=>{try{await api('/settings/language-instructions',json('PUT',{key,enabled:checkbox.checked,text:textarea.value}));toast('Instruction saved')}catch(err){toast(err.message)}};card.querySelector('[data-action="reset-instruction"]').onclick=async()=>{try{const result=await api(`/settings/language-instructions/${encodeURIComponent(key)}/reset`,json('POST',{}));textarea.value=result.text;await api('/settings/language-instructions',json('PUT',{key,enabled:checkbox.checked,text:result.text}));toast('Reset to original instruction')}catch(err){toast(err.message)}}});
}

async function createProject(){const name=prompt('Book title');if(!name)return;const language=prompt('Source language','und')||'und';const p=await api('/projects',json('POST',{title:name,source_language:language}));await openProject(p.id)}
async function upload(){const file=$('#upload-file')?.files[0];if(!file)return;const data=new FormData();data.append('file',file);const r=await fetch(`${API}/projects/${state.project.id}/upload`,{method:'POST',body:data});if(!r.ok)throw Error(await r.text());toast('Book source uploaded');await openProject(state.project.id)}
async function saveFinding(id){const card=document.querySelector(`[data-finding="${id}"]`),decision=card.querySelector('[data-role="decision"]').value,amendment=card.querySelector('[data-role="amendment"]').value;await api(`/findings/${id}`,json('PATCH',{decision,amendment}));state.findings=await api(`/projects/${state.project.id}/findings`);const list=$('.page-index-list');if(list)list.innerHTML=pageIndexHtml();showPage(state.page,true);toast('Decision saved')}
document.body.addEventListener('click',async e=>{const button=e.target.closest('[data-action]');if(!button)return;button.disabled=true;try{switch(button.dataset.action){case'new-project':await createProject();break;case'open-project':await openProject(button.dataset.id);break;case'page':showPage(+button.dataset.index);break;case'pin-scan':pinScan();break;case'upload':await upload();break;case'save-finding':await saveFinding(button.dataset.id);break;case'pilot-plan':await planPilot();break;case'pilot-submit':await submitPilot(button.dataset.batch);break;case'pilot-status':await checkPilot(button.dataset.batch);break;case'pilot-download':await downloadPilot(button.dataset.batch);break;case'preview-download':case'preview-prev':case'preview-next':await previewClick(button);break;case'pick-cheaper-model':pickCheaperModel(button.dataset.model);break;case'sync-models':await syncModels();break;case'save-model-cost':await saveModelCost(button.dataset.id);break;case'open-add-language':openAddLanguage();break;case'edit-language':editLanguage(button.dataset.lang);break;case'close-add-language':closeAddLanguage();break;case'layer-add':await addLayer();break;case'layer-translate':await translateLayer(button.dataset.lang,button.dataset.label,+button.dataset.start,+button.dataset.end,button);break;case'layer-download':await downloadLayer(button.dataset.id);break;case'check-all-translations':await checkAllTranslations();break;case'rebuild-plan':await rebuildPlan();break;case'pilot-review':await reviewPilot(button.dataset.batch);break;case'toggle-batch-pages':case'scroll-plan':case'open-batch-page':case'first-open-page':gridClick(button);break;case'scope-prev':stepScope(-1);break;case'scope-next':stepScope(1);break;case'scope-next-open':nextOpenInScope();break;case'scope-back':backToBatches();break;case'add-benchmark-config':addBenchmarkConfig();break;case'remove-benchmark-config':button.closest('.model-picker').remove();syncBenchmarkLimit();break;case'plan-benchmark':await planBenchmark();break;case'show-benchmarks':await benchmarks();break}}catch(err){toast(err.message)}finally{button.disabled=false}});
$('#brand').onclick=library;$('#nav-library').onclick=library;$('#nav-book').onclick=()=>{state.batchScope=null;book()};$('#nav-preview').onclick=preview;$('#nav-benchmarks').onclick=benchmarks;$('#nav-jobs').onclick=jobs;$('#nav-costs').onclick=costExplorer;$('#nav-models').onclick=models;$('#nav-settings').onclick=settings;$('#scan-close').onclick=closeScan;$('#scan-zoom-out').onclick=()=>setScanZoom(scanZoom-.25);$('#scan-zoom-in').onclick=()=>setScanZoom(scanZoom+.25);$('#scan-zoom-reset').onclick=()=>setScanZoom(1,true);document.querySelectorAll('.scan-resize-edge').forEach(edge=>edge.addEventListener('pointerdown',startScanResize));document.addEventListener('keydown',e=>{if(e.key==='Escape')closeScan()});
const screens={library,book,preview,benchmarks,jobs,costs:costExplorer,models,settings};
const bookScreens=new Set(['book','preview','benchmarks','jobs']);
let restoring=false;

function saveRoute(replace=false){
  if(restoring)return;
  const url=new URL(location.href);
  const params=url.searchParams;
  const {view,project,batchScope}=state;
  for(const key of ['view','project','page','batch','grid'])params.delete(key);
  if(view!=='library')params.set('view',view);
  if(project && view!=='library')params.set('project',project.id);
  if(view==='jobs' && $('#batch-grid')?.open)params.set('grid','open');
  const page=state.pages[state.page]?.pdf_page_number;
  if(view==='book' && page!=null){
    params.set('page',page);
    if(batchScope && page>=batchScope.start && page<=batchScope.end)
      params.set('batch',batchScope.start+'-'+batchScope.end);
  }
  if(url.href!==location.href)history[replace?'replaceState':'pushState'](null,'',url);
}

async function restoreRoute(){
  const requestedUrl=location.href;
  const params=new URLSearchParams(location.search);
  const id=params.get('project');
  let view=params.get('view') || (id?'book':'library');
  if(!Object.hasOwn(screens,view))view='library';
  restoring=true;
  try{
    closeScan();
    state.batchScope=null;
    if(id && view!=='library'){
      await refreshProjects();
      const project=state.projects.find(p=>p.id===id);
      if(project)await loadProject(project);
      else state.project=null;
    }else state.project=null;
    if(bookScreens.has(view) && !state.project)view='library';
    if(view==='book'){
      const number=Number(params.get('page'));
      const index=state.pages.findIndex(p=>p.pdf_page_number===number);
      if(index>=0){
        state.page=index;
        const range=/^(\d+)-(\d+)$/.exec(params.get('batch'));
        if(range && +range[1]>0 && +range[1]<=number && number<=+range[2])
          state.batchScope={start:+range[1],end:+range[2]};
      }
    }
    await screens[view]();
    if(view==='jobs' && params.get('grid')==='open' && $('#batch-grid'))$('#batch-grid').open=true;
  }catch(err){
    app.innerHTML=title('Unable to load studio',err.message);
    return;
  }finally{restoring=false}
  if(location.href===requestedUrl)saveRoute(true);
}

document.addEventListener('toggle',event=>{
  if(state.view==='jobs' && event.target.id==='batch-grid')saveRoute(true);
},true);
let navigation=restoreRoute();
window.addEventListener('popstate',()=>{
  navigation=navigation.then(restoreRoute);
});


// ---- Batch-scoped page review ----------------------------------------------
// Opening a page from the batch grid keeps a "scope" so the reader can show where
// the user came from, step only within that batch, and return to the same row.
function scopePages(){const sc=state.batchScope;return sc?state.pages.map((p,i)=>({p,i})).filter(({p})=>p.pdf_page_number>=sc.start&&p.pdf_page_number<=sc.end):[]}
const openFindings=p=>state.findings.filter(f=>f.page_id===p.id&&f.decision==='open').length;
function scopeBanner(p){
  const sc=state.batchScope;if(!sc)return '';
  const list=scopePages(),pos=list.findIndex(x=>x.p.id===p.id);if(pos<0)return '';
  const pending=list.filter(x=>openFindings(x.p)>0).length;
  return `<nav class="card scope-banner" aria-label="Batch review scope"><button class="btn small" data-action="scope-back">&larr; Batches</button><div class="scope-title"><strong>Batch PDF ${sc.start}\u2013${sc.end}</strong><span>Page ${pos+1} of ${list.length} \u00b7 ${pending} page${pending===1?'':'s'} with findings left</span></div><div class="scope-steps"><button class="btn small" data-action="scope-prev" ${pos===0?'disabled':''}>&lsaquo; Previous</button><button class="btn small" data-action="scope-next" ${pos===list.length-1?'disabled':''}>Next &rsaquo;</button><button class="btn small primary" data-action="scope-next-open" ${pending?'':'disabled'}>Next needing decision</button></div></nav>`;
}
async function openBatchPage(pageId,start,end){
  const index=state.pages.findIndex(p=>p.id===pageId);if(index<0)return;
  state.batchScope={start,end};state.page=index;await book();window.scrollTo({top:0,behavior:'instant'});
}
function stepScope(delta){
  const list=scopePages(),pos=list.findIndex(x=>x.i===state.page),target=list[pos+delta];if(target)showPage(target.i);
}
function nextOpenInScope(){
  const list=scopePages(),pos=list.findIndex(x=>x.i===state.page);
  const ordered=[...list.slice(pos+1),...list.slice(0,pos)];
  const target=ordered.find(x=>openFindings(x.p)>0);if(target)showPage(target.i);else toast('No more findings to decide in this batch.');
}
async function backToBatches(){state.batchScope=null;await jobs();const grid=document.querySelector('#batch-grid');if(grid){grid.open=true;grid.scrollIntoView()}}

// ---- Benchmark planning with reasoning effort ------------------------------------
const maxBenchmarkConfigs=()=>state.catalog.max_benchmark_configs||5;
function benchmarkPicker(model,effort,removable){return modelEffortPicker({catalog:state.catalog,id:'bench-'+Math.random().toString(36).slice(2,7),model,effort,label:'Translation model',removable})}
function syncBenchmarkLimit(){
  const n=document.querySelectorAll('#benchmark-configs .model-picker').length,max=maxBenchmarkConfigs();
  const add=$('#add-benchmark-config');if(add){add.disabled=n>=max}
  const count=$('#benchmark-config-count');if(count)count.textContent=`${n} of ${max} configurations`;
  document.querySelectorAll('#benchmark-configs [data-action="remove-benchmark-config"]').forEach(b=>b.hidden=n<=1);
}
function addBenchmarkConfig(){
  const n=document.querySelectorAll('#benchmark-configs .model-picker').length;
  if(n>=maxBenchmarkConfigs()){toast(`At most ${maxBenchmarkConfigs()} configurations (change this limit in Settings).`);return}
  $('#benchmark-configs').insertAdjacentHTML('beforeend',benchmarkPicker('claude-opus-5-6','',true));
  wirePickers($('#benchmark-configs'),state.catalog);syncBenchmarkLimit();
}
function benchmarkPlanner(){
  const sample=(state.benchmarks[0]?.pages||[]).map(p=>p.pdf_page).filter(Boolean).join(', ');
  const judges=[['gemini-4-neon','Judge 1'],['gemini-4-astra','Judge 2'],['claude-opus-5-6','Judge 3']];
  return `<section class="card pad benchmark-planner"><h2>Plan a benchmark</h2><p class="muted">Compare up to ${maxBenchmarkConfigs()} model and reasoning-effort configurations on the same pages. Planning records the runs; it does not call a provider.</p><div id="benchmark-configs">${benchmarkPicker('claude-opus-5-6','',true)}</div><div class="row"><button type="button" class="btn small" id="add-benchmark-config" data-action="add-benchmark-config">+ Add configuration</button><span class="muted" id="benchmark-config-count"></span></div><h3>Judges</h3><div id="benchmark-judges">${judges.map(([m,l])=>modelEffortPicker({catalog:state.catalog,id:'judge-'+m,model:m,effort:'',label:l,models:[m]})).join('')}</div><label class="planner-pages">Diagnostic PDF pages<input id="benchmark-pages" value="${esc(sample)}" placeholder="e.g. 12, 40, 77"></label><button class="btn primary" data-action="plan-benchmark">Plan benchmark</button></section>`;
}
async function planBenchmark(){
  const configs=[...document.querySelectorAll('#benchmark-configs .model-picker')].map(readPicker);
  if(configs.length>maxBenchmarkConfigs())throw Error(`At most ${maxBenchmarkConfigs()} configurations.`);
  const keys=configs.map(c=>c.model+'|'+c.effort);if(new Set(keys).size!==keys.length)throw Error('Each configuration must differ in model or reasoning effort.');
  const pages=($('#benchmark-pages').value.match(/\d+/g)||[]).map(n=>'p'+String(n).padStart(5,'0'));
  if(!pages.length)throw Error('Enter at least one PDF page.');
  const judgeRows=[...document.querySelectorAll('#benchmark-judges .model-picker')].map(readPicker);
  const result=await api(`/projects/${state.project.id}/runs`,json('POST',{kind:'benchmark',model:configs[0].model,configs,pages,judge_models:judgeRows.map(j=>j.model),judge_efforts:Object.fromEntries(judgeRows.map(j=>[j.model,j.effort])),target_language:'urdu'}));
  state.runs=await api(`/projects/${state.project.id}/runs`);
  toast(`Planned ${result.batches.length} benchmark batch(es). Nothing was submitted.`);
}
async function benchmarks(){
  if(!state.project)return library();
  state.catalog=await api('/catalog').catch(()=>state.catalog);
  await renderBenchmarks();
  const hero=app.querySelector('.benchmark-hero');
  (hero||app).insertAdjacentHTML(hero?'afterend':'afterbegin',benchmarkPlanner());
  wirePickers(app,state.catalog);syncBenchmarkLimit();
}

// ---- Settings: benchmark configuration limit ----------------------------------------
async function settings(){
  await renderSettings();
  const current=await api('/settings/app').catch(()=>({max_benchmark_configs:5}));
  app.insertAdjacentHTML('beforeend',`<section class="card pad section"><h2>Benchmarks</h2><p class="muted">Maximum model configurations a benchmark may compare. Default is 5.</p><form id="bench-limit-form" class="row"><label>Max configurations<input id="bench-limit" type="number" min="1" max="50" value="${Number(current.max_benchmark_configs)||5}"></label><button class="btn primary">Save limit</button></form></section>`);
  $('#bench-limit-form').addEventListener('submit',async e=>{e.preventDefault();try{const r=await api('/settings/app',json('PUT',{max_benchmark_configs:Number($('#bench-limit').value)}));state.catalog.max_benchmark_configs=r.max_benchmark_configs;toast('Benchmark limit saved')}catch(err){toast(err.message)}});
}
