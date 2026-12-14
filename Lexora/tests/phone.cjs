const { chromium, devices } = require('playwright-core');
const { readFileSync } = require('node:fs');
const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
(async () => {
 const info=JSON.parse(readFileSync(process.env.LEXORA_TEST_PHONE_INFO,'utf8'));
 const endpoint='http://'+info.address+':'+info.port;
 const core='http://127.0.0.1:'+info.backend;
 const request=await fetch(core+'/api/import',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({rows:[{word:'predict'}],token:randomUUID()})});
 assert.equal(request.status,200);
 const health=await fetch(endpoint+'/api/stats');
 assert.equal(health.status,401);
 const csrf=await fetch(endpoint+'/_phone/connect',{method:'POST',body:new URLSearchParams({code:'bad'})});
 assert.equal(csrf.status,403);
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try {
  const context=await browser.newContext({...devices['iPhone 13'],defaultBrowserType:'chromium'});
  const page=await context.newPage();
  const pageErrors=[];
  page.on('pageerror',e=>pageErrors.push(e.message));
  await page.goto(endpoint+'/#daily');
  await page.getByRole('heading',{name:'配对 Lexora'}).waitFor();
  await page.getByLabel('配对码').fill('bad');
  await page.getByRole('button',{name:'连接'}).click();
  await page.getByText('配对码错误，请核对电脑上的窗口。').waitFor();
  await page.getByLabel('配对码').fill(info.code);
  await page.getByRole('button',{name:'连接'}).click();
  await page.locator('#shell').waitFor();
  assert.equal(await page.evaluate(()=>window.isSecureContext),false);
  assert.equal(await page.evaluate(()=>typeof crypto.randomUUID), 'undefined');
  await page.goto(endpoint+'/#daily');
  await page.getByRole('heading',{name:'predict',exact:true}).waitFor();
  const width=await page.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);
  assert.equal(width[0],width[1]);
  await page.locator('[data-grade="3"]').click();
  await page.getByText('已完成 1 / 1').waitFor();
  const state=await fetch(core+'/api/words?q=predict').then(r=>r.json());
  assert.equal(state.words[0].state,'good');
  await page.reload();
  await page.getByText('已完成 1 / 1').waitFor();
  assert.deepEqual(pageErrors,[]);
  const proved=await context.cookies();
  const cookie=proved.find(x=>x.name==='lexora_phone');
  assert(cookie.httpOnly && cookie.sameSite==='Strict');
  console.log('通过：iPhone 尺寸浏览器在实际 Wi-Fi IP 上配对；HTTP 下正常评价与重载；电脑共享学习状态；拒绝未配对和跨源请求。');
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});

