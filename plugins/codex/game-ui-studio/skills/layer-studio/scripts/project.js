// Included only in the shared project editor. Each page uses the same editor code.
if(!linkedProject){
 document.body.textContent='请用项目中的 open-preview.command、open-preview.cmd 或 python preview_server.py 打开多页工程。';
 throw new Error('Local preview server required');
}
const book=linkedProject.index, pageKey=linkedProject.key;
const byId=id=>document.getElementById(id);
const draftKey=id=>location.pathname+'#'+id;
const pageName=p=>[p.page,p.state].filter(Boolean).join(' · ');
const assetPath=layer=>(layer.type==='image'?layer.src:layer.font_path).slice(6);
function pageLayout(id){
 const draft=sessionStorage.getItem(draftKey(id));
 return draft?JSON.parse(draft):linkedProject.layouts[id];
}
function rememberPage(){
 const content=layoutJson(spec);
 if(content===layoutJson(linkedProject.layouts[pageKey]))sessionStorage.removeItem(draftKey(pageKey));
 else sessionStorage.setItem(draftKey(pageKey),content);
}
let refreshPageNav;
function markSaved(content){
 refreshPageNav?.();
 linkedProject.layouts[pageKey]=JSON.parse(content);
 sessionStorage.removeItem(draftKey(pageKey));
 const choice=byId('pageChoice');
 choice.selectedOptions[0].textContent=pageName(book.pages.find(p=>p.id===pageKey));
}
function initBook(){
 spec=structuredClone(pageLayout(pageKey));
 canvasEl.append(makeSvg(spec));
}
function makeSvg(layout,embedded=null){
 function node(tag,attrs){
  const el=document.createElementNS('http://www.w3.org/2000/svg',tag);
  for(const [name,value] of Object.entries(attrs))el.setAttribute(name,value);
  return el;
 }
 const {width,height}=layout;
 const drawing=node('svg',{width,height,viewBox:'0 0 '+width+' '+height});
 const link=layer=>embedded?embedded.get(assetPath(layer)):assetPath(layer);
 const fonts=new Map();
 for(const l of layout.layers){
  const group=node('g',{id:l.id});
  const label=node('title',{});label.textContent=l.name;group.append(label);
  const w=l.width,h=l.height;
  let el;
  if(l.type==='image'){
   el=node('image',{width:l.source_size[0],height:l.source_size[1],href:link(l)});
  }else if(l.type==='text'){
   const name=assetPath(l).split('/')[1].split('.')[0];
   if(!fonts.has(name)){
    const style=node('style',{});
    style.textContent='@font-face{font-family:'+name+';src:url("'+link(l)+'")}';
    fonts.set(name,style);drawing.append(style);
   }
   el=node('text',{'font-family':name,'font-size':l.font_size,'paint-order':'stroke fill'});
   el.style.whiteSpace='pre';
  }else if(l.type==='rect')el=node('rect',{width:w,height:h,rx:l.radius||0});
  else if(l.type==='ellipse')el=node('ellipse',{cx:w/2,cy:h/2,rx:w/2,ry:h/2});
  else el=node('line',{x2:w,y2:h,stroke:l.stroke||l.fill||'#000'});
  if(l.stroke){
   el.setAttribute('stroke',l.stroke);
   el.setAttribute('stroke-width',(l.stroke_width??1)*(l.type==='text'?2:1));
  }else if(l.type==='line')el.setAttribute('stroke-width',l.stroke_width??1);
  group.append(el);update(l,group);drawing.append(group);
 }
 return drawing;
}
function dataUrl(blob){
 return new Promise((resolve,reject)=>{
  const reader=new FileReader();
  reader.onload=()=>resolve(reader.result);
  reader.onerror=()=>reject(reader.error);
  reader.readAsDataURL(blob);
 });
}
async function embedPage(layout,files,hashes={}){
 const embedded=new Map();
 for(const l of layout.layers){
  if(!['image','text'].includes(l.type))continue;
  const name=assetPath(l);
  if(embedded.has(name))continue;
  const asset=linkedProject.assets[name];
  if(!asset)throw new Error('未知素材 '+name);
  if(!files.has(name)){
   const response=await fetch(name);
   if(!response.ok)throw new Error('缺少素材 '+name);
   const bytes=new Uint8Array(await response.arrayBuffer());
   if(await fileHash(bytes)!==asset.hash)throw new Error('素材已变化，请刷新后重试 '+name);
   files.set(name,bytes);
  }
  hashes[name]=asset.hash;
  const type=l.type==='image'?'image/png':'font/'+name.split('.').pop();
  embedded.set(name,await dataUrl(new Blob([files.get(name)],{type})));
 }
 return new XMLSerializer().serializeToString(makeSvg(layout,embedded));
}
async function exportPages(pages){
 const files=new Map(),state=newState(),base=state.screens.pop();
 const encode=value=>new TextEncoder().encode(JSON.stringify(value,null,2));
 const snapshots=pages.map(p=>structuredClone(p.id===pageKey?spec:pageLayout(p.id)));
 files.set('project.json',encode({...book,pages}));
 for(const [i,page] of pages.entries()){
  const layout=snapshots[i], hashes={};
  const source=await embedPage(layout,files,hashes);
  const png=await renderPng(source,layout.width,layout.height);
  const preview='pages/'+page.id+'/preview.png';
  files.set(page.manifest,encode(layout));
  files.set(preview,new Uint8Array(await png.arrayBuffer()));
  for(const path of [page.manifest,preview])hashes[path]=await fileHash(files.get(path));
  state.screens.push({...base,...page,preview,sha256:hashes,revision:crypto.randomUUID(),
                      canvas:[layout.width,layout.height]});
 }
 files.set('project-state.json',encode(state));
 saveBlob('prototype-'+pages.length+'p-'+crypto.randomUUID().slice(0,8)+'.zip',prototypeZip(files));
}
function setupBook(){
 const style=document.createElement('style');
 style.textContent=`
 #pageChoice{max-width:210px;border:1px solid #ccd3c7;background:white;padding:6px;border-radius:6px}
 .bookDialog{width:min(640px,92%);border:none;border-radius:14px;padding:22px;color:#20231f;background:#fafbf7}
 .bookDialog::backdrop{background:#19231a66}
 .bookDialog h3{margin:0;font-size:18px}
 .bookDialog article[hidden]{display:none}
 .bookDialog article{display:flex;gap:14px;align-items:center;padding:12px 0;border-top:1px solid #dce1d8}
 .bookDialog img{width:54px;height:54px;object-fit:contain;background:#e3e6dc;border-radius:6px}
 .bookDialog section{flex:1;overflow-wrap:anywhere}
 .bookDialog small{display:block;color:#566454;margin-top:5px}
 .bookDialog label{display:flex;gap:10px;align-items:center;padding:10px 0}
 .bookDialog footer{display:flex;gap:8px;flex-wrap:wrap;position:sticky;bottom:0;background:#fafbf7;padding:10px 0}
 .bookDialog button{font-size:13px;padding:6px 10px}
 .bookDialog button.primary-action{background:#467154;color:white}
 `;
 document.head.append(style);
 const group=document.createElement('div');group.className='toolbar-group';
 group.innerHTML='<select id="pageChoice" aria-label="页面与状态"></select><button id="library">共享素材</button>';
 document.querySelector('.toolbar').prepend(group);
 const help=document.querySelector('.preview-help p');
 help.innerHTML=help.innerHTML.split('<br>')[0];
 help.append(' 切页保留本标签页草稿，关闭前请逐页保存。制作包包含所选页当前草稿及共享素材。还原只恢复本页布局，不恢复已替换的素材。');
 document.querySelector('h1').textContent=book.title;
 const choice=byId('pageChoice');
 for(const p of book.pages){
  const item=new Option(pageName(p)+(sessionStorage.getItem(draftKey(p.id))?' *':''),p.id);
  choice.add(item);
 }
 choice.value=pageKey;
 function changePage(id){
  if(id===pageKey)return;
  try{
   rememberPage();
   location.replace('preview.html?page='+encodeURIComponent(id));
  }catch{
   choice.value=pageKey;
   showLayoutStatus('草稿空间不足，请先保存当前页面');
  }
 }
 choice.onchange=()=>changePage(choice.value);
 refreshPageNav=setupPageNav(changePage);
 function dialog(title){
  const box=document.createElement('dialog');
  box.className='bookDialog';
  box.innerHTML='<button style="float:right">关闭</button><h3></h3>';
  box.querySelector('h3').textContent=title;
  box.querySelector('button').onclick=()=>box.close();
  box.onclose=()=>box.remove();
  document.body.append(box);
  box.showModal();
  return box;
 }
 byId('library').onclick=()=>{
  const box=dialog('共享素材库');
  const entries=Object.entries(linkedProject.assets);
  const total=entries.reduce((n,[,a])=>n+a.uses.length,0);
  const used=entries.reduce((n,[,a])=>n+a.bytes,0);
  const saving=entries.reduce((n,[,a])=>n+a.bytes*(a.uses.length-1),0);
  const note=document.createElement('p');
  note.textContent=entries.length+' 份素材 · '+total+' 次引用 · 占用 '+(used/1024).toFixed(1)+' KiB · 比逐层复制节省 '+(saving/1024).toFixed(1)+' KiB';
  box.append(note);
  const filter=document.createElement('input');filter.type='search';
  filter.placeholder='按名称、页面或素材路径筛选';
  filter.setAttribute('aria-label','筛选共享素材');
  filter.style.cssText='width:100%;margin-bottom:10px';
  filter.oninput=()=>{
   const query=filter.value.trim().toLowerCase();
   for(const row of box.querySelectorAll('article'))row.hidden=!row.dataset.search.includes(query);
  };
  box.append(filter);
  for(const [name,a] of entries){
   const row=document.createElement('article');
   const details=document.createElement('section');
   const ids=new Set(a.uses.map(u=>u.id));
   const labels=book.pages.filter(p=>ids.has(p.id)).map(pageName).join('、');
   row.dataset.search=[name,labels,...a.uses.map(u=>u.name)].join(" ").toLowerCase();
   details.textContent=a.uses[0].name+' · '+a.uses.length+' 次引用';
   const small=document.createElement('small');small.textContent=name+' · '+labels;details.append(small);
   const image=name.endsWith('.png');
   if(image){
    const img=new Image();img.loading='lazy';img.src=name;img.alt=a.uses[0].name;
    row.append(img);
   }
   const btn=document.createElement('button');btn.textContent=image?'替换 PNG':'替换字体';
   btn.onclick=()=>{
    const file=document.createElement('input');file.type='file';file.accept=image?'image/png':'.'+name.split('.').pop();
    file.onchange=async()=>{
     if(!file.files.length)return;
     if(!image&&!file.files[0].name.toLowerCase().endsWith('.'+name.split('.').pop())){
      alert('请使用相同格式的字体');return;
     }
     if(!confirm('覆盖 '+name+' 将影响 '+labels+' 共 '+a.uses.length+' 个实例。替换不可撤销，需要重新导出并确认这些页面。继续？'))return;
     try{
      rememberPage();
      const res=await fetch(name,{method:'PUT',headers:{'If-Match':a.hash},body:file.files[0]});
      if(!res.ok)throw new Error(await res.text());
      location.reload();
     }catch(err){alert('替换失败：'+err.message)}
    };
    file.click();
   };
   row.append(details,btn);
   box.append(row);
  }
 };
 packageButton.onclick=()=>{
  const box=dialog('导出原型制作包');
  const hint=document.createElement('p');hint.textContent='包含已选页面的当前草稿。相同素材只打包一份。';box.append(hint);
  const selected=new Set([pageKey]);
  for(const page of book.pages){
   const label=document.createElement('label'),input=document.createElement('input');
   input.type='checkbox';input.checked=selected.has(page.id);
   input.onchange=()=>input.checked?selected.add(page.id):selected.delete(page.id);
   label.append(input,pageName(page));box.append(label);
  }
  const footer=document.createElement('footer');
  for(const [text,get] of [['当前页',()=>[pageKey]],['勾选页',()=>[...selected]],['全部页面',()=>book.pages.map(p=>p.id)]]){
   const btn=document.createElement('button');btn.textContent=text;
   if(text==='全部页面')btn.className='primary-action';
   btn.onclick=async()=>{
    const chosen=new Set(get());
    if(!chosen.size){hint.textContent='请至少勾选一页';return}
    box.close();packageButton.disabled=true;
    showLayoutStatus('正在打包 '+chosen.size+' 页…');
    try{
     await exportPages(book.pages.filter(p=>chosen.has(p.id)));
     showLayoutStatus('已导出 '+chosen.size+' 页，共享素材已去重');
    }catch(err){showLayoutStatus('导出失败：'+err.message)}
    finally{packageButton.disabled=false}
   };
   footer.append(btn);
  }
  box.append(footer);
 };
}
