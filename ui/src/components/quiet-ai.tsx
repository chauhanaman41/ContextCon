"use client";

import {QuietTask,type Proposal,type Execute} from "./quiet-task";
import {useAuth} from "@clerk/nextjs";
import {useEffect,useRef,useState} from "react";
import {ArrowUp,Expand,Minimize2,Sparkles,X,Copy,Check,Square} from "lucide-react";

type Turn={account?:string;guidance?:string;table?:Record<string,unknown>[];summary:string;answer?:string;intent:string;revision:number;conversation:string;
  receipt?:string;source?:string;helpful?:boolean;learned?:boolean;suggestion?:Proposal};
type Props={role:string;query:string;rows:{account:string;[k:string]:string}[];revision:number;locked:boolean;
  run:Execute;progress:string};

export function QuietAI(props:Props){
  return process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY?<SignedChat {...props}/>:<Chat {...props}/>;
}

function SignedChat(props:Props){
  const {getToken}=useAuth();
  return <Chat {...props} getToken={getToken}/>;
}

function Chat({role,query,rows,revision,locked,run,progress:taskStatus,getToken}:Props&{getToken?:()=>Promise<string|null>}){
  const box=useRef<HTMLDialogElement>(null);
  const end=useRef<HTMLDivElement>(null);
  const [open,show]=useState(false),[wide,expand]=useState(false);
  const [turns,set]=useState<Turn[]>([]),[input,edit]=useState(""),[account,pick]=useState("");
  const [busy,wait]=useState(false),[error,fail]=useState("");
  const [seconds,tick]=useState(0);
  useEffect(()=>{
    if(!busy){tick(0);return;}
    const started=Date.now();
    const timer=setInterval(()=>tick(Math.floor((Date.now()-started)/1000)),1000);
    return ()=>clearInterval(timer);
  },[busy]);
  const [phase,progress]=useState("Connecting"),[draft,write]=useState(""),[facts,preview]=useState("");
  const request=useRef<{controller:AbortController;key:string;confirmation?:Promise<void>}|null>(null);
  const [stopping,stopState]=useState(false),[notice,announce]=useState("");
  const cancelUrl="/api/proxy/workspace/quiet/cancel"+query+(query?"&":"?")+"role="+encodeURIComponent(role);
  function stop(unmount=false){
    const current=request.current;
    if(!current||current.confirmation)return;
    current.controller.abort();
    current.confirmation=(async()=>{
    if(!unmount)stopState(true);
    try{
      const r=await fetch(cancelUrl,{method:"POST",headers:{"Idempotency-Key":current.key},keepalive:true});
      const {status}=await r.json();
      if(request.current!==current)return;
      if(!r.ok)throw Error();
      if(status==="finished"){
        if(!unmount)announce("Generation finished before the stop request arrived.");
        return;
      }
      if(!unmount)announce(status==="prevented"?"Stopped before generation.":"Generation stopped.");
      current.controller.abort();
    }catch{
      if(request.current===current){
        current.controller.abort();
        if(!unmount)fail("Disconnected. The server could not confirm cancellation.");
      }
    }finally{if(!unmount&&request.current===current)stopState(false)}
    })();
  }
  const [pending,ask]=useState(""),[copied,mark]=useState(-1);
  const editor=useRef<HTMLTextAreaElement>(null);
  useEffect(()=>()=>{void stop(true)},[cancelUrl]);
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
  useEffect(()=>{end.current?.scrollIntoView({block:"nearest"})},[turns,busy,draft,facts,notice]);
  async function send(question:string){
    if(busy||locked||question.trim().length<2)return;
    const mentioned=rows.filter(row=>question.toLowerCase().split(/[^a-z0-9_-]+/).includes(row.account.toLowerCase()));
    const target=question.trim().toLowerCase()==="list eligible accounts"?"":mentioned.length===1?mentioned[0].account:account;
    if(target!==account)pick(target);
    const controller=new AbortController();
    const key=crypto.randomUUID();
    const turn:NonNullable<typeof request.current>={controller,key};
    request.current=turn;announce("");stopState(false);
    performance.clearMarks("quiet-start");
    performance.clearMarks("quiet-facts");
    performance.clearMarks("quiet-delta");
    performance.clearMarks("quiet-done");
    performance.mark("quiet-start");
    progress("Connecting");preview("");write("");
    wait(true);ask(question);fail("");edit("");
    try{
      // Connect the hosted stream directly so Stop closes the Render connection immediately.
      // Only use the signed-in user's short-lived Clerk session on the production origin.
      const token=window.location.origin==="https://quiet-hours-self.vercel.app"
        ? await getToken?.() : null;
      const streamUrl=token?"https://quiet-hours-api.onrender.com/api/v1/workspace/quiet"+query:endpoint;
      const r=await fetch(streamUrl,{signal:controller.signal,method:"POST",redirect:"error",headers:{
        ...(token?{Authorization:"Bearer "+token}:{}),Accept:"application/x-ndjson","Content-Type":"application/json","Idempotency-Key":key},
        body:JSON.stringify({role,account:target,question})});
      if(!r.ok){
        const error=await r.json();
        throw Error(typeof error.detail==="string"?error.detail:"Please check your request.");
      }
      if(!r.body || !r.headers.get("content-type")?.startsWith("application/x-ndjson"))throw Error("Streaming unavailable. Refresh and try again.");
      const reader=r.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer="",result:Turn|undefined;
      while(!result){
        const chunk=await reader.read();
        if(chunk.done)throw Error("Connection interrupted. Reopen chat to check the saved reply.");
        buffer+=chunk.value;
        const lines=buffer.split("\n");
        buffer=lines.pop()||"";
        for(const line of lines){
          if(!line.trim())continue;
          const {type,value}=JSON.parse(line);
          if(type==="cancelled"){
            announce(value==="prevented"?"Stopped before generation.":"Generation stopped.");
            edit(question);return;
          }
          if(type==="error")throw Error(value);
          if(type==="phase")progress(value);
          if(type==="facts"&&value.revision===revision){
            performance.mark("quiet-facts");preview(value.answer);
          }
          if(type==="delta"){performance.mark("quiet-delta");write(text=>text+value)}
          if(type==="reset")write("");
          if(type==="done"){performance.mark("quiet-done");result=value;}
        }
      }
      const d=result;
      if(d.account)pick(d.account);
      set(t=>[...t,{...d,summary:question}]);
    }catch(e){if(!controller.signal.aborted)fail(e instanceof Error?e.message:"Unable to connect.");edit(question)}
    finally{await turn.confirmation;preview("");write("");wait(false);ask("");request.current=null;requestAnimationFrame(()=>editor.current?.focus())}
  }
  const selected=rows.find(row=>row.account===account);
  const accounts=rows.map(row=>row.account);
  const last=turns[turns.length-1];
  const department:Record<string,string[]>={
    operations:["Import CRM snapshot","Update contact policy","Show snapshot status"],
    lifecycle:["Draft a campaign","Show draft messages","Approve plan","Export plan","Upload outcomes","What worked?","Approve lesson","Explain the decision trail"],
    support:["List urgent tickets","Place a support hold","Resolve this hold"],
    sales:["List protected accounts","Protect this account","Release this account"],
    privacy:["List opted out accounts","Opt out this account","Show access log","Delete account"]
  };
  const prompts=[...(account?[last?.intent==="history"?"Explain this account":"Show account history",...(last?.intent==="history"?[]:["Explain this account"])]:["Summarize this audience"]),...(department[role]||[])];
  async function rate(turn:Turn,helpful:boolean){
    try{
      const result=await fetch("/api/proxy/workspace/quiet/feedback"+query,{method:"POST",
        headers:{"Content-Type":"application/json","Idempotency-Key":crypto.randomUUID()},
        body:JSON.stringify({conversation:turn.conversation,role,helpful})});
      if(!result.ok)throw Error();
      set(prev=>prev.map(t=>t.conversation===turn.conversation?{...t,helpful}:t));
      announce(helpful?"I’ll remember which source helped and check it again next time.":"I’ll avoid that interpretation when an alternative is available.");
    }catch{fail("Could not record feedback. Refresh and ask again.")}
  }
  async function copy(t:Turn,i:number){
    try{
      await navigator.clipboard.writeText([t.answer,...(t.table||[]).map(row=>Object.entries(row).map(([k,v])=>k+" "+v).join(" · ")),t.guidance].filter(Boolean).join("\n"));
      mark(i);setTimeout(()=>mark(-1),1700);
    }catch{fail("Clipboard unavailable. Select the reply to copy it.")}
  }
  return <>
    <button type="button" className="qaLaunch" aria-label="Open Quiet AI" onClick={()=>{show(true);box.current?.showModal()}}><Sparkles size={16}/> Quiet AI</button>
    <dialog className={"qaBox"+(wide?" qaWide":"")} ref={box} onClose={()=>show(false)} aria-label="Quiet AI">
      <header><Sparkles size={19}/><strong>Quiet AI</strong>
        <button aria-label="Toggle full page" onClick={()=>expand(!wide)}>{wide?<Minimize2/>:<Expand/>}</button>
        <button aria-label="Close Quiet AI" onClick={()=>box.current?.close()}><X/></button>
      </header>
      <section key={revision} aria-live="polite">
        <small>MEKO CLOUD · {role.toUpperCase()}</small>
        {!turns.length&&!pending&&<div className="qaIntro"><Sparkles size={30}/><h2>What should we look at?</h2>
          <p>Ask me about your audience, a contact decision or the next step in your campaign. I’ll use what you can see in this workspace.</p></div>}
        {turns.map((t,i)=>{
          const current=t.revision===revision && !!t.answer;
          const columns=Object.keys(t.table?.[0]||{});
          return <article key={t.conversation+i}>
            <div className="qaQuestion">{t.summary||t.intent}</div>
            <strong className="qaBy"><Sparkles size={15}/>Quiet AI</strong>
            <p>{current?t.answer?.split("**").map((part,j)=>j%2?<strong key={j}>{part}</strong>:part):t.receipt||"The workspace has changed. Ask again for a current answer."}</p>
            {current&&columns.length>0&&<div className="qaData" role="region" aria-label="Answer data" tabIndex={0}><table>
              <thead><tr>{columns.map(k=><th key={k}>{k}</th>)}</tr></thead>
              <tbody>{t.table!.map((row,j)=><tr key={j}>{columns.map(k=><td key={k} data-label={k}>{String(row[k]??"—")}</td>)}</tr>)}</tbody>
            </table></div>}
            {current&&t.learned&&<small>Used your feedback and checked the current source.</small>}
            {current&&t.guidance&&<div className="qaAdvice">{t.guidance}</div>}
            <div className="qaSource"><details><summary>Decision source</summary>{t.source} · AMP revision {t.revision} · Meko conversation {t.conversation}</details>
              {current&&<button aria-label="Copy answer" title="Copy answer" onClick={()=>copy(t,i)}>{copied===i?<Check size={16}/>:<Copy size={16}/>}</button>}</div>
            {current&&!t.intent.startsWith("task_")&&<div className="chipRow">
              <button className="chipBtn" aria-pressed={t.helpful===true} onClick={()=>rate(t,true)}>Helpful</button>
              <button className="chipBtn" aria-pressed={t.helpful===false} onClick={()=>rate(t,false)}>Missed my question</button>
            </div>}
            {t.suggestion?.account&&t.suggestion.account!==account&&i===turns.length-1&&current&&
              <p>Selection changed. Ask again for the newly selected account.</p>}
            {t.suggestion&&(!t.suggestion.account||t.suggestion.account===account)&&i===turns.length-1&&current&&<QuietTask proposal={t.suggestion} locked={locked||busy}
              execute={run} complete={message=>{announce(message);
                set(prev=>prev.map(item=>item.conversation===t.conversation?
                  {...item,receipt:message,suggestion:undefined,summary:t.intent==="task_delete"?"Delete account":item.summary}:item));
                if(t.suggestion?.action==="delete"){set(prev=>prev.filter(x=>x.account!==t.account));pick("")}}}/>}
          </article>;
        })}
        {busy&&<><div className="qaQuestion">{pending}</div><div className="qaSnapshot">
          <small>Current workspace · revision {revision}</small>
          <div>{selected?selected.account+" · "+(selected.decision||selected.ticket||selected.owner||selected.consent):rows.length+" accounts in this view"}</div>
        </div>
        {facts&&<p>{facts.replaceAll("**","")}</p>}
        {draft&&<div className="qaAdvice">{draft}<span aria-hidden="true"> ▍</span></div>}
        <p role="status" className="qaThinking">{phase}… <span aria-hidden="true">{seconds}s</span></p>
        {seconds>=15&&<small>Meko is still processing your request. You can close this panel and keep working.</small>}</>}
        {taskStatus&&<p role="status">{taskStatus}</p>}
        {notice&&<p role="status">{notice}</p>}
        {error&&<p role="alert">{error}</p>}<div ref={end}/>
      </section>
      <footer>
        <select value={account} disabled={busy} aria-label="Account context" onChange={e=>pick(e.target.value)}>
          <option value="">Workspace overview</option>{accounts.map(a=><option key={a}>{a}</option>)}
        </select>
        <div className="chipRow">{prompts.map(q=><button className="chipBtn" disabled={busy||locked} key={q} onClick={()=>send(q)}>{q}</button>)}</div>
        <form onSubmit={e=>{e.preventDefault();void send(input)}}>
          <textarea ref={editor} rows={2} onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();void send(input)}}} aria-label="Ask Quiet AI" maxLength={600} placeholder="Ask about this workspace…" value={input} disabled={busy} onChange={e=>edit(e.target.value)}/>
          {busy?<button aria-label="Stop generating" title="Stop generating" disabled={stopping} type="button" onClick={()=>void stop()}><Square size={16}/></button>:<button aria-label="Send question" disabled={locked||input.trim().length<2}><ArrowUp/></button>}
        </form>
        <small>Topics and guidance are saved. Keep personal details out of chat.</small>
      </footer>
    </dialog>
  </>
}
