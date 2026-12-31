import report from "../../content/samples/seed-101.json"
import Link from "next/link"
import {ArrowRight} from "lucide-react"
export default function Evidence(){
 return <section className="wrap chapter product"><div className="kicker">HISTORICAL RESULTS · SIMULATED · SEED 101</div><h2>Campaign <em>evidence.</em></h2>
 <p>{report.protocol} {report.interpretation} Memory on produced one fewer conversion than memory off. The difference from holdout was −7.78 percentage points.</p>
 <div className="scores">{[report.memoryOn,report.memoryOff,report.holdout].map((v,i)=><div key={i}>{["Memory on","Memory off","Holdout"][i]}<strong>{(100*v.converted/v.n).toFixed(2)}%</strong>{v.converted} of {v.n}</div>)}</div>
 <div className="evidenceGrid"><article><h3>366 messages across four segments</h3>
 {Object.entries(report.segments).map(([k,v])=><div className="meter" key={k}><div>{k.replace("_"," ")}<b>{v}</b></div><span style={{width:v/366*100+"%"}}/></div>)}</article>
 <article><h3>What changed</h3><p>The rule applied to {report.applied} bids. {report.changed} bids differed between independently generated arms. The revised comparison freezes proposals before applying the rule.</p><p>The governed run used {report.governedTokens.toLocaleString("en-US")} prompt tokens versus {report.baselineTokens.toLocaleString("en-US")} for the baseline. This measures token use, not customer impact.</p></article></div>
 <p className="reference">Original Cycle 1 · {report.run}</p>
 <div className="inlineActions"><Link href="/lab" className="pill">Inspect run history <ArrowRight size={16}/></Link><a href="/sample/report" download className="quietLink">Download JSON ↓</a></div>
 </section>
}
