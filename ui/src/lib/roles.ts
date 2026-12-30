import {Megaphone,Settings2,Headphones,Handshake,ShieldCheck} from "lucide-react"

export const roles=[
 {id:"lifecycle",title:"Lifecycle & CRM",icon:Megaphone,summary:"Plan outreach and approve lessons",tabs:["Campaign plan","Audience","Lessons","Decision trail"]},
 {id:"operations",title:"Marketing operations",icon:Settings2,summary:"Set contact limits, channels and brand rules",tabs:["Contact policy","CRM import","Contact activity"]},
 {id:"support",title:"Customer success & support",icon:Headphones,summary:"Pause outreach for serious support issues",tabs:["Support holds","All accounts"]},
 {id:"sales",title:"Sales & partners",icon:Handshake,summary:"Protect sales and partner relationships",tabs:["Account protection","All accounts"]},
 {id:"privacy",title:"Privacy & compliance",icon:ShieldCheck,summary:"Manage consent, deletion and access records",tabs:["Consent requests","Access log"]}
]
