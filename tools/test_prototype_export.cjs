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
  if(mode==='notes'){
   const layers=page.locator('#layers');
   const help=page.locator('#previewHelp');
   assert.equal(await layers.locator('.layer').count(),194);
   for(const [width,height] of [[1280,640],[900,540],[390,780]]){
    await page.setViewportSize({width,height});
    const listHeight=()=>layers.evaluate(el=>el.clientHeight);
    const before=await listHeight();
    assert.ok(before>=height*.45, 'list height '+before+' at '+width+'x'+height);
    assert.equal(await help.isVisible(),false);
    await layers.evaluate(el=>{el.scrollTop=300});
    await page.click('#showHelp');
    assert.ok(await help.isVisible());
    assert.equal(await listHeight(),before);
    const body=help.locator('.help-body');
    assert.ok(await body.evaluate(el=>el.scrollHeight>el.clientHeight && el.scrollWidth<=el.clientWidth));
    assert.ok((await help.locator('#notes').textContent()).endsWith('项目备注末尾'));
    await body.evaluate(el=>{el.scrollTop=el.scrollHeight});
    await page.keyboard.press('Escape');
    assert.equal(await help.isVisible(),false);
    assert.equal(await layers.evaluate(el=>el.scrollTop),300);
    assert.equal(await listHeight(),before);
   }
   await page.fill('#filter','图层 193');
   assert.equal(await layers.locator('.layer').count(),1);
  }else if(mode==='export'){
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
