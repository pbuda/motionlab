'use strict';

function showGuideFallback() {
  document.getElementById('robot').classList.add('unavailable');
  document.getElementById('task').textContent='The 3D guide needs WebGL 2 and gzip decompression. You can still measure foot slide frame by frame in 2D.';
  document.querySelector('.actions').hidden=true;
  const link=document.createElement('a');
  link.href='#demo';
  link.textContent='Try the 2D exercise →';
  const result=document.getElementById('result');
  result.replaceChildren(link);
  result.classList.add('success');
}

const robot=document.getElementById('robot');
robot.addEventListener('motionlab:error',showGuideFallback);
robot.addEventListener('motionlab:ready',e=>startMotionGuide(e.target,e.detail),{once:true});

function startMotionGuide(host, api) {
  const ui = id => document.getElementById(id);
  const links = [...document.querySelectorAll('.lessons a')];
  const lessons=guidePages.map(page=>page.exercise);
  let preparing=false;
  // Commands used to set up a lesson must never count as user answers.
  function run(method,params={}){
    preparing=true;
    try {
      const response=api.call({apiVersion:1,method,params});
      if(!response.ok){feedback(response.error.message);return null;}
      return response.result;
    }finally{preparing=false;}
  }
  function matches(goal, state){
    return Object.entries(goal).every(([key,value])=>{
      if(key==='newNote')return state.notes.some(n=>!initial.has(JSON.stringify(n)));
      if(key==='hasDecision')return !!state.decision;
      return JSON.stringify(state[key])===JSON.stringify(value);
    });
  }
  function hint(lesson,s){
    if(lesson.goal.plannedSupport&&s.motion==='Walk'&&s.variant==='B'){
      if(!s.paused)return 'Drag the timeline to pause. Use the arrows to step one frame.';
      return s.frame<15?'Left foot only. Step forward with ▶.':'Right foot only. Step back with ◀.';
    }
    if(lesson.goal.mode&&(s.motion!==lesson.view.motion||s.frame!==lesson.view.frame||!s.paused))
      return 'Reset the comparison to return to Salute at frame 15.';
    if(lesson.goal.newNote&&s.pin)return 'Marked '+s.pin.joint+'. Choose Add note, then Save note.';
    return lesson.hint;
  }
  function controls(lesson,s){
    if(lesson.goal.plannedSupport&&s?.paused&&s.motion==='Walk'&&s.variant==='B')
      return s.frame<15?'#ml-next':'#ml-prev';
    if(lesson.goal.newNote&&s?.pin)return '#ml-add';
    return lesson.controls.map(id=>'#'+id).join(',');
  }
  const passed = new Set();
  const mobile = ui('mobile-result');
  host.querySelector('h2').textContent='Robot · 30 fps';
  const result = ui('result'), next = ui('next-lesson'), prepare = ui('prepare'), retry = ui('retry');
  let active, initial, complete;
  const number = i => String(i+1).padStart(2,'0');
  const offline=location.protocol==='file:';
  const pageIndex=()=>{
    if(offline && /^#lesson-[1-4]$/.test(location.hash))return Number(location.hash.slice(-1))-1;
    return Math.max(0, guidePages.findIndex(page=>location.pathname.endsWith('/'+page.file)));
  };
  function displayPage(index){
    const page=guidePages[index];
    if(index)ui('reference').replaceChildren();
    else if(!ui('guide'))ui('reference').innerHTML=guideReference;
    document.title=page.title;
    document.querySelector('link[rel="canonical"]').href=page.url;
    document.querySelector('meta[name="description"]').content=page.description;
    for(const key of ['title','description','url'])
      document.querySelector('meta[property="og:'+key+'"]').content=page[key];
    ui('schema').textContent=JSON.stringify(page.schema);
    ui('topic').textContent=page.topic;
    const steps=ui('steps');
    steps.replaceChildren();
    for(const [heading,body] of page.sections){
      const h=document.createElement('h3'), text=document.createElement('p');
      h.textContent=heading;text.textContent=body;
      steps.append(h,text);
    }
    const emphasis=document.createElement('em');
    emphasis.textContent=page.heading[1];
    ui('lesson-title').replaceChildren(page.heading[0]+' ',emphasis);
    ui('step-count').textContent=number(index)+' / '+String(lessons.length).padStart(2,'0');
    ui('task').textContent=page.task;
    prepare.textContent=page.action;
  }

  function feedback(message, ok=false) {
    if(result.textContent!==message) result.textContent=message;
    result.classList.toggle('success',ok);
  }
  function coach(selector) {
    host.querySelectorAll('.coach').forEach(el=>el.classList.remove('coach'));
    if(selector)host.querySelectorAll(selector).forEach(el=>el.classList.add('coach'));
  }
  function evaluate(s) {
    const lesson=lessons[active];
    if(preparing||complete) return;
    if(!matches(lesson.goal,s)) {
      feedback(hint(lesson,s));
      coach(controls(lesson,s));
      return;
    }
    coach(null);
    complete=true;
    window.motionLabUsage?.lesson(active,true);
    passed.add(active);
    links[active].classList.add('done');
    links[active].firstElementChild.textContent='✓';
    links[active].setAttribute('aria-label',links[active].lastChild.textContent+' completed');
    prepare.hidden=true;
    next.hidden=retry.hidden=false;
    const target=nextIndex();
    next.textContent=target<0?'Explore foot slide →':'Next lesson →';
    feedback(lesson.success,true);
    mobile.hidden=false;
    mobile.querySelector('span').textContent=lesson.success;
    mobile.querySelector('button').textContent=next.textContent;
  }
  function nextIndex() {
    for(let i=1;i<=lessons.length;i++){
      const index=(active+i)%lessons.length;
      if(!passed.has(index)) return index;
    }
    return -1;
  }
  function load(index,scroll=true) {
    const lesson=lessons[index];
    const pose={...lesson.view};
    if(index===0&&matchMedia('(prefers-reduced-motion: reduce)').matches)pose.paused=true;
    const state=run('session.show',pose);
    if(!state)return false;
    if(active!==index||complete)window.motionLabUsage?.lesson(index);
    active=index;
    initial=new Set(state.notes.map(n=>JSON.stringify(n)));
    complete=false;
    mobile.hidden=true;
    coach(controls(lesson));
    passed.delete(index);
    links.forEach((link,i)=>{
      if(i===index)link.setAttribute('aria-current','step');
      else link.removeAttribute('aria-current');
    });
    links[index].classList.remove('done');
    links[index].removeAttribute('aria-label');
    links[index].firstElementChild.textContent=number(index);
    displayPage(index);
    prepare.disabled=prepare.hidden=false;
    retry.hidden=next.hidden=true;
    feedback(index===0?'Drag to orbit. Scroll to zoom.':hint(lesson,state));
    if(scroll) window.scrollTo(0,0);
    return true;
  }
  function go(index) {
    const target=offline?new URL('#lesson-'+(index+1),location.href).href:links[index].href;
    if(load(index)&&location.href!==target)history.pushState(null,'',target);
  }
  prepare.onclick=()=>{
    const lesson=lessons[active];
    if(!lesson.prepare.length)return load(active,false);
    let state;
    for(const {method,params} of lesson.prepare){
      state=run(method,params);
      if(!state)return;
    }
    evaluate(state);
  };
  retry.onclick=()=>load(active);
  next.onclick=()=>{
    const i=nextIndex();
    if(i<0)location.hash='demo';
    else go(i);
  };
  mobile.querySelector('button').onclick=()=>next.click();
  if(offline)document.querySelectorAll('[data-reference]').forEach(a=>a.href='index.html'+a.hash);
  document.addEventListener('click',e=>{
    const a=e.target.closest('a[data-page], a[data-reference]');
    if(!a||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
    if(a.hasAttribute('data-reference')){
      if(offline&&pageIndex()!==0)return;
      e.preventDefault();
      if(active!==0&&!load(0,false))return;
      history.pushState(null,'',offline?a.hash:a.href);
      ui(a.hash.slice(1)).scrollIntoView();
    }else{
      e.preventDefault();go(Number(a.dataset.page));
    }
  });
  window.addEventListener('popstate',()=>{
    const i=pageIndex();
    if(i!==active)load(i);
  });
  host.addEventListener('motionlab:change',event=>evaluate(event.detail));
  ui('ml-add').addEventListener('click',()=>coach('#ml-save'));
  ui('ml-cancel').addEventListener('click',()=>coach(null));
  load(pageIndex(),false);
  // Give existing deep links their final position after WebGL resizes the page.
  if(location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
}
