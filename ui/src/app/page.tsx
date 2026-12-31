"use client";

import Link from "next/link";
import {useState} from "react";
import {ArrowRight,ArrowUpRight,ArrowLeft,Check,Clock3,Headphones,Mail,ShieldCheck,Users,BookOpen,Pause,Layers3} from "lucide-react";
import {Valley} from "@/components/valley";
import {Wordmark} from "@/components/site-nav";
import {roles} from "@/lib/roles";

const examples=[
 {name:"Maya Chen",initials:"MC",intent:"Win-back email",state:"On hold",reason:"High-priority ticket open",note:"Resume after support resolves the issue.",icon:Headphones},
 {name:"Arjun Rao",initials:"AR",intent:"Product promotion",state:"At limit",reason:"Two contacts in the past week",note:"Wait until a contact leaves the weekly window.",icon:Clock3},
 {name:"Sara Silva",initials:"SS",intent:"Welcome message",state:"Eligible",reason:"Email preferred · No active holds",note:"Ready for a lifecycle manager to review.",icon:Check}
]

export default function Home(){
 const [i,set]=useState(0), item=examples[i]
 return <div className="product">
 <section className="hero">
 <Valley/><div className="wash"/>
 <div className="wrap heroInner">
 <div className="pitch"><span className="kicker"><span className="line"/> CUSTOMER CONTACT PLANNING</span>
 <h1>Know when<br/>to reach out.<br/><em>And when to wait.</em></h1>
 <p>Bring marketing, sales and support into one plan. Give every customer the right message without crowding their inbox.</p>
 <div className="inlineActions"><Link className="pill big" href="/tool">Get started <ArrowRight size={18}/></Link>
 <a href="#flow" className="quietLink">How it works <ArrowUpRight size={16}/></a></div>
 </div>
 <div className="preview">
 <div className="person"><div className="avatar">{item.initials}</div><div><strong>{item.name}</strong><small>{item.intent}</small></div><span className={"tag "+(i===2?"good":"")}>{i===2?<Check/>:<Pause/>}{item.state}</span></div>
 <div className="why" aria-live="polite"><item.icon size={19}/><div><b>{item.reason}</b><small>{item.note}</small></div></div>
 <div className="controls"><span>Example {i+1} of 3</span><div><button aria-label="Previous example" onClick={()=>set((i+2)%3)}><ArrowLeft/></button><button aria-label="Next example" onClick={()=>set((i+1)%3)}><ArrowRight/></button></div></div>
 </div></div></section>
 <div className="band"><div className="wrap">
 {[[Users,"Shared customer history"],[Clock3,"Contact limits"],[ShieldCheck,"Consent checks"],[BookOpen,"Campaign learnings"]].map(([Icon,label])=><div key={String(label)}><Icon size={21}/>{String(label)}</div>)}
 </div></div>
 <section className="wrap chapter" id="flow"><div className="kicker">HOW IT WORKS</div><h2>One plan across <em>every team.</em></h2>
 <div className="steps">{[
 [Users,"Bring the context together","Import account references, preferences, contact counts and open issues from your CRM."],
 [Layers3,"Review one recommendation","Research, audience, copy and channel agents prepare a single plan. Holds and opt-outs take priority."],
 [BookOpen,"Learn from outcomes","Bring results back from your CRM. Review the evidence before a lesson influences the next plan."]
 ].map(([Icon,title,desc],j)=><article key={j}><div><Icon/>0{j+1}</div><h3>{String(title)}</h3><p>{String(desc)}</p></article>)}</div></section>
 <section id="teams"><div className="wrap teamGrid"><div><div className="kicker">ONE WORKSPACE</div><h2>Work solo or <br/><em>with your team.</em></h2><p>Manage campaigns, contact rules and customer requests in one place. Invite teammates and choose which tools they can use.</p></div>
 <div>{roles.map(r=><Link key={r.id} href={"/tool?role="+r.id}><r.icon/><div><b>{r.tool}</b><small>{r.summary}</small></div><ArrowUpRight/></Link>)}</div></div></section>
 <section className="wrap chapter" id="results"><div className="kicker">INTEGRATION REPORT · SEED 101 · SIMULATED</div>
 <h2>What the first run <em>showed.</em></h2><p>Conversion was lower with memory enabled. The original run generated different proposals in each arm, so this difference cannot be attributed to memory alone.</p>
 <div className="scores">{[["Memory on","6.22%","28 of 450"],["Memory off","6.44%","29 of 450"],["Holdout","14.00%","7 of 50"]].map(v=><div key={v[0]}>{v[0]}<strong>{v[1]}</strong><small>{v[2]} converted</small></div>)}</div>
 <div className="inlineActions"><Link href="/evidence" className="pill">Explore the results <ArrowRight size={16}/></Link><Link className="quietLink" href="/lab">Experiment lab <ArrowUpRight size={15}/></Link></div></section>
 <footer><div className="wrap"><Wordmark/><span>Customer context powered by Meko Cloud</span><Link href="/docs">Field guide ↗</Link></div></footer>
 </div>
}
