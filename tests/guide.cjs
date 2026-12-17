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
    await p.addInitScript(()=>{HTMLCanvasElement.prototype.getContext=()=>null})
    await p.goto(site)
    await $('#result a[href="#demo"]').waitFor()
    await click('#result a')
    await click('#fixed')
    assert.deepEqual(errors,[])

    // Read the delivered HTML before any client script can set titles or canonicals.
    const raw=await browser.newPage({javaScriptEnabled:false})
    for(const [i,url] of canonical.entries()){
      const html=live?await (await context.request.get(url)).text():fs.readFileSync(path.join(root,lessons[i].file),'utf8')
      await raw.setContent(html)
      assert.equal(await raw.title(),lessons[i].title)
      assert.equal(await raw.locator('link[rel=canonical]').getAttribute('href'),url)
      assert.equal(await raw.locator('meta[name=description]').getAttribute('content'),lessons[i].description)
      assert.equal(await raw.locator('#steps p').count(),lessons[i].sections.length)
      assert.equal(await raw.locator('h1').count(),1)
      assert.equal(JSON.parse(await raw.locator('#schema').textContent()).name,lessons[i].topic)
    }
    console.log((live?'Public':'Local')+' guide passed · four exercises, page metadata, six widths, history, 2D and fallback')
  }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
