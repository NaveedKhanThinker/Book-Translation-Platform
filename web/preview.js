// Book preview: renders the stored page JSON as a book, in any available translation(s).

const FURNITURE=new Set(['page_number','library_stamp']);
const MAX_PAGES_PER_VIEW=40;

export function createPreviewController({state,app,api,setNav,closeScan,esc}){
  const projectPath=()=>`/projects/${state.project.id}`;
  const view={layers:[],selected:null,start:1,end:10,furniture:false,size:'medium',texts:{},names:{}};
  const $=s=>document.querySelector(s);

  const layerById=id=>view.layers.find(l=>l.id===id);
  const stored=()=>state.pages.map(p=>p.pdf_page_number);

  async function loadTexts(language){
    if(view.texts[language])return;
    const [texts,names]=await Promise.all([
      api(`${projectPath()}/translations/${language}/texts`),
      api(`${projectPath()}/translations/${language}/proper-names`),
    ]);
    view.texts[language]=texts;view.names[language]=names;
  }

  async function preview(){
    if(!state.project)return;
    setNav('preview');closeScan();
    const info=await api(`${projectPath()}/translations`).catch(()=>({layers:[]}));
    view.layers=info.layers||[];view.texts={};view.names={};
    const numbers=stored();
    if(!view.selected){view.selected=new Set(['modern_turkish'])}
    view.selected=new Set([...view.selected].filter(id=>layerById(id)));
    if(!view.selected.size)view.selected.add('modern_turkish');
    if(numbers.length){view.start=Math.max(view.start,Math.min(...numbers));view.end=Math.min(Math.max(view.end,view.start),Math.max(...numbers))}
    app.innerHTML=shell();
    app.querySelectorAll('#preview-controls input,#preview-controls select').forEach(el=>el.addEventListener('change',()=>{readControls();renderBook()}));
    await renderBook();
  }

  function shell(){
    const numbers=stored();const min=numbers.length?Math.min(...numbers):1,max=numbers.length?Math.max(...numbers):1;
    const layerBoxes=view.layers.map(l=>{
      const note=l.builtin?'':` <small>${l.pages||0} page${l.pages===1?'':'s'}</small>`;
      return `<label class="layer-choice"><input type="checkbox" name="layer" value="${esc(l.id)}" ${view.selected.has(l.id)?'checked':''}> <span>${esc(l.label)}${note}</span></label>`;
    }).join('');
    return `<div class="page-title"><div><h1>Book preview</h1><p>${esc(state.project.title)} · rendered from the stored page data, in any available translation</p></div><button class="btn" data-action="preview-download">Download as HTML</button></div>
<section class="card pad preview-controls" id="preview-controls"><fieldset><legend>Show translation${view.layers.length>2?'s':''} <small>(pick one to read, several to compare side by side)</small></legend><div class="layer-list">${layerBoxes}</div></fieldset>
<div class="preview-range"><label>From PDF page<input id="pv-start" type="number" min="${min}" max="${max}" value="${view.start}"></label><label>To PDF page<input id="pv-end" type="number" min="${min}" max="${max}" value="${view.end}"></label><label>Text size<select id="pv-size">${['small','medium','large'].map(s=>`<option value="${s}" ${view.size===s?'selected':''}>${s[0].toUpperCase()+s.slice(1)}</option>`).join('')}</select></label><label class="layer-choice"><input id="pv-furniture" type="checkbox" ${view.furniture?'checked':''}> <span>Show page numbers and stamps</span></label><span class="muted">${numbers.length} translated pages stored · up to ${MAX_PAGES_PER_VIEW} pages per view</span></div></section>
<div id="book-nav" class="book-nav"></div><article id="book-view" class="book-view size-${view.size}" aria-live="polite"></article><div id="book-nav-bottom" class="book-nav"></div>`;
  }

  function readControls(){
    view.selected=new Set([...document.querySelectorAll('input[name="layer"]:checked')].map(i=>i.value));
    if(!view.selected.size)view.selected.add('modern_turkish');
    view.start=Number($('#pv-start').value)||view.start;view.end=Number($('#pv-end').value)||view.end;
    if(view.end<view.start)view.end=view.start;
    view.size=$('#pv-size').value;view.furniture=$('#pv-furniture').checked;
  }

  const activeLayers=()=>view.layers.filter(l=>view.selected.has(l.id));
  function textFor(layer,page,block){
    if(layer.builtin)return block[layer.id]||'';
    const t=view.texts[layer.id]?.[page.id]?.[block.block_id];
    return t==null?null:t;
  }

  function cell(layer,page,block,tag){
    const text=textFor(layer,page,block);
    const dir=layer.rtl?' dir="rtl" lang="'+(layer.builtin?'ota':esc(layer.id))+'"':'';
    const body=text==null?'<span class="book-missing">Not translated yet</span>':esc(text);
    return `<${tag} class="book-text${layer.rtl?' rtl':''}"${dir}>${body}</${tag}>`;
  }

  function blockHtml(layers,page,block){
    const type=block.type||'paragraph';
    const tag=type==='heading'?'h3':'p';
    const cls=`book-block type-${esc(type)}`;
    const cols=layers.map(l=>cell(l,page,block,tag)).join('');
    return `<div class="${cls} cols-${layers.length}" data-block="${esc(block.block_id)}">${cols}</div>`;
  }

  function pageHtml(layers,page){
    const blocks=(page.content?.content_blocks||[]).filter(b=>view.furniture||!FURNITURE.has(b.type));
    const body=blocks.filter(b=>b.type!=='footnote'),notes=blocks.filter(b=>b.type==='footnote');
    const label=page.content?.printed_page_label;
    const nameNotes=layers.filter(l=>!l.builtin).map(l=>({layer:l,names:view.names[l.id]?.[page.id]||[]})).filter(x=>x.names.length);
    const properNotes=nameNotes.length?`<div class="proper-name-notes"><strong>Proper names</strong>${nameNotes.map(({layer,names})=>`<div class="proper-name-group"><span>${esc(layer.label)}</span><ol>${names.map(n=>`<li><span lang="${esc(layer.id)}" ${layer.rtl?'dir="rtl"':''}>${esc(n.target)}</span> <small>(${esc(n.source)})</small></li>`).join('')}</ol></div>`).join('')}</div>`:'';
    return `<section class="book-page" id="pv-page-${page.pdf_page_number}"><div class="book-page-mark"><span>PDF page ${page.pdf_page_number}${label?` · printed ${esc(label)}`:''}</span></div>${body.map(b=>blockHtml(layers,page,b)).join('')}${notes.length?`<div class="book-footnotes">${notes.map(b=>blockHtml(layers,page,b)).join('')}</div>`:''}${properNotes}</section>`;
  }

  async function renderBook(){
    const layers=activeLayers();
    await Promise.all(layers.filter(l=>!l.builtin).map(l=>loadTexts(l.id)));
    let end=Math.min(view.end,view.start+MAX_PAGES_PER_VIEW-1);
    const pages=state.pages.filter(p=>p.pdf_page_number>=view.start&&p.pdf_page_number<=end);
    const head=layers.length>1?`<div class="book-columns-head cols-${layers.length}">${layers.map(l=>`<strong>${esc(l.label)}</strong>`).join('')}</div>`:'';
    const nav=`<span>${pages.length?`PDF ${pages[0].pdf_page_number}–${pages.at(-1).pdf_page_number}`:'No pages in this range'}${end<view.end?` · showing first ${MAX_PAGES_PER_VIEW} of your range`:''}</span><span><button class="btn small" data-action="preview-prev" ${view.start<=Math.min(...stored(),view.start)?'disabled':''}>‹ Earlier pages</button><button class="btn small" data-action="preview-next" ${end>=Math.max(...stored(),0)?'disabled':''}>Later pages ›</button></span>`;
    $('#book-nav').innerHTML=nav;$('#book-nav-bottom').innerHTML=nav;
    const book=$('#book-view');book.className=`book-view size-${view.size}`;
    book.innerHTML=pages.length?head+pages.map(p=>pageHtml(layers,p)).join(''):'<div class="card pad muted">No translated pages in this range yet. Pages appear here after their batch is downloaded and validated.</div>';
    view.shownEnd=end;
  }

  function step(direction){
    const span=Math.min(view.end-view.start+1,MAX_PAGES_PER_VIEW);
    const max=Math.max(...stored(),0),min=Math.min(...stored(),view.start);
    if(direction>0){view.start=Math.min(max,(view.shownEnd||view.end)+1);view.end=Math.min(max,view.start+span-1)}
    else{view.end=Math.max(min,view.start-1);view.start=Math.max(min,view.end-span+1)}
    $('#pv-start').value=view.start;$('#pv-end').value=view.end;
    renderBook().then(()=>window.scrollTo({top:0,behavior:'instant'}));
  }

  function download(){
    const layers=activeLayers().map(l=>l.label).join(' + ');
    const css=`body{font-family:Georgia,serif;max-width:${activeLayers().length>1?'1100':'720'}px;margin:2rem auto;padding:0 1rem;line-height:1.7;color:#222}.book-page{margin:2rem 0;padding-bottom:1rem;border-bottom:1px solid #ddd}.book-page-mark{text-align:center;color:#888;font:12px sans-serif;margin-bottom:1rem}.book-block{display:grid;gap:1.5rem;grid-template-columns:repeat(var(--n),1fr)}.book-text.rtl{direction:rtl;font-family:'Noto Nastaliq Urdu','Noto Naskh Arabic',serif;line-height:2.2}.type-poem .book-text{white-space:pre-line;font-style:italic;text-align:center}.book-footnotes,.proper-name-notes{font-size:.85em;color:#555;border-top:1px solid #ccc;margin-top:1rem;padding-top:.5rem}.proper-name-group{margin:.5rem 0}.proper-name-group ol{margin:.25rem 0}.book-missing{color:#aaa;font:italic 12px sans-serif}.book-columns-head{display:grid;grid-template-columns:repeat(var(--n),1fr);gap:1.5rem;font:bold 12px sans-serif;color:#555}`;
    const n=activeLayers().length;
    const inner=$('#book-view').innerHTML.replace(/class="book-block /g,`style="--n:${n}" class="book-block `).replace(/class="book-columns-head /g,`style="--n:${n}" class="book-columns-head `);
    const html=`<!doctype html><html><head><meta charset="utf-8"><title>${esc(state.project.title)}</title><style>${css}</style></head><body><h1>${esc(state.project.title)}</h1><p>${esc(layers)} · PDF ${view.start}–${view.shownEnd||view.end}</p>${inner}</body></html>`;
    const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([html],{type:'text/html'}));
    a.download=`${state.project.title.replace(/[^\w]+/g,'_')}_${[...view.selected].join('+')}_${view.start}-${view.shownEnd||view.end}.html`;a.click();URL.revokeObjectURL(a.href);
  }

  async function previewClick(button){
    switch(button.dataset.action){
      case'preview-download':download();break;
      case'preview-prev':step(-1);break;
      case'preview-next':step(1);break;
    }
  }
  return {preview,previewClick};
}
