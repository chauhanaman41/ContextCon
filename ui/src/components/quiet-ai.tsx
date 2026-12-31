"use client";

import {useEffect,useRef,useState} from "react";
import {ArrowUp,Expand,Minimize2,Sparkles,X} from "lucide-react";

type Turn={summary:string;answer?:string;intent:string;revision:number;conversation:string;
  suggestion?:{action:string;account:string}};
type Props={role:string;query:string;accounts:string[];revision:number;locked:boolean;
  review:(action:string,account:string)=>void};

export function QuietAI({role,query,accounts,revision,locked,review}:Props){
  const box=useRef<HTMLDialogElement>(null);
  const end=useRef<HTMLDivElement>(null);
  const [open,show]=useState(false),[wide,expand]=useState(false);
  const [turns,set]=useState<Turn[]>([]),[input,edit]=useState(""),[account,pick]=useState("");
  const [busy,wait]=useState(false),[error,fail]=useState("");
  const endpoint="/api/proxy/workspace/quiet"+query;
  useEffect(()=>{
    if(!open)return;
    const ctrl=new AbortController();
    fetch(endpoint+(query?"&":"?")+"role="+role,{signal:ctrl.signal,cache:"no-store"})
      .then(async r=>{if(!r.ok)throw Error();return r.json()})
      .then(d=>{if(!ctrl.signal.aborted)set(prev=>prev.length?prev:d.turns)})
      .catch(()=>{if(!ctrl.signal.aborted)fail("History unavailable. Check your workspace access.")});
    return ()=>ctrl.abort();
  },[open,role,query,endpoint]);
  useEffect(()=>{end.current?.scrollIntoView({block:"nearest"})},[turns,busy]);
  async function send(question:string){
    if(busy||question.trim().length<2)return;
    wait(true);fail("");edit("");
    try{
      const r=await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":crypto.randomUUID()},
        body:JSON.stringify({role,account,question})});
      const d=await r.json();
      if(!r.ok)throw Error(typeof d.detail==="string"?d.detail:"Please check your request.");
      set(t=>[...t,{...d,summary:question}]);
    }catch(e){fail(e instanceof Error?e.message:"Unable to connect.");edit(question)}
    finally{wait(false)}
  }
  const prompts=account?["Show account history","Explain this account"]:
    ["Summarize this audience",...(role==="lifecycle"?["What worked?","Draft a campaign"]:["Help"])];
  return <>
    <button type="button" className="qaLaunch" aria-label="Open Quiet AI" onClick={()=>{show(true);box.current?.showModal()}}><Sparkles size={16}/> Quiet AI</button>
    <dialog className={"qaBox"+(wide?" qaWide":"")} ref={box} onClose={()=>show(false)} aria-label="Quiet AI">
      <header><Sparkles size={19}/><strong>Quiet AI</strong>
        <button aria-label="Toggle full page" onClick={()=>expand(!wide)}>{wide?<Minimize2/>:<Expand/>}</button>
        <button aria-label="Close Quiet AI" onClick={()=>box.current?.close()}><X/></button>
      </header>
      <section key={revision} aria-live="polite">
        <small>MEKO CLOUD · {role.toUpperCase()}</small>
        <h2>What would you like to know?</h2>
        <p>Explore your current view or review an account. Changes require confirmation.</p>
        {turns.map((t,i)=><article key={i}>
          <b>{t.summary||t.intent}</b>
          <p>{t.revision===revision&&t.answer?t.answer:"Earlier request · "+t.intent}</p>
          <details><summary>Decision source</summary>AMP revision {t.revision} · Meko conversation {t.conversation}</details>
          {t.suggestion&&i===turns.length-1&&t.revision===revision&&<button className="pill" disabled={locked||busy} onClick={()=>{
            box.current?.close();review(t.suggestion!.action,t.suggestion!.account)
          }}>Review {t.suggestion.action}</button>}
        </article>)}
        {busy&&<p role="status">Checking shared context…</p>}
        {error&&<p role="alert">{error}</p>}<div ref={end}/>
      </section>
      <footer>
        <select value={account} disabled={busy} aria-label="Account context" onChange={e=>pick(e.target.value)}>
          <option value="">Workspace overview</option>{accounts.map(a=><option key={a}>{a}</option>)}
        </select>
        <div className="chipRow">{prompts.map(q=><button className="chipBtn" disabled={busy} key={q} onClick={()=>send(q)}>{q}</button>)}</div>
        <form onSubmit={e=>{e.preventDefault();void send(input)}}>
          <input aria-label="Ask Quiet AI" maxLength={600} placeholder="Ask about this workspace…" value={input} disabled={busy} onChange={e=>edit(e.target.value)}/>
          <button aria-label="Send question" disabled={busy||input.trim().length<2}><ArrowUp/></button>
        </form>
        <small>Only topic summaries persist. Keep personal details out of chat.</small>
      </footer>
    </dialog>
  </>
}
