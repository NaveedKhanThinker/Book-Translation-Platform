const LABELS={benchmark:'Benchmark',evaluation:'Evaluation',translation:'Primary translation',secondary_translation:'Secondary translation',review:'Review',other:'Other'};
const COLORS={benchmark:'#5877cf',evaluation:'#8a70c5',translation:'#1f77b4',secondary_translation:'#16a085',review:'#df9041',other:'#8c9aa5'};

export function createCostExplorerController({app,api,setNav,closeScan,esc}){
  let data=null;
  let project='all',category='all',groupBy='project';
  const money=n=>'$'+Number(n||0).toFixed(4);
  const sum=rows=>rows.reduce((total,row)=>total+Number(row.amount_usd||0),0);
  const grouped=(rows,key)=>{
    const values=new Map();
    for(const row of rows){const name=key(row)||'Unspecified';values.set(name,(values.get(name)||0)+Number(row.amount_usd||0))}
    return [...values].map(([name,amount])=>({name,amount})).sort((a,b)=>b.amount-a.amount);
  };
  const bars=(items,total,clickable=false)=>items.length?items.map(item=>`<div class="cost-bar-row">${clickable?`<button type="button" class="cost-bar-label" data-cost-project="${esc(item.id)}">${esc(item.name)}</button>`:`<span class="cost-bar-label">${esc(item.name)}</span>`}<div class="cost-bar-track"><span style="width:${Math.max(0,Math.min(100,total?item.amount/total*100:0))}%;background:${item.color||'#3275b1'}"></span></div><strong>${money(item.amount)}</strong></div>`).join(''):'<p class="muted">No recorded cost in this view.</p>';
  function pie(items,total){
    const positive=items.filter(item=>item.amount>0);
    if(!positive.length||total<=0)return '<p class="muted">No recorded cost in this view.</p>';
    let angle=-Math.PI/2;
    const point=a=>`${120+100*Math.cos(a)} ${120+100*Math.sin(a)}`;
    const slices=positive.map(item=>{
      const sweep=item.amount/total*Math.PI*2;
      const path=sweep>=Math.PI*2-0.000001
        ?`<circle cx="120" cy="120" r="100" fill="${item.color}"/>`
        :`<path d="M 120 120 L ${point(angle)} A 100 100 0 ${sweep>Math.PI?1:0} 1 ${point(angle+sweep)} Z" fill="${item.color}"/>`;
      angle+=sweep;
      return `<g><title>${esc(item.name)}: ${money(item.amount)} (${(item.amount/total*100).toFixed(1)}%)</title>${path}</g>`;
    }).join('');
    const legend=positive.map(item=>`<li><i style="background:${item.color}"></i><span>${esc(item.name)}</span><strong>${(item.amount/total*100).toFixed(1)}%</strong><small>${money(item.amount)}</small></li>`).join('');
    return `<figure class="cost-pie-figure"><svg class="cost-pie" viewBox="0 0 240 240" role="img" aria-label="Share of selected spend by cost type">${slices}</svg><figcaption><ul class="cost-pie-legend">${legend}</ul></figcaption></figure>`;
  }
  function trend(rows){
    const daily=grouped(rows,r=>r.recorded_at.slice(0,10)).sort((a,b)=>a.name.localeCompare(b.name));
    if(!daily.length)return '<p class="muted">No recorded cost in this view.</p>';
    let cumulative=0;const points=daily.map((d,i)=>({date:d.name,value:cumulative+=d.amount,x:32+(daily.length===1?.5:i/(daily.length-1))*636}));
    const max=Math.max(0.000001,cumulative);
    const line=points.map(p=>`${p.x},${185-p.value/max*150}`).join(' ');
    return `<svg viewBox="0 0 700 220" class="cost-trend" role="img" aria-label="Cumulative recorded spend by date"><line x1="32" x2="668" y1="185" y2="185" stroke="#cbd9e4"/><polyline points="${line}" fill="none" stroke="#216ac1" stroke-width="3" stroke-linejoin="round"/>${points.map(p=>`<circle cx="${p.x}" cy="${185-p.value/max*150}" r="4" fill="#216ac1"><title>${esc(p.date)} · ${money(p.value)}</title></circle>`).join('')}<text x="32" y="209">${esc(daily[0].name)}</text><text x="668" y="209" text-anchor="end">${esc(daily.at(-1).name)}</text><text x="32" y="24">${money(max)}</text></svg><p class="muted tiny">Based on ledger recording dates.</p>`;
  }
  function render(){
    const projectRows=data.entries.filter(r=>project==='all'||r.project_id===project);
    const rows=projectRows.filter(r=>category==='all'||r.category===category);
    const total=sum(rows),portfolio=sum(data.entries);
    const projectBars=grouped(rows,r=>r.project_id).map(x=>({...x,id:x.name,name:data.projects.find(p=>p.id===x.name)?.title||x.name}));
    const categoryBars=grouped(rows,r=>LABELS[r.category]||r.category).map(x=>({...x,color:COLORS[Object.keys(LABELS).find(k=>LABELS[k]===x.name)]}));
    const groupKey={project:r=>r.project_title,category:r=>LABELS[r.category]||r.category,language:r=>r.language||'Unspecified',model:r=>r.model,translation:r=>r.run_id||r.id,batch:r=>r.batch_id};
    const groups=grouped(rows,groupKey[groupBy]).map(group=>{
      if(!['translation','batch'].includes(groupBy))return group;
      const row=rows.find(r=>(groupBy==='batch'?r.batch_id:r.run_id||r.id)===group.name);
      return {...group,name:`${row?.language||LABELS[row?.category]||'Run'}${row?.start_page!=null?` · PDF ${row.start_page}–${row.end_page}`:''} · ${group.name.slice(0,8)}`};
    });
    app.innerHTML=`<div class="page-title"><div><h1>Cost Explorer</h1><p>Explore recorded spend across books, translations, and batches.</p></div></div>
    <div class="cost-filters card"><label>Project<select id="cost-project"><option value="all">All projects</option>${data.projects.map(p=>`<option value="${esc(p.id)}" ${project===p.id?'selected':''}>${esc(p.title)}</option>`).join('')}</select></label><label>Cost type<select id="cost-category"><option value="all">All types</option>${Object.entries(LABELS).map(([key,label])=>`<option value="${key}" ${category===key?'selected':''}>${label}</option>`).join('')}</select></label><label>Group by<select id="cost-group"><option value="project" ${groupBy==='project'?'selected':''}>Project</option><option value="category" ${groupBy==='category'?'selected':''}>Cost type</option><option value="language" ${groupBy==='language'?'selected':''}>Language</option><option value="model" ${groupBy==='model'?'selected':''}>Model</option><option value="translation" ${groupBy==='translation'?'selected':''}>Translation run</option><option value="batch" ${groupBy==='batch'?'selected':''}>Batch</option></select></label></div>
    <div class="cost-metrics"><article class="card"><span>System total</span><strong>${money(portfolio)}</strong></article><article class="card"><span>Selected spend</span><strong>${money(total)}</strong></article><article class="card"><span>Cost entries</span><strong>${rows.length}</strong></article><article class="card"><span>Projects in view</span><strong>${new Set(rows.map(r=>r.project_id)).size}</strong></article></div>
    <div class="cost-chart-grid"><section class="card cost-panel"><h2>Cost by project</h2>${bars(projectBars,total,true)}</section><section class="card cost-panel"><h2>Cost by type</h2>${pie(categoryBars,total)}${bars(categoryBars,total)}</section></div>
    <section class="card cost-panel"><h2>Spend over time</h2>${trend(rows)}</section>
    <section class="card cost-panel"><h2>Breakdown by ${esc({project:'project',category:'cost type',language:'language',model:'model',translation:'translation run',batch:'batch'}[groupBy])}</h2><div class="cost-group-list">${bars(groups,total)}</div></section>
    <section class="card cost-panel"><h2>Batch and translation detail</h2><p class="muted">Every ledger entry is shown, including earlier retranslation attempts.</p><div class="table-wrap"><table class="data-table cost-table"><thead><tr><th>Project</th><th>Type</th><th>Translation / batch</th><th>Model</th><th>Recorded</th><th>Tokens in / out</th><th>Cost</th></tr></thead><tbody>${rows.map(r=>`<tr><td>${esc(r.project_title)}</td><td>${esc(LABELS[r.category]||r.category)}</td><td>${esc(r.language||'—')}<small>${r.start_page!=null?`PDF ${r.start_page}–${r.end_page} · `:''}${esc(r.batch_id)}</small></td><td>${esc(r.model)}</td><td>${esc(r.recorded_at.slice(0,10))}</td><td>${Number(r.input_tokens||0).toLocaleString()} / ${Number(r.output_tokens||0).toLocaleString()}</td><td><strong>${money(r.amount_usd)}</strong></td></tr>`).join('')||'<tr><td colspan="7">No cost entries match these filters.</td></tr>'}</tbody></table></div></section>`;
    app.querySelector('#cost-project').onchange=e=>{project=e.target.value;render()};
    app.querySelector('#cost-category').onchange=e=>{category=e.target.value;render()};
    app.querySelector('#cost-group').onchange=e=>{groupBy=e.target.value;render()};
    app.querySelectorAll('[data-cost-project]').forEach(button=>button.onclick=()=>{project=button.dataset.costProject||'all';render()});
  }
  async function costExplorer(){setNav('costs');closeScan();data=await api('/cost-explorer');render()}
  return {costExplorer};
}
