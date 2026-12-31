const {chromium}=require('playwright');
const path=require('node:path');
const assert=require('node:assert/strict');
const [url,dir]=process.argv.slice(2);
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.BROWSER_PATH||undefined});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:720}});
  page.setDefaultTimeout(6000);
  const errors=[];
  page.on('pageerror',e=>{console.error(e);errors.push(e.message)});
  page.on('console',msg=>{if(msg.type()==='error')console.error(msg.text())});
  await page.goto(url);
  const current=page.locator('#pageList [aria-current="page"]');
  const toggle=page.locator('#togglePages');
  const workspaceWidth=()=>page.locator('#workspace').evaluate(el=>el.clientWidth);
  await current.locator('svg').waitFor();
  assert.equal(await page.locator('#pageList button').count(),3);
  assert.equal(await current.getAttribute('data-id'),'bag');
  assert.equal(await page.locator('#pageList svg [id]').count(),0);
  await page.click('#showHelp');
  assert.ok((await page.textContent('.preview-help')).includes('切页保留'));
  assert.equal(await page.locator('.project-notes').isVisible(),false);
  assert.equal(await page.locator('#projectSaveHint').isVisible(),false);
  await page.click('#previewHelp button');
  const full=await workspaceWidth();
  await toggle.click();
  assert.equal(await toggle.getAttribute('aria-expanded'),'false');
  assert.equal(await page.locator('#pageList .pageMini svg').count(),0);
  assert.ok(await workspaceWidth()>full);
  await toggle.click();
  assert.equal(await workspaceWidth(),full);
  await page.click('#zoom100');
  const center=()=>page.evaluate(()=>{
   const area=document.querySelector('#workspace').getBoundingClientRect();
   const canvas=document.querySelector('#canvas').getBoundingClientRect();
   return Math.round(canvas.left-area.left+(canvas.width-area.width)/2);
  });
  await toggle.click();
  assert.equal(await center(),0);
  assert.equal(await page.textContent('#zoomLabel'),'100%');
  await toggle.click();
  await page.click('#zoomFit');
  const change=async id=>{
   await Promise.all([page.waitForURL('**/preview.html?page='+id),page.selectOption('#pageChoice',id)]);
   await page.waitForSelector('#pageChoice');
  };
  async function save(scope,name){
   await page.click('#prototypeExport');
   if(name==='selected')await page.locator('dialog input').nth(0).check();
   const download=page.waitForEvent('download');
   await page.getByRole('button',{name:scope,exact:true}).click();
   await (await download).saveAs(path.join(dir,name+'.zip'));
  }
  const x=page.getByLabel('按钮 X',{exact:true}).last();
  await x.fill('17');
  await current.locator('g[transform="translate(17 20)"]').waitFor();
  await Promise.all([page.waitForURL('**/preview.html?page=shop'),
                     page.locator('#pageList [data-id="shop"]').click()]);
  assert.equal(await page.inputValue('#pageChoice'),'shop');
  assert.equal(await current.getAttribute('data-id'),'shop');
  assert.ok(await page.locator('#pageList [data-id="bag"][data-draft]').count());
  assert.equal(await x.inputValue(),'30');
  await x.fill('45');
  const response=page.waitForResponse(res=>res.url().endsWith('/save/shop'));
  await page.click('#jsonSaveCurrent');
  assert.equal((await response).status(),204);
  await save('当前页','current');
  await save('勾选页','selected');
  await toggle.click();
  await Promise.all([page.waitForURL('**/preview.html?page=bag'),
                     page.locator('#pageList [data-id="bag"]').click()]);
  assert.equal(await toggle.getAttribute('aria-expanded'),'false');
  await toggle.click();
  await current.locator('svg').waitFor();
  assert.equal(await x.inputValue(),'17');
  await change('detail');
  await change('bag');
  assert.equal(await x.inputValue(),'17');
  await save('全部页面','all');
  await page.click('#library');
  assert.match(await page.locator('dialog[open]').innerText(),/2 份素材 · 4 次引用/);
  await page.fill('dialog input[type=search]','shop');
  assert.equal(await page.locator('dialog article:visible').count(),1);
  await page.fill('dialog input[type=search]','');
  const chooser=page.waitForEvent('filechooser');
  await page.getByText('替换 PNG').first().click();
  page.once('dialog',async dialog=>{
   assert.match(dialog.message(),/bag.*shop/);
   await dialog.accept();
  });
  const reload=page.waitForEvent('load');
  await (await chooser).setFiles(path.join(dir,'replace.png'));
  await reload;
  await save('全部页面','after');
  await page.setViewportSize({width:390,height:780});
  await page.waitForSelector('#togglePages[aria-expanded="false"]');
  await toggle.click();
  await current.locator('svg').waitFor();
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await Promise.all([page.waitForURL('**/preview.html?page=detail'),
                     page.locator('#pageList [data-id="detail"]').click()]);
  assert.equal(await toggle.getAttribute('aria-expanded'),'false');
  assert.deepEqual(errors,[]);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
