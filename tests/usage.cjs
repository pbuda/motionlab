// Intercept the counter in both modes. Never report test visits to GoatCounter.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const path=require('node:path')
const site='https://pbuda.github.io/motionlab/'
const live=process.argv.includes('--live')
const root=path.join(__dirname,'../docs')

// Replay the captured options across two real local origins. A mocked fetch
// alone misses combinations the browser rejects before contacting the server.
async function testDelivery(browser,hit){
  const http=require('node:http')
  const received=[]
  const local=handler=>new Promise((resolve,reject)=>{
    const srv=http.createServer(handler)
    srv.once('error',reject).listen(0,'127.0.0.1',()=>resolve(srv))
  })
  const address=srv=>'http://127.0.0.1:'+srv.address().port
  const site=await local((req,res)=>{res.writeHead(200,{'Content-Type':'text/html'});res.end('<html lang="en"></html>')})
  const counter=await local((req,res)=>{
    received.push([req.method,req.url,req.headers.referer,req.headers.cookie])
    res.writeHead(200,{'Access-Control-Allow-Origin':'*','Content-Type':'image/gif'})
    res.end()
  })
  try{
    const page=await browser.newPage()
    await page.goto(address(site))
    const path=hit.url.pathname+hit.url.search
    const status=await page.evaluate(async({url,options})=>{
      const response=await fetch(url,options)
      return response.status
    },{url:address(counter)+path,options:hit.options})
    assert.equal(status,200)
    assert.deepEqual(received,[['GET',path,undefined,undefined]])
    await page.close()
  } finally {
    site.close()
    counter.close()
  }
}

async function test(){
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']})
  try{
    const ctx=await browser.newContext({serviceWorkers:'block'})
    const page=await ctx.newPage()
    const hits=[], errors=[]
    page.setDefaultTimeout(12000)
    page.on('pageerror',e=>errors.push(String(e)))
    await ctx.route('**/*',route=>{
      const req=route.request(), url=new URL(req.url())
      if(!url.href.startsWith(site)){
        errors.push(req.url())
        return route.abort()
      }
      if(live)return route.continue()
      const name=url.pathname.slice('/motionlab/'.length)||'index.html'
      assert.equal(path.basename(name),name)
      return route.fulfill({path:path.join(root,name)})
    })
    // Intercept fetch before it enters the browser's keepalive network queue.
    await page.exposeFunction('recordCount',(value,options)=>hits.push({url:new URL(value),options}))
    await page.addInitScript(()=>{
      if(location.origin!=='https://pbuda.github.io')return
      window.fetch=(url,options)=>window.recordCount(String(url),options)
      Object.defineProperties(navigator,{
        webdriver:{value:false},doNotTrack:{value:location.hash==='#dnt'?'1':'0'},
        globalPrivacyControl:{value:location.hash==='#gpc'}
      })
    })
    const ready=async url=>{
      await page.goto(url)
      await page.waitForSelector('#prepare:enabled,#run:enabled')
    }
    const click=sel=>page.locator(sel).click()
    await ready(site+'?private=SECRET#SECRET')
    await click('#prepare')
    await click('#ml-next')
    await click('#next-lesson')
    await page.goBack()
    await page.waitForSelector('a[data-page="0"][aria-current]')
    await page.evaluate(()=>{
      for(const selector of ['a[href$="#use-from-another-project"]','nav a[href^="https://github.com"]']){
        document.addEventListener('click',e=>e.preventDefault(),{once:true})
        document.querySelector(selector).click()
      }
    })
    await ready(site+'api.html')
    await click('#run')
    const request=async(method,params)=>{
      await page.fill('#request',JSON.stringify({apiVersion:1,method,params}))
      await click('#run')
    }
    await request('selection.markJoint',{joint:'arm.R'})
    await request('annotations.add',{text:'SECRET'})
    await request('motion.select',{motion:'SECRET'})
    await request('SECRET',{})
    await page.fill('#request','{SECRET')
    await click('#run')
    await ready(site+'#dnt')
    await ready(site+'#gpc')
    assert.deepEqual(errors,[])
    const counts=new Map()
    for(const {url,options} of hits){
      const id=url.searchParams.get('p')
      counts.set(id,(counts.get(id)||0)+1)
      assert.equal(url.pathname,'/count')
      assert.equal(url.origin,'https://pbuda.goatcounter.com')
      assert.equal(options.credentials,'omit')
      assert.equal(options.mode,'cors')
      assert.equal(options.redirect,'error')
      assert.equal(options.referrerPolicy,'no-referrer')
      assert(!options.headers && !options.body)
      assert.equal(options.method??'GET','GET')
      assert(!url.href.includes('SECRET'))
      assert.deepEqual([...url.searchParams.keys()],id.startsWith('/')?['p']:['p','e'])
    }
    assert.deepEqual(Object.fromEntries(counts),{
      '/motionlab/':2,'/motionlab/compare-glb-animations.html':1,'/motionlab/api.html':1,
      'viewer-ready':2,'lesson-1-start':2,'lesson-1-complete':1,'lesson-2-start':1,
      'open-github':1,'open-install':1,'api-session.show-ok':1,'api-selection.markJoint-ok':1,
      'api-annotations.add-ok':1,'api-motion.select-error':1,'api-unknown-error':2
    })
    await testDelivery(browser,hits[0])
    console.log(live?'Public':'Local', 'analytics checks passed.',hits.length,'intercepted, delivery verified on loopback.')
  }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
