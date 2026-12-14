const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({
  executablePath:process.env.LEXORA_TEST_BROWSER || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  headless:true,
 });
 try{
  const page=await browser.newPage({viewport:{width:1366,height:768}});
  const faults=[];
  page.on('pageerror',e=>faults.push(e.message));
  await page.goto(process.env.LEXORA_TEST_URL+'/#words');
  await page.locator('#word-total').getByText('50,000 词').waitFor();
  const t=Date.now();
  await page.locator('.v-scroll').evaluate(e=>e.scrollTop=e.scrollHeight);
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('.v-row')).some(e=>e.offsetTop>2698000));
  assert((await page.locator('.v-row').count())<45);
  console.log('50,000 条，滚动到底部渲染耗时 '+(Date.now()-t)+' ms；DOM 只保留 '+await page.locator('.v-row').count()+' 行。');
  await page.screenshot({path:path.join(process.env.LEXORA_TEST_SHOTS,'11-library-50000.png'),fullPage:true});
  await page.goto(process.env.LEXORA_TEST_URL+'/#training?mode=list');
  await page.getByRole('heading',{name:'批量列表标记',level:1}).waitFor();
  await page.locator('.v-row').first().waitFor();
  const listStart=Date.now();
  await page.locator('.v-scroll').evaluate(e=>e.scrollTop=e.scrollHeight);
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('.v-row')).some(e=>e.offsetTop>2698000));
  const count=await page.locator('.v-row').count();
  assert(count<45);
  console.log('批量列表滚动到底部渲染耗时 '+(Date.now()-listStart)+' ms；DOM 只保留 '+count+' 行。');
  assert.deepEqual(faults,[]);
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});

