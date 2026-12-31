"use client";

import {useEffect,useState,useRef} from "react"
import Link from "next/link"
import {Wordmark} from "./site-nav"
import {TeamPanel} from "./team-panel"
import {roles} from "@/lib/roles"
import {ArrowRight,BookOpen,Check,ChevronDown,Download,FileText,History,Layers,RefreshCw,Search,ShieldCheck,UploadCloud,X,AlertCircle,ArrowLeftRight,ClipboardList,Users} from "lucide-react"

type Role=typeof roles[number]
type Row={account:string;[k:string]:string}
type Plan={stage:string;message:string;channel:string;variant:number}
type Policy={cap:number;channels:string[];passage:string;blocked:string[]}
type Arm={wins:number;n:number;variant:number;interval:number[]|null}
type Data={
 revision:number;snapshot?:string;rows:Row[];policy?:Policy;status:string;plan:Record<string,Plan>
 brief:{priority?:string;objective?:string;channel?:string};conversation:string
 evidence:Record<string,{arms:Arm[];winner:number|null;status:string}>;lessons:Record<string,number>
 trace:{agent:string;choice?:string;input?:string;lesson?:string;stage?:string}[]
 audit:{actor:string;role_name:string;scope:string;at:string;action:string}[]
}
const channels:Record<string,string>={email:"Email",in_app_badge:"In-app",sms_push:"SMS / push"}
const labels:Record<string,string>={account:"Account ID",ticket:"Ticket severity",owner:"Ownership",stage:"Lifecycle stage",contacts:"Contacts · 7d",preferred:"Preferred channel",decision:"Contact status",consent:"Marketing consent",none:"No open ticket",yes:"Opted in",no:"Opted out",...channels}
function fmt(s:string){return labels[s]||s.replaceAll("_"," ").replace(/^./,v=>v.toUpperCase())}
const tabIcons=[Layers,Users,BookOpen,History]
const SAMPLE_PASSAGE="Never invent discounts or SLA numbers."
const intros:Record<string,string>={
 "Campaign plan":"Review one recommendation per eligible account before handing the plan to your team.",
 "Audience":"See which accounts are eligible and why others are on hold.",
 "Lessons":"Compare observed copy outcomes before applying a variant to the next campaign.",
 "Decision trail":"Follow each agent’s contribution to the current plan.",
 "Contact policy":"Set the rules that every campaign must follow.",
 "CRM import":"Bring in a current, pseudonymous snapshot from your CRM.",
 "Contact activity":"Review each account’s seven-day contact count and preferred channel.",
 "Support holds":"Keep promotional messages on hold while your team resolves P1 and P2 tickets.",
 "Account protection":"Keep sales and partner relationships out of automated outreach.",
 "Consent requests":"Review consent, record an opt-out or remove a workspace account.",
 "Access log":"See the most recent 100 CRM workspace reads and changes by authenticated operator.",
 "All accounts":"Find an account by its CRM reference and update its outreach restrictions."
}
const initialPolicy:Policy={cap:2,channels:["email","in_app_badge"],blocked:[],passage:""}
function PolicyForm({saved,busy,submit}:{saved?:Policy;busy:boolean;submit:(p:Policy)=>void}){
 const [p,set]=useState(saved||initialPolicy),[words,edit]=useState(p.blocked.join(", "))
 return <form className="panel settings" onSubmit={e=>{e.preventDefault();submit({...p,passage:p.passage.trim(),blocked:words.split(",").map(s=>s.trim()).filter(Boolean)})}}>
 <div className="sectionTitle"><h3>Contact limits</h3><span className="tag good">{saved?"Configured":"New policy"}</span></div>
 <label>Maximum contacts per account in seven days<input type="number" required min={1} max={10} value={p.cap||""} onChange={e=>set({...p,cap:+e.target.value})}/></label>
 <fieldset><legend>Enabled channels</legend><div className="choices">{Object.entries(channels).map(([id,label])=><label key={id}><input type="checkbox" checked={p.channels.includes(id)} onChange={e=>set({...p,channels:e.target.checked?[...p.channels,id]:p.channels.filter(x=>x!==id)})}/>{label}</label>)}</div></fieldset>
 {!p.channels.length&&<small role="alert">Select at least one channel to save this policy.</small>}
 <h3>Brand rules</h3>
 <label>Approved passage from the Meko brand knowledge base<textarea required minLength={8} maxLength={300} placeholder="Paste the exact approved wording" value={p.passage} onChange={e=>set({...p,passage:e.target.value})}/></label>
 <div className="chipRow">
  <button type="button" className="chipBtn" onClick={()=>set({...p,passage:SAMPLE_PASSAGE})}>Use sample passage</button>
  <a href="/sample/brand" className="quietLink" download><Download size={14}/> Sample brand.md</a>
 </div>
 <small>Planning checks for an exact match in your indexed Meko brand playbook before drafting.</small>
 <label>Blocked phrases<input value={words} onChange={e=>edit(e.target.value)} placeholder="Last chance, hurry, exclusive"/></label>
 <button disabled={busy||!p.channels.length||p.passage.trim().length<8} className="pill">Save policy <Check size={16}/></button></form>
}

function Importer({results,busy,approvedIds,submit}:{results?:boolean;busy:boolean;approvedIds?:string[];submit:(s:string)=>void}){
 const [csv,set]=useState(""),[error,fail]=useState(""),[loadingSample,setLoadingSample]=useState(false)
 async function loadSample(){
  setLoadingSample(true);fail("")
  try{
   const r=await fetch("/sample/contacts")
   if(!r.ok)throw Error("Could not load sample CSV.")
   set(await r.text())
  }catch(e){fail(e instanceof Error?e.message:"Could not load sample CSV.")}
  finally{setLoadingSample(false)}
 }
 function downloadResultsTemplate(){
  if(!approvedIds?.length)return
  const body=["account,converted",...approvedIds.map(id=>id+",")].join("\r\n")
  const a=document.createElement("a");a.download="outcomes-template.csv";a.href=URL.createObjectURL(new Blob([body],{type:"text/csv"}))
  document.body.appendChild(a);a.click();a.remove()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }
 const lines=csv.trim()?csv.trim().split(/\r?\n/):[]
 return <section className="panel settings">
 <h3>{results?"Record observed conversions":"Import accounts"}</h3>
 <p>{results?"Include every approved account exactly once. Use account,converted with yes or no. Only upload outcomes for the plan actually used.":"Use account IDs only. Do not include names, addresses or ticket text. Import updates matching accounts and keeps existing holds and opt-outs."}</p>
 <div className="chipRow">
  {!results?<><a href="/sample/contacts" className="quietLink" download><Download size={16}/> Download sample CSV</a>
  <button type="button" className="chipBtn" disabled={loadingSample||busy} onClick={()=>void loadSample()}>{loadingSample?"Loading…":"Load sample CSV (8 accounts)"}</button></>:
  approvedIds?.length?<button type="button" className="chipBtn" onClick={downloadResultsTemplate}><Download size={14}/> Download blank outcomes template ({approvedIds.length})</button>:null}
 </div>
 <label className="upload"><UploadCloud/>Select CSV file<input type="file" accept=".csv,text/csv" onChange={async e=>{
  const f=e.target.files?.[0]; if(!f)return
  set("");fail("")
  if(f.size>500000)return fail("Choose a file smaller than 500 KB.")
  try{set(await f.text())}catch{fail("Cannot read this file.")}
 }}/></label>
 {lines.length>0&&<><small>{Math.max(0,lines.length-1)} data lines · First 3 lines</small><pre>{lines.slice(0,3).join("\n")}</pre></>}
 {error&&<p role="alert">{error}</p>}
 <button disabled={!csv||busy} className="pill" onClick={()=>submit(csv)}>{results?"Analyze outcomes":"Import accounts"}<ArrowRight size={16}/></button>
 </section>
}

export function Desk({role,name,leave,switchRole,workspaceId,isOwner,grantedRoles}:{role:Role;name:string;leave:()=>void;switchRole?:(roleId:string)=>void;workspaceId?:string|null;isOwner?:boolean;grantedRoles?:string[]}){
 const [tab,select]=useState(0),[showTeam,setShowTeam]=useState(false),[data,set]=useState<Data>(),[busy,wait]=useState(false),[busyAction,setBusyAction]=useState(""),[elapsed,setElapsed]=useState(0)
 const [error,fail]=useState(""),[notice,say]=useState(""),[search,query]=useState(""),[filter,filterBy]=useState("All")
 const [confirm,ask]=useState<{label:string;action:string;payload:object;detail:string}>()
 const retry=useRef({body:"",key:""})
 const title=showTeam?"Team & invites":role.tabs[tab],id=role.id
 const wsQs=workspaceId?"&workspace_id="+encodeURIComponent(workspaceId):""
 const wsOnlyQs=workspaceId?"?workspace_id="+encodeURIComponent(workspaceId):""
 const go=(n:number)=>{setShowTeam(false);select(n);query("");filterBy("All");say("");fail("")}

 useEffect(()=>{
  if(!busy){setElapsed(0);return}
  const started=Date.now()
  const timer=setInterval(()=>setElapsed(Math.floor((Date.now()-started)/1000)),1000)
  return ()=>clearInterval(timer)
 },[busy])

 async function sync(action="",payload:object={}){
  if(busy)return
  wait(true);setBusyAction(action||"load");fail("");say("")
  try{
   const body=JSON.stringify({action,role:id,revision:data?.revision,...payload})
   if(action&&retry.current.body!==body)retry.current={body,key:crypto.randomUUID()}
   const useAsyncJob=action==="plan"||action==="accept"||action==="results"
   let result:any
   if(useAsyncJob){
    const startRes=await fetch("/api/proxy/workspace/jobs"+wsOnlyQs,{
     method:"POST",
     headers:{"Content-Type":"application/json","Idempotency-Key":retry.current.key},
     body,
    })
    const startData=await startRes.json()
    if(!startRes.ok)throw Error(typeof startData.detail==="string"?startData.detail:"Could not start multi-agent job.")
    if(startRes.status===202&&startData.job_id){
     const deadline=Date.now()+15*60_000
     let job:any=startData
     while(job.status==="queued"||job.status==="running"){
      if(Date.now()>deadline)throw Error("Multi-agent run is still processing. Refresh the workspace shortly.")
      await new Promise(res=>setTimeout(res,2500))
      const pollRes=await fetch(`/api/proxy/workspace/jobs/${encodeURIComponent(startData.job_id)}${wsOnlyQs}`,{cache:"no-store"})
      job=await pollRes.json()
      if(!pollRes.ok)throw Error(typeof job.detail==="string"?job.detail:"Unable to check job status.")
     }
     if(job.status==="failed")throw Error(typeof job.error==="string"?job.error:"Multi-agent job failed.")
     result=job.result
    }else{
     result=startData
    }
   }else{
    const r=await fetch("/api/proxy/workspace"+(action?wsOnlyQs:"?role="+id+wsQs),action?{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":retry.current.key},body}:{cache:"no-store"})
    result=await r.json()
    if(!r.ok)throw Error(typeof result.detail==="string"?result.detail:"Check your inputs and try again.")
   }
   set(result);filterBy("All");retry.current={body:"",key:""}
   if(action==="export")download(result)
   if(action)say(action==="export"?"Reviewed CSV prepared. Recheck holds in your CRM before using it.":action==="approve"?"Plan approved. No messages have been sent.":action==="plan"?"Draft plan created with Meko Cloud.":action==="policy"?"Contact policy saved.":action==="import"?"CRM snapshot imported.":"Workspace updated.")
  }catch(e){
   if(!action)set(undefined)
   fail(e instanceof Error?e.message:"Unable to connect to the workspace.")
  }finally{wait(false);setBusyAction("")}
 }
 useEffect(()=>{void sync()},[])
 function request(label:string,action:string,payload:object={},detail="This updates the shared workspace. Any current plan and its pending reviews will be cleared."){
   ask({label,action,payload,detail})
 }
 function rowAction(r:Row){
   const tuple = id==="support"?(["P1","P2"].includes(r.ticket)?["Resolve ticket","resolve"]:["Place P1 hold","hold"]):id==="sales"?(r.owner==="direct"?["Protect account","protect"]:["Release account","release"]):null
   return <div className="rowActions">{tuple?<button disabled={busy} onClick={()=>request(tuple[0]+" · "+r.account,tuple[1],{account:r.account})}>{tuple[0]}</button>:id==="privacy"?<>
   {r.consent==="yes"&&<button disabled={busy} onClick={()=>request("Opt out · "+r.account,"optout",{account:r.account})}>Opt out</button>}
   <button disabled={busy} className="danger" onClick={()=>request("Delete "+r.account,"delete",{account:r.account},"Permanently remove this CRM account from Quiet Hours and block reimport. This clears the current plan and all workspace lessons. You must handle deletion in the source CRM separately.")}>Delete</button></>:null}</div>
 }
 const accounts=data?.rows||[]
 const eligible=accounts.filter(c=>c.decision==="Eligible").length
 const restricted=accounts.filter(c=>id==="support"?["P1","P2"].includes(c.ticket):id==="sales"?c.owner!=="direct":c.consent==="no")
 const base=tab===0&&(id==="support"||id==="sales")?restricted:accounts
 const col=id==="support"?"ticket":id==="sales"?"owner":id==="privacy"?"consent":"decision"
 const found=base.filter(r=>r.account.toLowerCase().includes(search.toLowerCase())&&(filter==="All"||filter===r[col]))
 const plan=Object.entries(data?.plan||{})
 const needsPolicy=Boolean(data&&!data.policy&&(id==="lifecycle"||id==="operations"))
 const needsImport=Boolean(data&&data.rows.length===0&&(id==="lifecycle"||id==="operations"))
 function download(fresh:Data){
  if(fresh.status!=="approved")return
  const plan=Object.entries(fresh.plan)
  const body=["account,stage,channel,variant,message",...plan.map(([account,r])=>[account,r.stage,r.channel,r.variant,'"'+r.message.replaceAll('"','""')+'"'].join(","))].join("\r\n")
  const a=document.createElement("a");a.download="reviewed-plan-"+fresh.revision+".csv";a.href=URL.createObjectURL(new Blob([body],{type:"text/csv"}))
  document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }
 const statusText=busyAction==="plan"
  ?`Running specialist agents with Meko Cloud… (${elapsed}s elapsed — typical plan takes 1–3 min)`
  :busyAction==="accept"
  ?`Promoting approved lesson to Meko Cloud… (${elapsed}s elapsed)`
  :`Working with Meko Cloud…${elapsed>=2?` (${elapsed}s)`:""}`
 return <div className="workspace">
 <aside className="rail"><Wordmark/>
 <button className="profile" onClick={leave}><div className="avatar">{Array.from(name)[0].toUpperCase()}</div><div><b>{name}</b><small>{role.title}</small></div><ChevronDown size={16}/></button>
 <nav>
  {role.tabs.map((t,i)=>{const Icon=i===0?role.icon:tabIcons[i];return <button onClick={()=>go(i)} aria-current={!showTeam&&tab===i?"page":undefined} key={t}><Icon size={18}/>{t}</button>})}
  <button onClick={()=>{setShowTeam(true);say("");fail("")}} aria-current={showTeam?"page":undefined}><Users size={18}/>Team &amp; invites</button>
 </nav>
 {switchRole&&(isOwner||(grantedRoles&&grantedRoles.length>1))&&(
  <div className="railRoles" aria-label="Switch workspace role">
   <small>{isOwner?"ALL ROLES (OWNER)":"YOUR ROLES"}</small>
   {roles.filter(r=>!grantedRoles||grantedRoles.includes(r.id)).map(r=>(
    <button key={r.id} type="button" className={"railRoleBtn"+(!showTeam&&r.id===id?" active":"")} onClick={()=>switchRole(r.id)}>
     <r.icon size={14}/><span>{r.title}</span>
    </button>
   ))}
  </div>
 )}
 <div className="railEnd"><Link href="/docs"><FileText size={17}/>Field guide</Link><button onClick={leave}><ArrowLeftRight size={17}/>Switch role</button></div>
 </aside>
 <section className="deskBody">
 <div className="topline"><span>{showTeam?"Workspace":role.title} / <b>{title}</b></span><button className="iconBtn" title="Refresh workspace" aria-label="Refresh workspace" disabled={busy} onClick={()=>sync()}><RefreshCw className={busy?"animate-spin":""}/></button></div>
 <div className="deskInner doc-fade-in" key={title}>
 {showTeam?<TeamPanel workspaceId={workspaceId}/>:<>
 <div className="kicker">{tab===0?"WELCOME, "+name.toUpperCase():role.title.toUpperCase()}</div>
 <h1>{title}</h1><p>{intros[title]}</p>
 {error&&<div className="errorBox" role="alert"><AlertCircle/><div><b>Couldn’t complete this request</b><p>{error}</p><button onClick={()=>sync()}>Refresh workspace</button> · <Link href="/docs">Setup guide</Link></div></div>}
 {busy&&<p role="status" className="notice">{statusText}</p>}
 {notice&&<p role="status" className="notice">{notice}</p>}
 {error&&!data&&<div className="setupNote"><b>{title} · Getting connected</b>
 <p>{id==="operations"?"Connect the AMP workspace to import your CRM snapshot. You can review the required columns first.":id==="lifecycle"?"Planning requires a current CRM snapshot and a brand policy from marketing operations.":id==="privacy"?"This view requires privacy access. It shows consent status and access records without message text.":id==="support"?"Connect the support workspace to place or resolve P1 and P2 holds.": "Connect the sales workspace to review account ownership and release holds."}</p>
 {id==="operations"?<a href="/sample/contacts" download>Download CSV template</a>:<Link href="/evidence">View the published example report</Link>}</div>}
 {data&&<>
 <div className="stats">{[[accounts.length,"Accounts"],...(id==="lifecycle"||id==="operations"?[[eligible,"Eligible"],[accounts.length-eligible,data.policy?"On hold":"Awaiting policy"]]:[[restricted.length,id==="privacy"?"Opted out":id==="support"?"On hold":"Protected"],[accounts.length-restricted.length,id==="privacy"?"Opted in":id==="support"?"No critical ticket":"Direct"]])].map(([n,label])=><div key={label}><small>{label}</small><b>{n}</b></div>)}</div>
 {(needsPolicy||needsImport)&&<div className="onboardingRail" role="region" aria-label="Workspace setup checklist">
  <b>Quick setup checklist</b>
  <div className="onboardingSteps">
   <span className={data.policy?"done":""}>{data.policy?"✓":"1."} Contact policy</span>
   <span className={data.rows.length>0?"done":""}>{data.rows.length>0?"✓":"2."} CRM CSV snapshot</span>
   <span className={eligible>0?"done":""}>{eligible>0?"✓":"3."} Build campaign plan</span>
  </div>
  {id==="lifecycle"&&switchRole&&<button type="button" className="chipBtn" onClick={()=>switchRole("operations")}>Open Marketing operations <ArrowRight size={14}/></button>}
  {id==="operations"&&<div className="chipRow">
   {needsPolicy&&<button type="button" className="chipBtn" onClick={()=>go(0)}>Go to Contact policy</button>}
   {needsImport&&<button type="button" className="chipBtn" onClick={()=>go(1)}>Go to CRM import</button>}
  </div>}
 </div>}
 {title==="Contact policy"?<PolicyForm key={data.revision} saved={data.policy} busy={busy} submit={policy=>request("Save contact policy","policy",{policy})}/>:
 title==="CRM import"?<Importer key={data.revision} busy={busy} submit={csv=>request("Import account snapshot","import",{csv})}/>:
 title==="Campaign plan"?<>
 <section className="panel"><div className="sectionTitle"><h3>Outreach review</h3><span className="tag good">{fmt(data.status)}</span></div>
 {!plan.length?<div className="empty"><ClipboardList/><h3>{eligible?"Ready to plan":"No eligible accounts yet"}</h3><p>{eligible?"Create a draft using shared brand context and approved lessons.":"Set a contact policy and import accounts in Marketing operations to unlock planning."}</p>
 <div className="inlineActions">
  <button className="pill" disabled={busy||!eligible} onClick={()=>sync("plan")}>Build campaign plan <ArrowRight size={16}/></button>
  {!eligible&&switchRole&&<button type="button" className="secondary" onClick={()=>switchRole("operations")}>Open Marketing operations</button>}
 </div></div>:<>
 <p>{fmt(data.brief.objective||"")} · Review {fmt(data.brief.priority||"")} first · Lead channel {fmt(data.brief.channel||"")}</p>
 <div className="tableScroll"><table><thead><tr><th>Account</th><th>Segment</th><th>Channel</th><th>Personalized template</th></tr></thead>
 <tbody>{plan.map(([key,r])=><tr key={key}><td>{key}</td><td>{fmt(r.stage)}</td><td>{fmt(r.channel)}</td><td>{r.message}</td></tr>)}</tbody></table></div>
 <div className="inlineActions">
 {data.status==="draft"&&<button className="pill" disabled={busy} onClick={()=>request("Approve plan","approve",{},"Mark this plan ready for export. No messages will be sent.")}>Approve plan <Check size={16}/></button>}
 {data.status==="approved"&&<button className="pill" disabled={busy||!!error} onClick={()=>sync("export")}>Export reviewed CSV <Download size={16}/></button>}
 {data.status==="measured"&&<><button className="pill" disabled={busy} onClick={()=>go(2)}>Review lessons</button><small>After review, import fresh contact counts before planning again.</small></>}
 <button className="rowLink" disabled={busy} onClick={()=>request("Withdraw plan","withdraw")}>Withdraw plan</button>
 </div></>}</section>
 {data.status==="approved"&&<Importer results approvedIds={plan.map(([key])=>key)} busy={busy} submit={csv=>request("Analyze observed results","results",{csv},"These will be recorded as the outcomes of the approved plan.")}/>}</>:
 title==="Lessons"?<section className="panel"><h3>Copy performance</h3><p>Observed rates with 95% Wilson intervals. A review requires at least 30 outcomes per variant and non-overlapping intervals. These are associations, not proof of lift.</p>
 {!Object.keys(data.evidence).length&&<div className="empty"><BookOpen/>No outcomes recorded for this plan.</div>}
 {Object.entries(data.evidence).map(([stage,e])=><article className="lesson" key={stage}><div className="sectionTitle"><b>{fmt(stage)}</b><span className="tag">{fmt(e.status)}</span></div>
 {e.arms.map(a=><p key={a.variant}>Variant {a.variant+1} · {a.wins}/{a.n} converted {a.interval&&"("+a.interval.map(v=>(v*100).toFixed(1)+"%").join(" – ")+")"}<small>{plan.find(([,p])=>p.stage===stage&&p.variant===a.variant)?.[1].message}</small></p>)}
 {e.status==="pending"&&<div className="inlineActions"><button className="pill" disabled={busy} onClick={()=>request("Approve lesson","accept",{stage},"Promote this copy preference to Meko for future plans.")}>Approve variant {(e.winner??0)+1}</button><button className="secondary" disabled={busy} onClick={()=>sync("reject",{stage})}>Reject</button></div>}</article>)}
 <h3>Active lessons</h3>{Object.entries(data.lessons).map(([stage,w])=><div className="sectionTitle" key={stage}>{fmt(stage)} · Variant {w+1}<button disabled={busy} className="rowLink" onClick={()=>request("Withdraw lesson","withdraw",{stage})}>Withdraw</button></div>)}
 {!Object.keys(data.lessons).length&&<p>No active lessons.</p>}</section>:
 title==="Decision trail"?<section className="panel"><h3>Agent decisions</h3><small>{data.conversation||"Create a plan to start a trace."}</small>
 {!data.trace.length?<div className="empty"><History/><h3>No agent decisions yet</h3><p>Build a campaign plan to record Meko artifacts and each agent’s choice.</p><button type="button" className="secondary" onClick={()=>go(0)}>Go to Campaign plan</button></div>:
 data.trace.map((t,i)=><div className="lesson" key={i}><b>{fmt(t.agent)} · {t.choice??(t.lesson?"Applied approved lesson":"Observed results")}</b><small>Meko artifact · {t.input||t.lesson}</small></div>)}</section>:
 title==="Access log"?<section className="panel"><h3>Workspace activity</h3><div className="tableScroll"><table><thead><tr>{["Time","Operator","Role","Action","Visible fields"].map(k=><th key={k}>{k}</th>)}</tr></thead><tbody>{data.audit.map((a,i)=><tr key={i}><td>{new Date(a.at).toLocaleString()}</td><td>{a.actor}</td><td>{a.role_name}</td><td>{a.action}</td><td>{a.scope}</td></tr>)}</tbody></table></div>{!data.audit.length&&<p>No prior activity.</p>}</section>:
 <section className="panel">
 <div className="search"><Search size={18}/><input aria-label="Search accounts" placeholder="Search account ID" value={search} onChange={e=>query(e.target.value)}/>
 <select aria-label="Filter accounts" value={filter} onChange={e=>filterBy(e.target.value)}>{["All",...new Set(base.map(r=>r[col]))].map(k=><option value={k} key={k}>{fmt(k)}</option>)}</select></div>
 {found.length?<div className="tableScroll"><table><thead><tr>{Object.keys(found[0]).map(k=><th key={k}>{fmt(k)}</th>)}{!["lifecycle","operations"].includes(id)&&<th>Actions</th>}</tr></thead>
 <tbody>{found.map(r=><tr key={r.account}>{Object.entries(r).map(([k,v])=><td key={k}>{k===col?<span className={"tag "+(["yes","Eligible","none","resolved","direct"].includes(v)?"good":"")}>{fmt(v)}</span>:String(v)}</td>)}{!["lifecycle","operations"].includes(id)&&<td>{rowAction(r)}</td>}</tr>)}</tbody></table></div>:<div className="empty"><ShieldCheck/>No matching accounts.{tab===0&&(id==="support"||id==="sales")&&<button className="rowLink" onClick={()=>go(1)}>View all accounts</button>}</div>}
 </section>}
 <small className="reference">{data.snapshot&&"CRM snapshot · "+new Date(data.snapshot).toLocaleString()+" · "}Meko AMP · Revision {data.revision} · Planning only · No outbound delivery</small></>}
 </>}
 </div></section>
 {confirm&&<dialog className="confirmation" ref={node=>{if(node&&!node.open)node.showModal()}} onCancel={()=>ask(undefined)}>
 <div className="sectionTitle"><h3>{confirm.label}</h3><button aria-label="Cancel" onClick={()=>ask(undefined)}><X size={18}/></button></div><p>{confirm.detail}</p><div className="inlineActions"><button className="secondary" onClick={()=>ask(undefined)}>Cancel</button><button className="pill" onClick={()=>{ask(undefined);void sync(confirm.action,confirm.payload)}}>Confirm</button></div></dialog>}
 </div>
}
