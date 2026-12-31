"use client";

import {useEffect,useState} from "react";
import Link from "next/link";
import {Valley} from "@/components/valley";
import {Wordmark} from "@/components/site-nav";
import {roles} from "@/lib/roles";
import {Desk} from "@/components/desk";
import {AlertCircle,ArrowRight,Check,CheckCircle2,RefreshCw} from "lucide-react";

type WorkspaceStatus = {
 granted_roles?: string[];
 specialist_keys_configured?: boolean;
 amp_reachable?: boolean;
 amp_error?: string | null;
 has_policy?: boolean;
 snapshot_fresh?: boolean;
 account_count?: number;
 eligible_count?: number;
};

export default function ToolPage(){
 const [name,setName]=useState(""),[role,select]=useState(""),[active,enter]=useState(false)
 const [status,setStatus]=useState<WorkspaceStatus|null>(null)
 const [checking,setChecking]=useState(false)

 async function checkStatus(){
  setChecking(true)
  try{
   const r=await fetch("/api/proxy/workspace/status",{cache:"no-store"})
   const d=await r.json()
   if(r.ok)setStatus(d)
   else setStatus({amp_reachable:false,amp_error:typeof d.detail==="string"?d.detail:"Unable to reach workspace status endpoint."})
  }catch{
   setStatus({amp_reachable:false,amp_error:"Backend proxy is unreachable. Start FastAPI on 127.0.0.1:8000 and refresh."})
  }finally{setChecking(false)}
 }

 useEffect(()=>{
  const requested=new URLSearchParams(location.search).get("role")
  const saved=sessionStorage.getItem("qh-name")||""
  const id=requested||sessionStorage.getItem("qh-role")||""
  setName(saved)
  if(roles.some(r=>r.id===id)){select(id);enter(Boolean(saved&&!requested))}
  void checkStatus()
 },[])

 const choice=roles.find(r=>r.id===role)
 function switchRole(nextRole:string){
  if(!roles.some(r=>r.id===nextRole))return
  sessionStorage.setItem("qh-role",nextRole)
  select(nextRole)
  enter(true)
 }

 if(active&&choice)return <Desk key={role} name={name} role={choice} switchRole={switchRole} leave={()=>{
   enter(false);sessionStorage.removeItem("qh-role");history.replaceState(null,"","/tool")
 }}/>

 const granted=status?.granted_roles
 const roleAllowed=(id:string)=>!granted||granted.includes(id)
 const ready=Boolean(status?.amp_reachable&&status?.specialist_keys_configured)

 return <div className="welcome">
 <aside className="welcomeArt"><Valley/><Wordmark/><h1>Space for<br/>the <em>right</em><br/>conversation.</h1></aside>
 <form className="doc-fade-in" onSubmit={e=>{
  e.preventDefault();if(!choice||!name.trim())return
  sessionStorage.setItem("qh-name",name.trim());sessionStorage.setItem("qh-role",role)
  history.replaceState(null,"","/tool");setName(name.trim());enter(true)
 }}>
 <div className="kicker">YOUR WORKSPACE</div>
 <h1>Welcome to Quiet Hours</h1>
 <p>Tell us how you work. We’ll tailor your tools and starting view.</p>

 {status&&(
  <div className={"statusBanner "+(ready?"ok":"warn")} role="status">
   <div className="statusHead">
    {ready?<CheckCircle2 size={16}/>:<AlertCircle size={16}/>}
    <b>{ready?"Connected to Meko Cloud & AMP":"Setup check needs attention"}</b>
    <button type="button" className="iconBtn" aria-label="Recheck connection" title="Recheck connection" disabled={checking} onClick={()=>void checkStatus()}>
     <RefreshCw size={14} className={checking?"animate-spin":""}/>
    </button>
   </div>
   {ready?(
    <small>
     {status.account_count?`${status.account_count} account(s) loaded · ${status.eligible_count} eligible`:"Workspace empty — start in Marketing operations to set policy & import CSV."}
     {!status.has_policy?" Policy not set yet.":""}
     {status.has_policy&&!status.snapshot_fresh?" Snapshot refresh needed.":""}
    </small>
   ):(
    <small>
     {status.amp_error||(!status.specialist_keys_configured?"One or more specialist Meko keys (MEKO_*_KEY) are missing.":"Check backend setup.")}
     {" "}<Link href="/docs" className="underline underline-offset-2">Field guide</Link>
    </small>
   )}
  </div>
 )}

 <label htmlFor="username">What should we call you?</label>
 <input id="username" required autoComplete="nickname" placeholder="Your name" maxLength={40} value={name} onChange={e=>setName(e.target.value)}/>
 <fieldset><legend>Which team are you on?</legend>
 {roles.map(r=>{
  const allowed=roleAllowed(r.id)
  return <label className={"option"+(!allowed?" restricted":"")} key={r.id}><input type="radio" name="role" required value={r.id} checked={role===r.id} onChange={()=>select(r.id)}/>
 <r.icon/><span><b>{r.title}{!allowed&&<em className="roleNote"> · not granted</em>}</b><small>{r.summary}</small></span><span className="radio">{role===r.id&&<Check size={14}/>}</span></label>
 })}
 </fieldset>
 <button className="pill" disabled={!name.trim()||!choice}>Enter workspace <ArrowRight size={17}/></button>
 <small className="footnote">Saved for this browser session. Your role preference doesn’t grant access.</small>
 </form></div>
}
