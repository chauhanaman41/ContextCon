"use client";

import {useEffect,useState} from "react";
import {Valley} from "@/components/valley";
import {Wordmark} from "@/components/site-nav";
import {roles} from "@/lib/roles";
import {Desk} from "@/components/desk";
import {ArrowRight,Check} from "lucide-react";

export default function ToolPage(){
 const [name,setName]=useState(""),[role,select]=useState(""),[active,enter]=useState(false)
 useEffect(()=>{
  const requested=new URLSearchParams(location.search).get("role")
  const saved=sessionStorage.getItem("qh-name")||""
  const id=requested||sessionStorage.getItem("qh-role")||""
  setName(saved)
  if(roles.some(r=>r.id===id)){select(id);enter(Boolean(saved&&!requested))}
 },[])
 const choice=roles.find(r=>r.id===role)
 if(active&&choice)return <Desk key={role} name={name} role={choice} leave={()=>{
   enter(false);sessionStorage.removeItem("qh-role");history.replaceState(null,"","/tool")
 }}/>
 return <div className="welcome">
 <aside className="welcomeArt"><Valley/><Wordmark/><h1>Space for<br/>the <em>right</em><br/>conversation.</h1></aside>
 <form onSubmit={e=>{
  e.preventDefault();if(!choice||!name.trim())return
  sessionStorage.setItem("qh-name",name.trim());sessionStorage.setItem("qh-role",role)
  history.replaceState(null,"","/tool");setName(name.trim());enter(true)
 }}>
 <div className="kicker">YOUR WORKSPACE</div>
 <h1>Welcome to Quiet Hours</h1>
 <p>Tell us how you work. We’ll tailor your tools and starting view.</p>
 <label htmlFor="username">What should we call you?</label>
 <input id="username" required autoComplete="nickname" placeholder="Your name" maxLength={40} value={name} onChange={e=>setName(e.target.value)}/>
 <fieldset><legend>Which team are you on?</legend>
 {roles.map(r=><label className="option" key={r.id}><input type="radio" name="role" required value={r.id} checked={role===r.id} onChange={()=>select(r.id)}/>
 <r.icon/><span><b>{r.title}</b><small>{r.summary}</small></span><span className="radio">{role===r.id&&<Check size={14}/>}</span></label>)}
 </fieldset>
 <button className="pill" disabled={!name.trim()||!choice}>Enter workspace <ArrowRight size={17}/></button>
 <small className="footnote">Saved for this browser session. Your role preference doesn’t grant access.</small>
 </form></div>
}
