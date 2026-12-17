'use strict';
const ui=id=>document.getElementById(id);
const examples=JSON.parse(ui('examples').textContent);
const menu=ui('method'), editor=ui('request'), statusLine=ui('status');
let controller;
for(const name of Object.keys(examples)) menu.add(new Option(name,name));
function example(){
  editor.value=JSON.stringify(examples[menu.value],null,2);
  ui('response').hidden=true;
  statusLine.classList.remove('error');
  statusLine.textContent=menu.value==='annotations.add'?'Select a point on the robot first.':'Runs on the sample robot in this page.';
}
menu.value='session.show';
menu.onchange=ui('reset').onclick=example;
example();
ui('robot').addEventListener('motionlab:ready',e=>{
  controller=e.detail;
  ui('run').disabled=false;
},{once:true});
ui('robot').addEventListener('motionlab:error',()=>{
  statusLine.textContent='The live demo needs WebGL 2 and gzip decompression. See the reference below.';
  statusLine.classList.add('error');
});
ui('run').onclick=()=>{
  let request;
  try {request=JSON.parse(editor.value);}
  catch {
    statusLine.classList.add('error');
    statusLine.textContent='Invalid JSON. Check the quotes and commas.';
    ui('response').hidden=true;
    return;
  }
  const reply=controller.call(request);
  statusLine.classList.toggle('error',!reply.ok);
  const s=reply.result;
  statusLine.textContent=reply.ok?
    [s.motion,'Frame '+s.frame,s.camera,'Support '+(s.plannedSupport?.join(' + ')||'unknown')].join(' · '):
    reply.error.code+' · '+reply.error.message;
  ui('response').hidden=false;
  ui('response').querySelector('pre').textContent=JSON.stringify(reply,null,2);
};
