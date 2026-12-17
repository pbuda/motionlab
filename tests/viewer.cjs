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
    await p.locator('#ml-discuss').click()
    const manual=JSON.parse(await p.locator('textarea').inputValue())
    assert.equal(manual.paused,true)
    assert.equal(manual.plannedSupport,null)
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
      s.modelContent.offset=[0,-.04]
      s.modelContent.revision++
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
    assert.equal(selected.modelContent.paused,true)
    assert.equal(selected.modelContent.camera,'hand.R')
    assert(selected.modelContent.zoom>1)
    assert.match(await p.evaluate(()=>window.requestedReview.prompt),/"frame":12/)
    await setFrame(18)
    await p.evaluate(s=>window.dispatchEvent(new CustomEvent('openai:set_globals',
      {detail:{globals:{widgetState:s}}})),selected)
    assert.equal(await frame.inputValue(),'18','Ignore delayed host echo of frame 12')
    await p.evaluate(s=>{
      s.modelContent.revision=window.currentSelection.modelContent.revision+1
      window.dispatchEvent(new CustomEvent('openai:set_globals',{detail:{globals:{widgetState:s}}}))
    },selected)
    await p.waitForFunction(()=>document.querySelector('#ml-frame').value==='12')
    await p.locator('#ml-angle').selectOption('full')
    await p.locator('#ml-take').selectOption('Walk')
    await setFrame(15)
    const box=await canvas.boundingBox()
    const cx=box.x+box.width/2,cy=box.y+box.height/2
    await p.mouse.click(cx,cy-box.height*.16)
    await p.locator('.ml-pin').waitFor({state:'visible'})
    const state=()=>p.evaluate(()=>window.currentSelection.modelContent)
    const marked=await state()
    assert.equal(marked.pin.joint,'chest')
    assert.deepEqual(marked.plannedSupport,['L','R'])
    assert.equal(marked.paused,true)
    await p.mouse.move(cx,cy)
    await p.mouse.down()
    await p.mouse.move(cx+60,cy+18)
    await p.mouse.up()
    await p.mouse.wheel(0,-95)
    await p.waitForFunction(()=>window.currentSelection.modelContent.zoom>1)
    const review=await state()
    assert.deepEqual(review.pin,marked.pin)
    assert.notEqual(review.turn,marked.turn)
    assert.notEqual(review.tilt,marked.tilt)
    assert.equal(review.frame,marked.frame)
    assert.equal(review.variant,'B')
    assert.equal(review.motion,'Walk')
    await p.getByText('View saved',{exact:true}).waitFor()
    const image=await canvas.screenshot()
    const marker=await p.locator('.ml-pin').boundingBox()
    assert.equal(marker.width>0,true)
    fs.writeFileSync(path.join(dir,'selected.json'),JSON.stringify({state:review}))
    const report=JSON.parse(python('motionlab.py','replay','pair.html','--state','selected.json',
      '--glb','sample/current.glb','--reference','sample/reference.glb','-o','restored.html'))
    assert(report.verifiedCurrent&&report.verifiedReference)
    assert.equal(report.pin.joint,'chest')
    await click('clear')
    assert.equal((await state()).pin,null)
    await click('play')
    assert.equal((await state()).paused,false)
    await p.goto(pathToFileURL(path.join(dir,'restored.html')).href)
    await p.waitForFunction(()=>document.querySelector('.ml-loading').hidden)
    assert.equal(await frame.inputValue(),'15')
    assert.equal(await p.locator('#ml-play').textContent(),'Play')
    assert.equal(await p.locator('#ml-target').textContent(),'Marked · chest')
    const restored=await p.locator('.ml-pin').boundingBox()
    // CSS heights in vw can be fractional. WebGL uses integer pixels.
    assert(Math.hypot(restored.x-marker.x,restored.y-marker.y)<0.5)
    assert(image.equals(await canvas.screenshot()),'Replay must reproduce the same rendered pixels')
    await p.evaluate(()=>{window.openai.setWidgetState=async()=>{throw Error('Host unavailable')}
      window.openai.sendFollowUpMessage=async()=>{throw Error('No bridge')}})
    await click('discuss')
    await p.locator('textarea').waitFor({state:'visible'})
    assert.deepEqual(JSON.parse(await p.locator('textarea').inputValue()).pin,marked.pin)
    assert.deepEqual(errors,[])
    console.log('Offline WebGL, playback, support windows, A/B, cameras, orbit, zoom, state and simulated follow-up passed')
  }finally{ await browser.close() }
}
test().catch(error=>{console.error(error);process.exitCode=1})
