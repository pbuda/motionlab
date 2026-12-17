// Optional integration test. Requires Playwright, Chrome and Python on PATH.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')
const { execFileSync } = require('node:child_process')
const { chromium } = require('playwright')
const scripts = path.resolve(__dirname, '../skills/motionlab/scripts')
const dir = fs.mkdtempSync(path.join(require('node:os').tmpdir(), 'motion-review-'))
const python = (file,...args) => execFileSync(process.env.PYTHON || 'python',
  ['-B','-S',path.join(scripts,file),...args],{cwd:dir})
python('example.py','sample')
const preview = (out, ...args) => python('motionlab.py','preview','sample/current.glb','-o',out,...args)
preview('pair.html','--reference','sample/reference.glb','--metadata','sample/plan.json','--grid-mm','8')
preview('plain.html','--standalone')

async function test(){
  const browser = await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']})
  try {
    const p = await browser.newPage({viewport:{width:720,height:800}})
    const errors = []
    p.on('pageerror',e=>errors.push(String(e)))
    p.on('request',r=>{if(!r.url().startsWith('file:')) errors.push(r.url())})
    p.setDefaultTimeout(5000)
    await p.goto(pathToFileURL(path.join(dir,'plain.html')).href)
    await p.waitForFunction(()=>document.querySelector('.ml-loading').hidden)
    assert.equal(await p.locator('#ml-earlier').isVisible(),false)
    assert.equal(await p.locator('.ml-stance span').textContent(),'Support unknown')
    await p.waitForFunction(()=>Number(document.querySelector('#ml-frame').value)>0)
    await p.addInitScript(()=>{
      const uniform = WebGL2RenderingContext.prototype.uniform2f
      WebGL2RenderingContext.prototype.uniform2f=function(location,x,z){
        window.travelZ=z
        return uniform.call(this,location,x,z)
      }
      window.openai={
        setWidgetState:async s=>window.currentSelection=s,
        sendFollowUpMessage:async req=>window.requestedReview=req
      }
    })
    await p.goto(pathToFileURL(path.join(dir,'pair.html')).href)
    await p.waitForFunction(()=>document.querySelector('.ml-loading').hidden)
    const click=id=>p.locator('#ml-'+id).click()
    const frame=p.locator('#ml-frame')
    const setFrame=async n=>{
      await frame.evaluate((e,n)=>{e.value=n;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))},n)
      await p.waitForFunction(n=>document.querySelector('#ml-count').textContent.startsWith(n+' /'),n)
    }
    const canvas=p.locator('canvas')
    // Restore the second loop. An explicit step must keep the accumulated
    // displacement instead of moving the grid back to its first cycle.
    await setFrame(1)
    await p.evaluate(()=>{
      const s=structuredClone(window.currentSelection)
      s.privateContent.offset=[0,-.04]
      window.dispatchEvent(new CustomEvent('openai:set_globals',{detail:{globals:{widgetState:s}}}))
    })
    await p.waitForFunction(()=>window.travelZ<-.07)
    await click('next')
    await p.waitForFunction(()=>document.querySelector('#ml-frame').value==='2')
    assert(Math.abs(await p.evaluate(()=>window.travelZ)+.04+2*1.04/30)<.0001)
    for(const [f,sides] of [[14,'L'],[15,'LR'],[16,'R'],[30,'R']]){
      await setFrame(f)
      assert.equal(await p.locator('.on').evaluateAll(nodes=>nodes.map(n=>n.dataset.side).join('')),sides)
    }
    await setFrame(0)
    await click('next')
    assert.equal(await p.locator('#ml-play').textContent(),'Play')
    await p.waitForFunction(()=>document.querySelector('#ml-frame').value==='1')
    await click('prev')
    await p.waitForFunction(()=>document.querySelector('#ml-frame').value==='0')
    await click('slow')
    assert.equal(await p.locator('#ml-slow').getAttribute('aria-pressed'),'true')
    const b=await canvas.screenshot()
    await click('earlier')
    await p.getByText('Support unknown').waitFor()
    const a=await canvas.screenshot()
    assert(!a.equals(b),'A and B must differ')
    await click('earlier')
    await p.getByText('Planned support').waitFor()
    assert(b.equals(await canvas.screenshot()),'B must return to the same pose')
    for(const camera of ['iso','side','feet',{label:'hand.R'}]){
      await p.locator('#ml-angle').selectOption(camera)
      assert(!b.equals(await canvas.screenshot()),'Camera must change')
    }
    await p.locator('#ml-take').selectOption('Salute')
    await setFrame(12)
    await canvas.hover()
    await p.mouse.down();await p.mouse.move(160,220);await p.mouse.up()
    await p.mouse.wheel(0,-100)
    await p.waitForFunction(()=>window.currentSelection.modelContent.zoom>1)
    await click('discuss')
    const selected=await p.evaluate(()=>window.currentSelection)
    assert.equal(selected.modelContent.frame,12)
    assert.equal(selected.modelContent.motion,'Salute')
    assert.match(await p.evaluate(()=>window.requestedReview.prompt),/"frame":12/)
    await setFrame(18)
    await p.evaluate(s=>window.dispatchEvent(new CustomEvent('openai:set_globals',
      {detail:{globals:{widgetState:s}}})),selected)
    await p.waitForFunction(()=>document.querySelector('#ml-frame').value==='12')
    assert.deepEqual(errors,[])
    console.log('Offline WebGL, playback, support windows, A/B, cameras, orbit, zoom, state and simulated follow-up passed')
  }finally{ await browser.close() }
}
test().catch(error=>{console.error(error);process.exitCode=1})
