"use client";

import {useState} from "react";

type Policy={passage:string;cap:number;blocked:string[];channels:string[]};
export type Proposal={action:string;account:string;label:string;stage?:string;policy?:Policy};
export type Execute=(action:string,payload:object)=>Promise<string|undefined>;

export function QuietTask({proposal,locked,execute,complete}:{
  proposal:Proposal;locked:boolean;execute:Execute;complete:(message:string)=>void
}){
  const {action,account,stage,label}=proposal;
  const [policy,setPolicy]=useState(proposal.policy);
  const [blocked,setBlocked]=useState(policy?.blocked.join(", ")||"");
  const [csv,attach]=useState("");
  const [error,fail]=useState("");
  const [confirm,ask]=useState(false);
  const [typed,type]=useState("");
  const file=action==="import"||action==="results";
  const warning=action==="delete"?"This removes the profile, blocks re-import and invalidates dependent lessons. Source CRM records and existing exports are separate.":
    ["policy","import","hold","resolve","release","protect","optout","withdraw"].includes(action)?
      "This invalidates the current plan and pending reviews. Check the account and changes carefully.":
    action==="accept"?"This promotes the reviewed preference to Meko for future plans.":
    action==="export"?"The downloaded file includes pseudonymous references. Recheck consent in your CRM before use.":
    action==="results"?"These observations become the campaign evidence. Include every approved account exactly once.":
      "This changes the shared workspace. No customer messages will be sent.";
  const disabled=locked||(file&&!csv)||(action==="delete"&&typed!==account)||
    (policy&&(!policy.channels.length||policy.cap<1||policy.cap>10||!Number.isInteger(policy.cap)||policy.passage.trim().length<8));
  async function submit(){
    if(disabled)return;
    if(!confirm){ask(true);return}
    ask(false);fail("");
    const result=await execute(action,{...(account?{account}:{}),...(stage?{stage}:{}),...(file?{csv}:{}),
      ...(policy?{policy:{...policy,blocked:blocked.split(",").map(w=>w.trim()).filter(Boolean)}}:{})});
    if(result)complete(result);
    else fail("I couldn't confirm the change. Check the workspace status below before retrying.");
  }
  return <div className="qaTask">
    <strong>{label}</strong>
    <fieldset disabled={locked||confirm}>
      {file&&<label>{action==="results"?"Outcome CSV (account,converted)":"CRM snapshot CSV"}
        <input type="file" accept=".csv,text/csv" onChange={async e=>{
          const f=e.currentTarget.files?.[0];attach("");fail("");
          if(!f)return;
          if(f.size>500000){fail("Choose a CSV under 500 KB.");return}
          try{attach(await f.text())}catch{fail("Cannot read that file.")}
        }}/>
        {csv&&<small>{Math.max(0,csv.trim().split(/\r?\n/).length-1)} data rows. The server checks the file before saving.</small>}
      </label>}
      {policy&&<>
        <label>Contacts per seven days<input type="number" min={1} max={10} value={policy.cap} onChange={e=>setPolicy({...policy,cap:Number(e.target.value)})}/></label>
        {["email","in_app_badge","sms_push"].map(ch=><label key={ch}>
          <input type="checkbox" checked={policy.channels.includes(ch)} onChange={e=>setPolicy({...policy,channels:e.target.checked?[...policy.channels,ch]:policy.channels.filter(k=>k!==ch)})}/> {ch.replaceAll("_"," ")}
        </label>)}
        <label>Exact Meko brand passage<textarea value={policy.passage} maxLength={300} onChange={e=>setPolicy({...policy,passage:e.target.value})}/></label>
        <label>Blocked phrases, comma separated<input value={blocked} onChange={e=>setBlocked(e.target.value)}/></label>
      </>}
      {action==="delete"&&<label>Type {account} to confirm deletion<input value={typed} onChange={e=>type(e.target.value)}/></label>}
    </fieldset>
    <small>{warning}</small>
    {error&&<p role="alert">{error}</p>}
    <div className="inlineActions">
      <button type="button" className="pill" disabled={disabled} onClick={submit}>{confirm?"Confirm "+label:"Review "+label}</button>
      {confirm&&<button type="button" className="secondary" onClick={()=>ask(false)}>Cancel</button>}
    </div>
  </div>
}
