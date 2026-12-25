// Shared model + reasoning-effort picker. Every place that selects a model uses this,
// so the effort control and its per-model defaults stay consistent.
export const FALLBACK_CATALOG={
  models:[
    {id:'claude-fable-5-2',label:'Claude Fable 5.2',provider:'anthropic',default_effort:'high',cost_tier:'expensive',input_cost_per_million:8,output_cost_per_million:40,batch_input_per_million:4,batch_output_per_million:20,enabled_primary:true,enabled_secondary:true},
    {id:'claude-opus-5-6',label:'Claude Opus 5.6',provider:'anthropic',default_effort:'high',cost_tier:'expensive',input_cost_per_million:4,output_cost_per_million:20,batch_input_per_million:2,batch_output_per_million:10,enabled_primary:true,enabled_secondary:true},
    {id:'claude-sonnet-5-6',label:'Claude Sonnet 5.6',provider:'anthropic',default_effort:'high',cost_tier:'cheaper',input_cost_per_million:2,output_cost_per_million:10,batch_input_per_million:1,batch_output_per_million:5,enabled_primary:true,enabled_secondary:true},
    {id:'claude-haiku-5-5',label:'Claude Haiku 5.5',provider:'anthropic',default_effort:'high',cost_tier:'cheaper',input_cost_per_million:0.1,output_cost_per_million:0.5,batch_input_per_million:0.05,batch_output_per_million:0.25,enabled_primary:true,enabled_secondary:true},
    {id:'gpt-6.3-astra',label:'GPT-6.3 Astra',provider:'openai',default_effort:'high',cost_tier:'expensive',input_cost_per_million:8,output_cost_per_million:40,batch_input_per_million:4,batch_output_per_million:20,enabled_primary:true,enabled_secondary:true},
    {id:'gpt-6.2-sol',label:'GPT-6.2 Sol',provider:'openai',default_effort:'high',cost_tier:'cheaper',input_cost_per_million:2,output_cost_per_million:10,batch_input_per_million:1,batch_output_per_million:5,enabled_primary:true,enabled_secondary:true},
    {id:'gpt-6.1-terra',label:'GPT-6.1 Terra',provider:'openai',default_effort:'high',cost_tier:'cheaper',input_cost_per_million:1,output_cost_per_million:5,batch_input_per_million:0.5,batch_output_per_million:2.5,enabled_primary:true,enabled_secondary:true},
    {id:'gpt-6-luna',label:'GPT-6 Luna',provider:'openai',default_effort:'high',cost_tier:'cheaper',input_cost_per_million:0.1,output_cost_per_million:0.5,batch_input_per_million:0.05,batch_output_per_million:0.25,enabled_primary:true,enabled_secondary:true},
    {id:'gemini-4-carbon',label:'Gemini 4 Carbon',provider:'google',default_effort:'medium',cost_tier:'expensive',input_cost_per_million:4,output_cost_per_million:20,batch_input_per_million:2,batch_output_per_million:10,enabled_primary:true,enabled_secondary:true},
    {id:'gemini-4-argon',label:'Gemini 4 Argon',provider:'google',default_effort:'high',cost_tier:'expensive',input_cost_per_million:4,output_cost_per_million:20,batch_input_per_million:2,batch_output_per_million:10,enabled_primary:true,enabled_secondary:true},
    {id:'gemini-4-neon',label:'Gemini 4 Neon',provider:'google',default_effort:'high',cost_tier:'expensive',input_cost_per_million:3,output_cost_per_million:15,batch_input_per_million:1.5,batch_output_per_million:7.5,enabled_primary:true,enabled_secondary:true},
    {id:'gemini-4-hydrogen',label:'Gemini 4 Hydrogen',provider:'google',default_effort:'high',cost_tier:'cheaper',input_cost_per_million:1.5,output_cost_per_million:7.5,batch_input_per_million:0.75,batch_output_per_million:3.75,enabled_primary:true,enabled_secondary:true},
    {id:'gemini-helium',label:'Gemini Helium',provider:'google',default_effort:'high',cost_tier:'cheaper',input_cost_per_million:1.5,output_cost_per_million:7.5,batch_input_per_million:0.75,batch_output_per_million:3.75,enabled_primary:true,enabled_secondary:true},
  ],
  efforts:['low','medium','high'],
  defaults:{translation:{model:'claude-opus-5-6',effort:'high'},review:{model:'gemini-4-carbon',effort:'medium'}},
  max_benchmark_configs:5,
};

export const modelLabel=(catalog,id)=>(catalog.models.find(m=>m.id===id)||{label:id}).label;
export const defaultEffort=(catalog,id)=>(catalog.models.find(m=>m.id===id)||{default_effort:'high'}).default_effort;

const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

// Renders a model select and a reasoning-effort select as one unit.
// `models` optionally restricts the choices (e.g. translation is Claude-only).
export function modelEffortPicker({catalog,id,model,effort,models,label='Model',removable=false}){
  const list=models?catalog.models.filter(m=>models.includes(m.id)):catalog.models;
  const chosen=list.some(m=>m.id===model)?model:list[0]?.id;
  const eff=effort||defaultEffort(catalog,chosen);
  const priceTag=m=>(m.batch_input_per_million!=null&&m.batch_output_per_million!=null)?` · $${m.batch_input_per_million}/$${m.batch_output_per_million} batch`:'';
  return `<div class="model-picker" data-picker="${esc(id)}"><label>${esc(label)}<select data-role="model">${list.map(m=>`<option value="${esc(m.id)}" ${m.id===chosen?'selected':''}>${esc(m.label)}${m.cost_tier&&m.cost_tier!=='unknown'?` · ${esc(m.cost_tier)}`:''}${priceTag(m)}</option>`).join('')}</select></label><label>Reasoning effort<select data-role="effort">${catalog.efforts.map(e=>`<option value="${esc(e)}" ${e===eff?'selected':''}>${esc(e[0].toUpperCase()+e.slice(1))}${e===defaultEffort(catalog,chosen)?' (default)':''}</option>`).join('')}</select></label>${removable?'<button type="button" class="btn small" data-action="remove-benchmark-config" aria-label="Remove configuration">Remove</button>':''}</div>`;
}

export const readPicker=el=>({model:el.querySelector('[data-role="model"]').value,effort:el.querySelector('[data-role="effort"]').value});

// Changing the model resets effort to that model's default (high, or medium for Carbon).
export function wirePickers(root,catalog){
  root.querySelectorAll('.model-picker [data-role="model"]').forEach(select=>{
    if(select.dataset.wired)return;select.dataset.wired='1';
    select.addEventListener('change',()=>{
      const effort=select.closest('.model-picker').querySelector('[data-role="effort"]');
      effort.value=defaultEffort(catalog,select.value);
      effort.querySelectorAll('option').forEach(o=>{o.textContent=o.value[0].toUpperCase()+o.value.slice(1)+(o.value===defaultEffort(catalog,select.value)?' (default)':'')});
    });
  });
}
