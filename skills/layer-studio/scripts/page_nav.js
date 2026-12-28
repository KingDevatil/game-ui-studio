// Shared projects only. Draw visible pages from the same source as the editor.
function setupPageNav(changePage){
 const main=workspace.parentElement;
 const nav=document.createElement('nav');
 nav.id='pageNav';
 nav.setAttribute('aria-label','页面导航');
 nav.innerHTML=`
  <div class="pageHeading">
   <strong>页面 <span>${book.pages.length}</span></strong>
   <button type="button" id="togglePages" aria-controls="pageList">
    <svg aria-hidden="true" width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round">
     <rect x="1.75" y="3" width="16.5" height="14" rx="2.25"/>
     <path d="M7.5 3v14"/><path class="pageArrow" d="m14 7.5-2.5 2.5 2.5 2.5"/>
    </svg>
   </button>
  </div>
  <div id="pageList"></div>`;
 const style=document.createElement('style');
 style.textContent=`
 main.withPages{--rail:46px;--pages:clamp(190px,16vw,232px);grid-template-columns:var(--pages) minmax(0,1fr) 320px}
 main.withPages.pagesFolded{grid-template-columns:var(--rail) minmax(0,1fr) 320px}
 #pageNav{display:flex;flex-direction:column;min-height:0;background:#f8f8f4;border-right:1px solid #d2d3cb;z-index:3}
 #pageNav button{background:transparent;border:1px solid transparent;color:#434c40}
 #pageNav button:hover{background:#ecefe8}
 #pageNav button:focus-visible{outline:2px solid #467154;outline-offset:1px}
 .pageHeading{display:flex;align-items:center;justify-content:space-between;padding:10px 12px 10px 18px;border-bottom:1px solid #e0e3db}
 .pageHeading strong{display:flex;align-items:center;gap:8px;font-size:14px}
 .pageHeading span{font-size:11px;border-radius:6px;background:#e7ebe2;padding:2px 6px;color:#5e6a58}
 #togglePages{display:grid;place-items:center;padding:0;width:30px;height:30px}
 #pageList{min-height:0;overflow-y:auto;overscroll-behavior:contain;padding:12px 10px;scrollbar-width:thin}
 #pageList button{display:block;width:100%;text-align:left;padding:8px;border-radius:9px}
 #pageList button+button{margin-top:6px}
 #pageList button[aria-current]{background:#e4eee3;border-color:#82a28b;color:#30563e}
 .pageMini{display:block;aspect-ratio:16/9;overflow:hidden;border-radius:5px;background:repeating-conic-gradient(#eee 0% 25%,#fff 0% 50%) 0/12px 12px;outline:1px solid #2d42221a}
 .pageMini svg{display:block;width:100%;height:100%;pointer-events:none}
 .pageInfo{display:flex;align-items:center;gap:8px;margin-top:9px}
 .pageNo{font:600 11px/22px system-ui;font-variant-numeric:tabular-nums;text-align:center;background:#e6e9e2;border-radius:5px;min-width:25px;color:#656e60}
 [aria-current] .pageNo{background:#467154;color:#fff}
 .pageLabel{font:600 13px/20px system-ui;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 .pageLabel small{font-size:12px;font-weight:400;color:#626e60}
 #pageList button[data-draft] .pageInfo::after{content:'';width:6px;height:6px;flex:none;background:#c78329;border-radius:50%;margin-left:auto}
 .pagesFolded .pageHeading{justify-content:center;padding-inline:0}
 .pagesFolded .pageArrow{transform:translateX(25.5px) scaleX(-1)}
 .pagesFolded :is(.pageHeading strong,.pageMini,.pageLabel){display:none}
 .pagesFolded #pageList{padding:10px 5px}
 .pagesFolded #pageList button{padding:0;height:34px}
 .pagesFolded .pageInfo{margin:0;justify-content:center;position:relative}
 .pagesFolded .pageNo{color:inherit;background:transparent;line-height:30px}
 .pagesFolded #pageList button[data-draft] .pageInfo::after{position:absolute;right:1px;top:1px}
 @media(max-width:1000px){
  main.withPages{grid-template-columns:var(--rail) minmax(0,1fr) 320px}
  main.withPages:not(.pagesFolded) #pageNav{width:min(224px,80vw);box-shadow:8px 0 24px #1b2e2024}
 }
 @media(max-width:760px){
  main.withPages,main.withPages.pagesFolded{grid-template-columns:var(--rail) minmax(0,1fr);grid-template-rows:60vh auto}
  main.withPages .panel{grid-column:1/-1}
 }
 `;
 document.head.append(style);
 main.classList.add('withPages');
 main.prepend(nav);
 const toggle=byId('togglePages'),list=byId('pageList');
 const narrow=matchMedia('(max-width:1000px)');
 const preference=location.pathname+':pageRail';
 const cards=new Map();
 let folded;
 function draw(card){
  const slot=card.querySelector('.pageMini');
  const layout=card.dataset.id===pageKey?spec:pageLayout(card.dataset.id);
  const mini=makeSvg(layout);
  // Layer IDs are local to the editor. Thumbnails must not shadow its controls.
  for(const node of mini.querySelectorAll('[id]'))node.removeAttribute('id');
  slot.replaceChildren(mini);
 }
 const visible=new IntersectionObserver(entries=>{
  for(const {target,isIntersecting} of entries){
   const slot=target.querySelector('.pageMini');
   if(!folded&&isIntersecting)draw(target);
   else slot.replaceChildren();
  }
 },{root:list});
 function draft(card,dirty){
  card.toggleAttribute('data-draft',dirty);
  const title=pageName(cards.get(card))+(dirty?'（未保存）':'');
  card.title=title;
  card.setAttribute('aria-label',title);
 }
 let current;
 for(const [i,p] of book.pages.entries()){
  const card=document.createElement('button');
  card.type='button';
  card.dataset.id=p.id;
  card.innerHTML='<span class="pageMini" aria-hidden="true"></span><span class="pageInfo"><span class="pageNo"></span><span class="pageLabel"></span></span>';
  card.querySelector('.pageNo').textContent=String(i+1).padStart(2,'0');
  const label=card.querySelector('.pageLabel');
  label.textContent=p.page;
  if(p.state){
   const state=document.createElement('small');
   state.textContent=' · '+p.state;
   label.append(state);
  }
  cards.set(card,p);
  draft(card,!!sessionStorage.getItem(draftKey(p.id)));
  if(p.id===pageKey){
   current=card;
   card.setAttribute('aria-current','page');
  }
  card.onclick=()=>{
   if(narrow.matches)setFolded(true);
   changePage(p.id);
  };
  list.append(card);
 }
 function setFolded(next){
  const before=workspace.clientWidth;
  folded=next;
  main.classList.toggle('pagesFolded',folded);
  toggle.title=folded?'展开页面缩略图':'收起页面缩略图';
  toggle.setAttribute('aria-label',toggle.title);
  toggle.setAttribute('aria-expanded',String(!folded));
  visible.disconnect();
  for(const card of cards.keys()){
   if(folded)card.querySelector('.pageMini').replaceChildren();
   else visible.observe(card);
  }
  const top=current.getBoundingClientRect().top-list.getBoundingClientRect().top;
  if(top<0||top+current.offsetHeight>list.clientHeight)
   list.scrollTop+=top-(list.clientHeight-current.offsetHeight)/2;
  if(!userAdjusted)fitView();
  else{
   tx+=(workspace.clientWidth-before)/2;
   applyView();
  }
 }
 toggle.onclick=()=>{
  setFolded(!folded);
  if(!narrow.matches)sessionStorage.setItem(preference,folded?'closed':'open');
 };
 function restore(){setFolded(narrow.matches||sessionStorage.getItem(preference)==='closed')}
 narrow.addEventListener('change',restore);
 restore();
 document.addEventListener('pointerdown',e=>{
  if(narrow.matches&&!folded&&!nav.contains(e.target))setFolded(true);
 });
 nav.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!folded){toggle.click();toggle.focus()}
 });
 let timer;
 function refresh(){
  clearTimeout(timer);
  timer=setTimeout(()=>{
   draft(current,layoutJson(spec)!==layoutJson(linkedProject.layouts[pageKey]));
   if(!folded&&current.querySelector('.pageMini svg'))draw(current);
  },100);
 }
 // Listen to layer edits (including undo and imports), never editor zoom or selection.
 const edits=new MutationObserver(changes=>{
  if(changes.some(c=>c.target!==selBox))refresh();
 });
 edits.observe(svg,{subtree:true,attributes:true,childList:true});
 return refresh;
}
