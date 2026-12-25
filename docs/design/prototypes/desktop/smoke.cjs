// Run with Playwright available to Node. Optionally pass the exported HTML path.
const { chromium } = require('playwright');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
(async()=>{
 const browser = await chromium.launch();
 try {
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('requestfailed',r=>errors.push(r.url().slice(0,160)));
  page.setDefaultTimeout(4500);
  const click=async a=>{
    const s='[data-do="'+a+'"]:visible';
    const front=page.locator('#overlay '+s);
    return (await front.count()?front:page.locator(s)).first().click();
  };
  const key=k=>page.keyboard.press(k);
  const wait=ms=>page.waitForTimeout(ms);
  await page.goto(pathToFileURL(path.resolve(process.argv[2]||path.join(__dirname,'index.html'))).href);
  const assert=require('node:assert/strict');
  const read=expression=>page.evaluate(expression);
  const check=async(expr)=>assert.ok(await read(expr),expr);
  const esc=()=>key('Escape');
  const go=async(w,h)=>{await page.setViewportSize({width:w,height:h});await page.reload();await wait(100)};
  const layoutOK=async()=>{
    await page.waitForFunction(()=>[...document.images].every(i=>i.complete));
    await check(`layout().every(t=>!t.parked&&fits(t))&&
    [...document.querySelectorAll('.tile')].every(t=>{const r=t.getBoundingClientRect();return r.top>=61*zoom&&r.bottom<=innerHeight-65*zoom})&&
    [...document.images].every(i=>i.complete&&i.naturalWidth)`);
  };
  for(const [w,h] of [[1920,1080],[1366,768],[1280,720],[1100,680],[960,640]]){
    await go(w,h);
    for(const mode of ['thunder','tea','tide']){
      await click('panel:style');await click('theme:'+mode);await esc();await wait(125);await layoutOK();
    }
    await click('space:1');await wait(250);await layoutOK();
  }
  console.log('Five sizes x three themes, secondary space OK');
  await go(1440,900);
  await click('panel:style');await click('variant:split');await click('theme:tea');await esc();await layoutOK();
  await check("split&&theme==='tea'");
  await click('panel:control');await click('panel:net');await click('wifi');await check('!wifi');await click('wifi');
  await click('join:Aunix Guest');await click('join:Lab');await check("ssid==='Aunix Guest'");await esc();
  await click('panel:ime');await click('ime:EN');await check("ime==='EN'");
  console.log('Split bar, Wi-Fi failure and IME OK');
  await go(1440,900);await click('task:0');await click('app:todo');
  await check("document.querySelectorAll('.winbody .done').length===2");
  await click('close:todo');await click('show');await check('current().show');
  await click('panel:island');await click('island:download');await click('transfer');await click('panel:notes');
  await check("!downloading&&overlay.innerText.includes('已暂停')");
  await click('drop:meeting');await check('messages.length===2');await click('restore');await click('filter:unread');await click('clear');
  await check('messages.length===1&&!downloading');await click('restore');await click('filter:all');
  await click('message:read');await check("ws===1&&foreground()==='book-reader'&&current().quiet");
  await click('panel:notes');await click('quiet');await esc();await check("!current().quiet&&!panel&&!document.querySelector('.bell.active')");
  await click('panel:island');await click('island:music');await click('play');await esc();await check('!playing');
  console.log('Tasks, notifications, island, per-space quiet, dismissal OK');
  await go(1440,900);
  await click('dock:file-manager');await click('space:1');await click('dock:file-manager');await check("ws===0&&foreground()==='file-manager'");
  await click('dock:notes');await page.locator('textarea').fill('Focus test');
  await key('ArrowLeft');await key('Control+Backquote');await esc();
  await check("document.activeElement.tagName==='TEXTAREA'&&document.activeElement.selectionStart===9");
  await key('Control+Backquote');await key('Enter');await check("foreground()==='file-manager'");
  await click('panel:overview');await page.locator('#overlay [data-do="move:notes"]').click();await esc();
  await click('space:1');await wait(240);await check("foreground()==='notes'&&document.querySelector('textarea').value==='Focus test'");
  await check("document.activeElement.tagName==='TEXTAREA'&&document.activeElement.selectionStart===9");
  await click('min:notes');await check("foreground()!=='notes'");
  await click('space:0');await click('dock:notes');await check("ws===1&&foreground()==='notes'");
  await click('max:notes');await click('max:notes');await click('show');await check('current().show');
  await key('Control+ArrowLeft');await check('ws===0');
  await click('panel:launch');await page.locator('#query').fill('calendar');await key('Enter');await check("foreground()==='calendar'");
  console.log('Switcher, MRU, send, minimize, return, text draft, search OK');
  await go(1440,900);
  const dragTile=async(x,y,u,v)=>{
   const p=await read('[dx,dy]');const point=(a,b)=>[p[0]+88*a+36,p[1]+80*b+36];
   await page.mouse.move(...point(x,y));await page.mouse.down();await page.mouse.move(...point(u,v),{steps:8});await page.mouse.up();
  };
  await click('edit');await dragTile(0,2,4,2);await check("layout()[1].x===4");await key('Shift+ArrowRight');await check('layout()[1].w===4');
  await key('ArrowRight');await check('layout()[1].x===5');await key('Control+z');await check('layout()[1].x===4');
  await dragTile(4,2,0,0);await check("layout()[1].x===4");await click('cancel');await check('layout()[1].x===0');
  await click('edit');await dragTile(4,2,7,5);await check("panel==='box'&&layout().at(-1).w===4&&layout().at(-1).h===4");
  await page.locator('#boxname').fill('My box');await click('member:notes');await esc();await click('done');await check("layout().at(-1).data.name==='My box'&&layout().at(-1).data.apps.includes('notes')");
  await go(1440,900);await click('edit');await click('panel:add');await click('add:wide');await check('layout().at(-1).w===8&&layout().at(-1).h===3');await click('done');await layoutOK();
  console.log('Grid, conflict, cancel, keyboard, undo, 4x4 and 8x3 OK');
  assert.deepEqual(errors,[]);
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
