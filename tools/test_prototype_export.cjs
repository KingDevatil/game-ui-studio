// Run from test_handoff.py. BROWSER_PATH can select a local Chromium executable.
const {chromium}=require('playwright');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const assert=require('node:assert/strict');
const [mode,source,output]=process.argv.slice(2);
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.BROWSER_PATH||undefined});
 try{
  // Fix the viewport before navigation to avoid capturing a partially resized frame.
  const page=await browser.newPage(mode==='prototype'?{viewport:{width:160,height:120}}:{});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(pathToFileURL(path.resolve(source)).href);
  if(mode==='export'){
   await page.evaluate(()=>{
    const layer=spec.layers[0];
    Object.assign(layer,{x:11,y:-4,scale:1.5,opacity:.5});
    update(layer);
    select(layer,true);
   });
   const download=page.waitForEvent('download',{timeout:8000});
   await page.click('#prototypeExport');
   await (await download).saveAs(output);
  }else{
   await page.evaluate(async()=>{
    await document.querySelector('img').decode();
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
   });
   await page.screenshot({path:output});
   await page.mouse.click(35,25);
   assert.equal(await page.title(),'ready');
   await page.mouse.click(65,35);
   assert.equal(await page.title(),'clicked');
  }
  assert.deepEqual(errors,[]);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
