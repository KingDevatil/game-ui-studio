// Offline ZIP32 (stored entries). The PNGs and fonts already have internal compression.
function prototypeZip(files) {
 const table = Uint32Array.from({length:256}, (_, n) => {
  for(let i=0;i<8;i++) n=(n>>>1)^((n&1)?0xedb88320:0);
  return n;
 });
 const data=[], directory=[];
 let offset=0, directorySize=0;
 for(const [name,bytes] of files){
  const path=new TextEncoder().encode(name);
  if(files.size>=65535 || offset+bytes.length+directorySize+100+2*path.length>=0xffffffff)
   throw new Error('制作包超出 ZIP32 限制，请按页面分别导出');
  let crc=-1;
  for(const byte of bytes) crc=(crc>>>8)^table[(crc^byte)&255];
  const local=new DataView(new ArrayBuffer(30));
  local.setUint32(0,0x04034b50,true);
  local.setUint16(4,20,true);
  local.setUint16(6,0x800,true);
  local.setUint16(12,33,true); // DOS date 1980-01-01
  local.setUint32(14,~crc,true);
  local.setUint32(18,bytes.length,true);
  local.setUint32(22,bytes.length,true);
  local.setUint16(26,path.length,true);
  data.push(local,path,bytes);
  const central=new DataView(new ArrayBuffer(46));
  central.setUint32(0,0x02014b50,true);
  central.setUint16(4,20,true);
  new Uint8Array(central.buffer,6,26).set(new Uint8Array(local.buffer,4));
  central.setUint32(42,offset,true);
  directory.push(central,path);
  directorySize+=46+path.length;
  offset+=30+path.length+bytes.length;
 }
 const end=new DataView(new ArrayBuffer(22));
 end.setUint32(0,0x06054b50,true);
 end.setUint16(8,files.size,true);
 end.setUint16(10,files.size,true);
 end.setUint32(12,directorySize,true);
 end.setUint32(16,offset,true);
 return new Blob([...data,...directory,end],{type:'application/zip'});
}

async function fileHash(bytes){
 const digest=await crypto.subtle.digest('SHA-256',bytes);
 return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
}
function newState(){return __HANDOFF_STATE__}

async function prototypePackage(layout,svgSource){
 if(!globalThis.crypto?.subtle) throw new Error('请从本机预览入口或独立 HTML 导出');
 const encode=s=>new TextEncoder().encode(s);
 const files=new Map([['layout/manifest.json',encode(layoutJson(layout))]]);
 const fonts=__FONT_ASSETS__;
 for(const layer of layout.layers){
  const path=layer.type==='image'?layer.src:layer.type==='text'?layer.font_path:null;
  if(!path || files.has('layout/'+path))continue;
  if(!/^assets\/[\w.-]+$/.test(path))throw new Error('素材路径异常 '+path);
  const encoded=layer.type==='image'?
   groups.get(layer.id).querySelector('image').getAttribute('href').split(',')[1]:fonts[path];
  if(!encoded)throw new Error('缺少素材 '+path);
  const binary=atob(encoded);
  const bytes=new Uint8Array(binary.length);
  for(let i=0;i<bytes.length;i++)bytes[i]=binary.charCodeAt(i);
  files.set('layout/'+path,bytes);
 }
 const preview=await renderPng(svgSource);
 files.set('layout/preview.png',new Uint8Array(await preview.arrayBuffer()));
 const hashes={};
 for(const [name,bytes] of files){
  hashes[name]=await fileHash(bytes);
 }
 const revision=crypto.randomUUID();
 const state=newState();
 Object.assign(state.screens[0],{revision,sha256:hashes,page:layout.title||''});
 files.set('project-state.json',encode(JSON.stringify(state,null,2)));
 return {blob:prototypeZip(files),revision};
}

const packageButton=document.getElementById('prototypeExport');
packageButton.onclick=async()=>{
 packageButton.disabled=true;
 try{
  // Take both snapshots before awaiting rasterization, including unsaved changes.
  const {blob,revision}=await prototypePackage(structuredClone(spec),cleanSvgString());
  saveBlob('prototype-'+revision.slice(0,8)+'.zip',blob);
  showLayoutStatus('已发起下载制作包，包含当前未保存的调整');
 }catch(error){
  showLayoutStatus('导出制作包失败：'+error.message);
 }finally{
  packageButton.disabled=false;
 }
};
