'use strict';
const ui=id=>document.getElementById(id);
const examples=JSON.parse(ui('examples').textContent);
const menu=ui('method'), editor=ui('request'), statusLine=ui('status');
const fields=ui('parameters'), hint=ui('hint');
let controller, caps, current;
for(const name of Object.keys(examples)) menu.add(new Option(name,name));

function element(tag, parent, text){
  const node=document.createElement(tag);
  if(text!==undefined) node.textContent=text;
  parent.append(node);
  return node;
}

function read(){
  try {return JSON.parse(editor.value);}
  catch {return null;}
}

function edit(key,value){
  const request=read();
  if(!request?.params)return;
  if(value===undefined)delete request.params[key];
  else request.params[key]=value;
  editor.value=JSON.stringify(request,null,2);
  const focus=document.activeElement;
  // Only a new clip changes the bounds of another field. Preserve typing and focus.
  refresh(key==='motion');
  if(focus?.id && !focus.isConnected)ui(focus.id)?.focus({preventScroll:true});
}

function choices(key,rule){
  if(key==='motion')return caps.clips.map(c=>c.name);
  if(key==='view')return caps.cameras.map(c=>c.view);
  if(key==='joint')return caps.joints;
  if(rule.type==='boolean')return [true,false];
  return rule.enum;
}

function control(parent,key,rule,value,required){
  const values=choices(key,rule);
  const field=element('div',parent);
  const buttons=key==='motion' && values.length<=5;
  field.className='field'+(buttons||key==='text'?' wide':'');
  const id='param-'+key;
  const min=rule.minimum, max=rule.maximum;
  const range=min!==undefined&&max!==undefined?' · '+min+'–'+max:'';
  const label=element('label',field,(buttons?'motion · available clips':key)+range+(rule.maxLength?' · max '+rule.maxLength:''));
  if(buttons){
    label.id=id+'-label';
    const group=element('div',field);
    group.className='choices';
    group.setAttribute('role','group');
    group.setAttribute('aria-labelledby',label.id);
    values.forEach((v,i)=>{
      const button=element('button',group,v);
      button.id=id+'-'+i;
      button.setAttribute('aria-pressed',String(value===v));
      button.onclick=()=>edit(key,v);
    });
    return;
  }
  label.htmlFor=id;
  const input=element(values?'select':'input',field);
  input.id=id;
  if(values){
    if(!required||!values.includes(value)){
      const placeholder=new Option(required?'Choose…':'Default','');
      placeholder.disabled=required;
      input.add(placeholder);
    }
    for(const v of values){
      const camera=key==='view'&&caps.cameras.find(c=>c.view===v);
      input.add(new Option(camera?camera.label+' · '+v:String(v),String(v)));
    }
    input.value=values.includes(value)?String(value):'';
    input.onchange=()=>edit(key,values.find(v=>String(v)===input.value));
  }else{
    if(rule.type==='string'){
      input.type='text';
      if(rule.maxLength)input.maxLength=rule.maxLength;
    }else{
      input.type='number';
      input.step=rule.type==='integer'?'1':'any';
      if(min!==undefined)input.min=min;
      if(max!==undefined)input.max=max;
    }
    input.value=value??'';
    input.placeholder=required?'Required':'Default';
    input.oninput=()=>{
      const next=input.type==='number'?input.valueAsNumber:input.value;
      edit(key,input.value===''?undefined:next);
    };
  }
}

function refresh(rebuild=true){
  const expanded=fields.querySelector('details')?.open;
  if(rebuild)fields.replaceChildren();
  ui('response').hidden=true;
  statusLine.classList.remove('error');
  statusLine.textContent='';
  const request=read();
  const method=request?.method;
  const known=typeof method==='string'&&Object.hasOwn(examples,method);
  if(known)menu.value=method;
  ui('method-help').textContent=examples[menu.value].summary;
  let issue='';
  if(!request){
    issue='Invalid JSON. Check the quotes and commas or reset the example.';
    if(caps&&caps.methods[menu.value].properties.motion)
      issue+=' Available clips '+caps.clips.map(c=>JSON.stringify(c.name)).join(' · ')+'.';
  }
  else if(!known)issue='Choose a viewer method from the list above.';
  else if(!request.params||typeof request.params!=='object'||Array.isArray(request.params))
    issue='Use a JSON object for params.';
  else if(caps){
    const params=request.params, schema=caps.methods[method];
    const clip=caps.clips.find(c=>c.name===(method==='session.show'?params.motion:current.motion));
    let extra;
    for(const [key,base] of Object.entries(schema.properties)){
      const rule=key==='frame'&&clip?{...base,maximum:clip.frames}:base;
      const required=schema.required.includes(key);
      const value=params[key], options=choices(key,rule);
      const advanced=method==='session.show'&&!['motion','frame','view'].includes(key);
      if(rebuild&&advanced&&!extra){
        const details=element('details',fields);
        details.open=!!expanded;
        element('summary',details,'More parameters');
        extra=element('div',details);
        extra.className='extras';
      }
      if(rebuild)control(advanced?extra:fields,key,rule,value,required);
      if(issue||(!required&&value===undefined))continue;
      if(options&&!options.includes(value)){
        const problem=value===undefined?'Missing '+key:JSON.stringify(value)+' is not a valid '+key;
        issue=problem+'. Choose '+options.join(' · ')+'.';
        if(key==='motion'&&value!==undefined)
          issue='This robot has no clip named '+JSON.stringify(value)+'. Choose '+options.join(' or ')+'. Names are case-sensitive.';
      }else if(rule.type==='number'||rule.type==='integer'){
        if(!Number.isFinite(value)||(rule.type==='integer'&&!Number.isInteger(value))||
           value<rule.minimum||value>rule.maximum){
          issue=key==='frame'&&clip?'Choose a whole frame from 0 to '+clip.frames+' for '+clip.name+'.':
            'Enter a number for '+key+(rule.minimum!==undefined?' from '+rule.minimum+' to '+rule.maximum:'')+'.';
        }
      }else if(key==='text'&&(typeof value!=='string'||!value.trim()||value.length>rule.maxLength))
        issue='Enter a note of 1 to '+rule.maxLength+' characters.';
    }
    if(params.variant==='A'&&['overlay','changes'].includes(params.mode))
      issue='Choose variant B for this mode, or switch to single or split.';
    const unknown=Object.keys(params).find(k=>!Object.hasOwn(schema.properties,k));
    if(unknown)issue='Remove the unknown parameter “'+unknown+'”.';
    if(method==='annotations.add'&&!current.pin)statusLine.textContent='Select a point on the robot first.';
    if(method==='session.show')statusLine.textContent='Try Walk at frames 15 and 16 to compare foot support.';
    if(method==='motion.select')statusLine.textContent='Run the request to start the selected clip at frame 0.';
  }
  hint.textContent=issue;
  editor.setAttribute('aria-invalid',String(!!issue));
}

function example(){
  editor.value=JSON.stringify(examples[menu.value].request,null,2);
  refresh();
}
menu.value='session.show';
menu.onchange=ui('reset').onclick=example;
editor.oninput=()=>refresh();
example();
ui('robot').addEventListener('motionlab:ready',e=>{
  controller=e.detail;
  caps=controller.capabilities();
  current=controller.call({apiVersion:caps.apiVersion,method:'session.get',params:{}}).result;
  ui('run').disabled=false;
  refresh();
},{once:true});
ui('robot').addEventListener('motionlab:change',e=>{
  const changed=current?.motion!==e.detail.motion;
  current=e.detail;
  if(changed&&menu.value==='motion.seekFrame')refresh();
});
ui('robot').addEventListener('motionlab:error',()=>{
  statusLine.textContent='The live demo needs WebGL 2 and gzip decompression. See the reference below.';
  statusLine.classList.add('error');
});
ui('run').onclick=()=>{
  let request;
  try {request=JSON.parse(editor.value);}
  catch {
    window.motionLabUsage?.request(null,false);
    statusLine.classList.add('error');
    statusLine.textContent='Invalid JSON. Check the quotes and commas.';
    ui('response').hidden=true;
    return;
  }
  const reply=controller.call(request);
  window.motionLabUsage?.request(request?.method,reply.ok);
  statusLine.classList.toggle('error',!reply.ok);
  const s=reply.result;
  statusLine.textContent=reply.ok?
    [s.motion,'Frame '+s.frame,s.camera,'Support '+(s.plannedSupport?.join(' + ')||'unknown')].join(' · '):
    hint.textContent&&reply.error.code==='invalid_params'?'Request rejected. The pose was unchanged.':reply.error.code+' · '+reply.error.message;
  ui('response').hidden=false;
  ui('response').querySelector('pre').textContent=JSON.stringify(reply,null,2);
};
