// Run node tests/guide.cjs with Playwright and Chrome. Add --live after Pages deploys.
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const path = require('node:path')
const fs = require('node:fs')
const root = path.join(__dirname, '../docs')
const site = 'https://pbuda.github.io/motionlab/'
const lessons = require('../guide/lessons.json')
const canonical = lessons.map(({file})=>file==='index.html'?site:site+file)
const live = process.argv.includes('--live')

async function test(){
  const browser = await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']})
  try {
    const errors = []
    const context = await browser.newContext({viewport:{width:1280,height:840}})
    const p = await context.newPage()
    p.setDefaultTimeout(live?20000:6000)
    p.on('pageerror',e=>errors.push(String(e)))
    p.on('response',r=>{if(r.status()>=400)errors.push(r.url())})
    // Route the actual deployment paths to local files. No static server needed.
    await context.route('**/*',route=>{
      const url = new URL(route.request().url())
      if(!url.href.startsWith(site)){
        errors.push(url.href)
        return route.abort()
      }
      if(live)return route.continue()
      const name=url.pathname.slice('/motionlab/'.length)||'index.html'
      assert.equal(path.basename(name),name)
      return route.fulfill({path:path.join(root,name)})
    })
    const $ = sel=>p.locator(sel)
    const click = sel=>$(sel).click()
    const ready = async url=>{
      await p.goto(url)
      await $('#prepare:enabled').waitFor()
    }
    const meta = async i=>{
      assert.equal(await p.title(),lessons[i].title)
      assert.equal(await $('link[rel=canonical]').getAttribute('href'),canonical[i])
      assert.equal(await $('meta[property="og:url"]').getAttribute('content'),canonical[i])
      assert.equal(JSON.parse(await $('#schema').textContent()).url,canonical[i])
      assert.equal(await $('#topic').textContent(),lessons[i].topic)
      assert.equal(await $('.lessons a[aria-current=step]').getAttribute('data-page'),String(i))
    }
    const overflow = async width=>{
      await p.setViewportSize({width,height:890})
      assert(await p.evaluate(()=>{
        const robot=document.getElementById('robot').getBoundingClientRect()
        const camera=document.getElementById('ml-angle').getBoundingClientRect()
        const motion=document.getElementById('ml-take').getBoundingClientRect()
        return document.documentElement.scrollWidth<=innerWidth &&
          motion.right<=camera.left && camera.right<=robot.right &&
          document.querySelectorAll('h1').length===1
      }),'Layout at '+width)
    }
    const complete=()=>$('.lessons a.done[aria-current]').waitFor()
    await ready(site)
    await meta(0)
    await p.waitForFunction(()=>Number(document.getElementById('ml-frame').value)>0)
    await click('#prepare')
    assert.equal(await $('#ml-frame').inputValue(),'14')
    assert.equal(await $('#next-lesson').isVisible(),false)
    await click('#ml-next')
    await complete()
    assert.equal(await $('.ml-stance strong.on').count(),2)
    await click('#next-lesson')
    await meta(1)
    assert.equal(await $('#ml-mode').inputValue(),'split')
    assert.equal(await $('#ml-frame').inputValue(),'15')
    await $('#ml-mode').selectOption('changes')
    await complete()
    await click('#next-lesson')
    await meta(2)
    await click('#prepare')
    assert.match(await $('#ml-target').innerText(),/arm.R/)
    await click('#ml-add')
    await $('#ml-comment').fill('Review the elbow <b>here</b>')
    await click('#ml-save')
    await complete()
    assert.equal(await $('#ml-list span b').count(),0)
    await click('#next-lesson')
    await meta(3)
    assert.equal(await $('.ml-dot').count(),1)
    await click('#ml-revise')
    await complete()
    assert.equal(await $('.lessons .done').count(),4)
    await click('#ml-discuss')
    const state=JSON.parse(await $('#ml-fallback textarea').inputValue())
    assert.equal(state.notes[0].pin.joint,'arm.R')
    assert.equal(state.decision,'revise')
    assert(!p.url().includes('elbow'))
    await p.goBack()
    await meta(2)
    await p.goForward()
    await meta(3)
    for(const [i,url] of canonical.entries()){
      await ready(url)
      await meta(i)
      for(const width of [320,390,540,768,960,1280])await overflow(width)
      const actual=await p.evaluate(()=>Array.from(document.querySelectorAll('.lessons a'),a=>a.href))
      assert.deepEqual(actual,canonical)
    }
    await ready(site+'?frame=18&variant=B#demo')
    assert.equal(await $('#drift').textContent(),'80 mm')
    await click('#fixed')
    assert.equal(await $('#drift').textContent(),'0 mm')
    await p.goto(site+'api.html')
    await $('#run:enabled').waitFor()
    await click('#run')
    assert.match(await $('#status').textContent(),/Frame 15.*Support L \+ R/)
    const registry = JSON.parse(fs.readFileSync(path.join(root,'api.json'),'utf8'))
    const methods = Object.keys(registry.methods).filter(k=>registry.methods[k].runtime==='viewer')
    assert.deepEqual(await $('#method option').allTextContents(),methods)
    const params=async()=>JSON.parse(await $('#request').inputValue()).params
    const response=async()=>JSON.parse(await $('#response pre').textContent())
    const caps=await p.evaluate(()=>document.querySelector('#robot > [id^="motion-"]').motionlab.capabilities())
    const options=sel=>$(sel+' option').evaluateAll(nodes=>nodes.map(n=>n.value).filter(Boolean))
    assert.deepEqual(await options('#param-view'),caps.cameras.map(c=>c.view))
    await $('#param-view').selectOption('iso')
    await $('#param-frame').fill('31')
    assert.match(await $('#hint').textContent(),/0 to 30 for Walk/)
    await $('#param-frame').fill('16')
    await click('#parameters summary')
    await $('#param-paused').selectOption('true')
    await overflow(320)
    await overflow(1280)
    await click('#run')
    assert.deepEqual((await response()).result.plannedSupport,['R'])
    assert.equal((await params()).view,'iso')
    assert.equal((await params()).paused,true)
    await $('#method').selectOption('motion.select')
    assert.deepEqual(await $('.choices button').allTextContents(),caps.clips.map(c=>c.name))
    await $('#request').fill('{motion: bow}')
    assert.match(await $('#hint').textContent(),/Invalid JSON.*Walk.*Salute/)
    await click('#reset')
    await $('#request').fill(JSON.stringify({apiVersion:1,method:'motion.select',params:{motion:'bow'}}))
    assert.match(await $('#hint').textContent(),/bow.*Walk.*Salute/)
    await overflow(320)
    await click('#run')
    assert.equal((await response()).error.code,'invalid_params')
    await p.getByRole('button',{name:'Salute',exact:true}).click()
    assert.equal((await params()).motion,'Salute')
    assert.equal(await $('#hint').textContent(),'')
    assert.equal(await $('#response').isVisible(),false)
    await click('#run')
    assert.equal((await response()).result.motion,'Salute')
    await overflow(1280)
    await $('#method').selectOption('selection.markJoint')
    assert.deepEqual(await options('#param-joint'),caps.joints)
    await $('#method').selectOption('camera.orbit')
    await $('#param-turn').fill('')
    await $('#param-turn').pressSequentially('-0.25')
    assert.equal((await params()).turn,-.25)
    for(const method of methods){
      await $('#method').selectOption(method)
      await click('#run')
      const response=JSON.parse(await $('#response pre').textContent())
      assert.equal(response.ok,true,JSON.stringify(response.error))
      assert.equal(response.method,method)
      assert.equal(response.apiVersion,1)
    }
    const checks=await p.evaluate(()=>{
      const api=document.querySelector('#robot > [id^="motion-"]').motionlab
      const call=(method,params={})=>api.call({apiVersion:1,method,params})
      const value=()=>call('session.get').result
      const before=value(), copy=value()
      copy.notes.length=0
      const methods=api.capabilities().methods
      delete methods['motion.play']
      const errors=[
        call('camera.orbit',{turn:0,tilt:1,zoom:-1}),
        call('session.show',{motion:'Walk',frame:1000}),
        call('session.show',{motion:'Walk',paused:'true'}),
        call('motion.seekFrame',{frame:1,extra:true}),
        call('motion.play',{quarter:1}),
        call('selection.markJoint',{joint:'unknown'}),
        call('model.inspect',{glb:'current.glb'}),
        call('unknown'),
        api.call({apiVersion:2,method:'session.get',params:{}})
      ]
      return {codes:errors.map(r=>r.error.code),detached:!!api.capabilities().methods['motion.play'],
        unchanged:JSON.stringify(before)===JSON.stringify(value()),notes:value().notes.length}
    })
    assert.deepEqual(checks,{codes:['invalid_params','invalid_params','invalid_params','invalid_params',
      'invalid_params','unavailable','wrong_runtime','unknown_method','unsupported_version'],
      detached:true,unchanged:true,notes:1})
    for(const width of [320,768,1280])await overflow(width)
    await $('#request').fill('{')
    await click('#run')
    assert.match(await $('#status').textContent(),/Invalid JSON/)
    await click('#reset')
    assert.equal(JSON.parse(await $('#request').inputValue()).method,'review.decide')
    await p.addInitScript(()=>{HTMLCanvasElement.prototype.getContext=()=>null})
    await p.goto(site)
    await $('#result a[href="#demo"]').waitFor()
    await click('#result a')
    await click('#fixed')
    assert.deepEqual(errors,[])

    // Read the delivered HTML before any client script can set titles or canonicals.
    const raw=await browser.newPage({javaScriptEnabled:false})
    const readMap=async file=>live?(await (await context.request.get(site+file)).text()):
      fs.readFileSync(path.join(root,file),'utf8')
    const locations=[...canonical,site+'api.html']
    assert.deepEqual((await readMap('sitemap.txt')).trimEnd().split(/\r?\n/),locations)
    assert.deepEqual(Array.from((await readMap('sitemap.xml')).matchAll(/<loc>([^<]+)<\/loc>/g),m=>m[1]),locations)
    for(const [i,url] of canonical.entries()){
      const html=live?await (await context.request.get(url)).text():fs.readFileSync(path.join(root,lessons[i].file),'utf8')
      await raw.setContent(html)
      assert.equal(await raw.title(),lessons[i].title)
      assert.equal(await raw.locator('link[rel=canonical]').getAttribute('href'),url)
      assert.equal(await raw.locator('meta[name=description]').getAttribute('content'),lessons[i].description)
      assert.match(await raw.locator('meta[name=google-site-verification]').getAttribute('content'),/^[a-zA-Z0-9_-]+$/)
      assert.equal(await raw.locator('#steps p').count(),lessons[i].sections.length)
      assert.equal(await raw.locator('h1').count(),1)
      assert.equal(JSON.parse(await raw.locator('#schema').textContent()).name,lessons[i].topic)
    }
    console.log((live?'Public':'Local')+' guide passed · exercises, viewer API, parameter controls, invalid inputs, metadata, widths, history, 2D and fallback')
  }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
