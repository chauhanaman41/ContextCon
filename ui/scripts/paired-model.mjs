import {createHmac} from "node:crypto";
export function trial(seed){
  const draw=(id,label)=>createHmac("sha256","quiet-trial-v1/"+seed).update(id+"/"+label).digest().readUInt32BE()/2**32;
  const ids=Array.from({length:360},(_,i)=>"DEMO"+String(i+1).padStart(4,"0"));
  const population=ids.map((id,i)=>({id,stage:i<310?"activation":"reengagement",
    preferred:draw(id,"channel")<.7?"email":"in_app_badge",contacts:draw(id,"contacts")<.35?1:0,
    consent:i%41===0?"no":"yes",ticket:i%47===0?"P1":"none",owner:i%53===0?"partner":"direct"}));
  const eligible=population.filter(p=>p.consent==="yes"&&p.ticket==="none"&&p.owner==="direct");
  const holdout=new Set([...eligible].sort((a,b)=>draw(a.id,"split")-draw(b.id,"split")).slice(0,Math.floor(eligible.length*.1)).map(x=>x.id));
  const active=population.filter(p=>!holdout.has(p.id));
  const csv="account,stage,preferred,contacts,consent,ticket,owner\n"+active.map(p=>Object.values(p).join(",")).join("\n");
  // Isolated score function sees private traits only after the plan is approved.
  function converted(p,message,cycle,alternatives){
    const u=draw(p.id,"conversion-"+cycle);
    const baseline=.045+.085*draw(p.id,"propensity");
    if(!message)return u<baseline;
    const length=message.length;
    const lengths=alternatives.map(x=>x.length);
    const median=(Math.max(...lengths)+Math.min(...lengths))/2;
    const concise=draw(p.id,"concise")<(p.stage==="activation"?.82:.42);
    const match=length===median?.5:Number((length<median)===concise);
    return u<baseline+.035+.38*match-.05*p.contacts-(cycle===2?.07:0);
  }
  return {ids,population,eligible,holdout,csv,converted};
}
