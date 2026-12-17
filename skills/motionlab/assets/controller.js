// The compiler embeds this controller inside one viewer closure.
// Only the versioned call interface and detached JSON cross the boundary.
const apiVersion=contract.apiVersion
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k)
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const fail=(code,message)=>({apiVersion,ok:false,error:{code,message}})
const result=method=>({apiVersion,ok:true,method,result:structuredClone(selection())})
function capabilities(){
  return structuredClone({...contract,comparison:!!info.reference,
    clips:info.clips.map(c=>({name:c.name,frames:c.frames,seconds:c.seconds})),
    cameras:Array.from(view.options,o=>({view:o.value,label:o.textContent})),
    joints:info.mapping.map(i=>bones[i].name)})
}
function accepts(x,rule){
  if(rule.enum&&!rule.enum.includes(x))return false
  if(rule.type==='string')return typeof x==='string'&&x.length>=(rule.minLength||0)&&x.length<=(rule.maxLength??Infinity)
  if(rule.type==='boolean')return typeof x==='boolean'
  if(rule.type==='integer'&&!Number.isSafeInteger(x))return false
  return Number.isFinite(x)&&x>=(rule.minimum??-Infinity)&&x<=(rule.maximum??Infinity)
}
function jointPoint(name){
  const ids=info.mapping.filter(i=>bones[i].name===name)
  if(ids.length!==1)return null
  const joint=ids[0]
  for(let i=0;i<ni;i+=3){
    const base=indices[i]*24
    let matches=false
    for(let k=0;k<4;k++){
      if(vertices[base+20+k]&&info.mapping[vertices[base+16+k]]===joint)matches=true
    }
    if(!matches)continue
    const hit=resolvePin({triangle:i/3,bary:[1/3,1/3,1/3]})
    if(hit?.jointIndex===joint)return hit
  }
  return null
}
function call(request){
  if(!object(request)||Object.keys(request).length!==3||
     !['apiVersion','method','params'].every(k=>own(request,k)))
    return fail('invalid_request','Expected apiVersion, method and params')
  if(request.apiVersion!==apiVersion)return fail('unsupported_version','Expected apiVersion '+apiVersion)
  const {method,params:p}=request
  if(typeof method!=='string'||!own(contract.methods,method)){
    if(contract.local.includes(method))return fail('wrong_runtime','Use the local CLI for this operation')
    return fail('unknown_method','See capabilities for viewer methods')
  }
  const rule=contract.methods[method]
  if(!object(p)||!rule.required.every(k=>own(p,k))||
     !Object.keys(p).every(k=>own(rule.properties,k)&&accepts(p[k],rule.properties[k])))
    return fail('invalid_params','Invalid parameters for '+method)
  if(method==='session.get')return result(method)
  if(draft)return fail('busy','Save or cancel the open note first.')
  const motion=info.clips.find(c=>c.name===(p.motion??clip.name))
  if(!motion||p.frame>motion.frames)return fail('invalid_params','Unknown clip or frame out of bounds')
  if(p.view!==undefined&&![...view.options].some(o=>o.value===p.view))
    return fail('invalid_params','Unknown camera')
  if(!info.reference&&(p.variant==='A'||(p.mode&&p.mode!=='single')||method==='review.decide'))
    return fail('unavailable','This operation needs a reference')
  if(p.variant==='A'&&['changes','overlay'].includes(p.mode))
    return fail('invalid_params','This comparison uses B')
  switch(method){
    case 'session.show':
      applyView({view:'full',frame:0,paused:true,variant:'B',...p})
      renderNotes()
      break
    case 'motion.select':
      clip=motion;setPin(null);offset=[0,0];t=0;playing=true
      break
    case 'motion.seekFrame':seek(p.frame);break
    case 'motion.play':quarter=p.quarter??false;playing=true;break
    case 'motion.pause':playing=false;break
    case 'camera.preset':view.value=p.view;preset();break
    case 'camera.orbit':turn=p.turn;tilt=p.tilt;zoom=p.zoom;break
    case 'compare.mode':
      mode.value=p.mode;earlier=p.variant==='A';renderNotes()
      break
    case 'selection.markJoint':{
      const hit=jointPoint(p.joint)
      if(!hit)return fail('unavailable','No unique surface for that joint')
      setPin(hit);playing=false
      break
    }
    case 'annotations.add':{
      if(!pin)return fail('unavailable','Select a point first')
      const problem=saveNote(snapshot(),p.text.trim())
      if(problem)return fail('invalid_params',problem)
      scene()
      return result(method)
    }
    case 'review.decide':playing=false;verdict(p.decision==='clear'?null:p.decision);break
    default:return fail('unknown_method','Missing viewer implementation')
  }
  display();scene();save()
  return result(method)
}
Object.defineProperty(host,'motionlab',{value:Object.freeze({apiVersion,capabilities,call})})
