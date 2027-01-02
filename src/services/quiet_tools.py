"""Server-owned queries and draft commands. No model output selects mutation arguments."""
import re
from collections import Counter
from src.domain.workspace import RIGHTS, Contact, Result

ACTIONS={
    "hold":"Place a P1 support hold", "resolve":"Resolve the support hold",
    "protect":"Protect the account for sales","release":"Release the protected account",
    "optout":"Opt the account out of marketing","delete":"Delete the account",
    "plan":"Build a campaign draft", "approve":"Approve the current draft",
    "export":"Download the approved plan","withdraw":"Withdraw the plan",
    "results":"Analyze the outcomes CSV","accept":"Approve the recommended lesson",
    "reject":"Reject the proposed lesson","import":"Import a CRM snapshot",
    "policy":"Update the contact policy",
}
ACCOUNT_ACTIONS={"hold","resolve","protect","release","optout","delete"}
STAGES={"onboarding":"activation","activation":"activation","reengagement":"reengagement",
        "winback":"reengagement","expansion":"expansion","post_resolution":"post_resolution"}
VOCAB=set("""how which list who show count many by group stage stages compare channel channels
    email in_app_badge sms_push preferred preference enabled breakdown recent weekly
    eligible excluded blocked pause hold holds open urgent ticket tickets resolved protected
    direct partner sales consent optout opted out missing disabled stale active activity
    draft messages templates message template subject plan campaign snapshot refresh import upload
    csv file download approve withdraw accept promote reject revoke analyze outcomes review
    delete forget update edit set change cap policy blocked phrases lessons result results support
    privacy audit log accessed access rules reason source sources evidence why waiting critical
    limit status contacts team data performance eligible accounts account customer customers""".split())|set(STAGES)

def classify(question,role,account):
    text=re.sub(r"\s+"," ",question.casefold().replace("’","'")).strip()
    text=re.sub(r"\b(?:post[ -]resolution|win[ -]back|in[ -]app(?: badge)?|sms[ /-]push|opt[ -]out)\b",
        lambda m:("post_resolution" if m[0].startswith("post") else "winback" if m[0].startswith("win")
        else "in_app_badge" if m[0].startswith("in") else "sms_push" if m[0].startswith("sms") else "optout"),text)
    words=set(re.findall(r"[a-z_]+",text))
    spec={}
    if re.match(r"^(how (do|can|should|to|does)|what (columns|format|fields|schema)|walk me through|help me|teach me)",text) or words & {"schema","columns"}:
        if words & {"csv","schema","columns","import","upload","outcomes","results"}:
            if role=="operations" and not words&{"outcomes","results"}:return "guide",{"topic":"snapshot"}
            if role=="lifecycle" and not words&{"crm","snapshot"}:return "guide",{"topic":"results"}
            return "denied",{}
        if words&{"stale","refresh","snapshot","fresh"} and role in ("operations","lifecycle"):
            return "guide",{"topic":"freshness"}
        return "guide",{"topic":role}
    requested=[]
    # Require an affirmative imperative. Never treat a question about a rule as a command.
    prefix=re.sub(r"^(?:(?:can|could|would) you |please |i (?:want|need) (?:you )?to )+","",text)
    if not re.search(r"\b(?:not|never|don't|dont|cannot|without|avoid|unless|instead|if|except|ignore)\b",text):
        for pattern,action in [
            (r"(?:delete|forget|erase)","delete"),(r"(?:optout|unsubscribe|opt .* out)","optout"),
            (r"(?:resolve|lift|clear|remove) .*(?:hold|ticket)|resolve","resolve"),
            (r"(?:hold|pause|block)|(?:put|place|add|set) .*hold","hold"),
            (r"(?:protect|reserve)","protect"),(r"(?:release|unprotect)","release"),
            (r"(?:build|generate|draft|create|prepare|start|run|make|plan) .*(?:plan|campaign)|draft|plan","plan"),
            (r"(?:export|download)","export"),(r"(?:approve|accept|promote)","accept" if words&{"lesson","variant","preference"} else "approve"),
            (r"(?:reject|decline)","reject"),(r"(?:withdraw|revoke|discard)","withdraw"),
            (r"(?:analyze|analyse|record|import|load|upload)","results" if words&{"results","outcomes","conversions"} else "import"),
            (r"(?:set|change|edit|update|configure|reduce|increase|limit) .*(?:policy|limit|cap|contacts|channel|channels|messages|rules|phrases|frequency)","policy")
        ]:
            if re.match("(?:"+pattern+r")\b",prefix):
                requested.append(action)
    stages=sorted({STAGES[w] for w in words&STAGES.keys()})
    if len(stages)==1:
        spec["stage"]=stages[0]
    if requested:
        action=requested[0]
        if action not in RIGHTS[role]:
            return "denied",{}
        if len(stages)>1 or len(requested)>1 or re.search(r"\b(and|then|or|all|everyone|except)\b|[;,]",text):
            return "clarify",{}
        if action in ACCOUNT_ACTIONS and words&{"campaign","plan","draft","history","csv","workspace","lessons","lesson","policy","file","team","users","messages","records","snapshot"}:
            return "clarify",{}
        if action=="reject" and words&{"campaign","draft","plan"}:return "clarify",{}
        if action=="withdraw" and not words&{"plan","draft","lesson","preference","variant","campaign"}:return "clarify",{}
        if action=="hold" and words&{"campaign","plan","draft","p2","p3"}:return "clarify",{}
        if action=="plan" and stages:return "clarify",{}
        if action in ACCOUNT_ACTIONS and not account:
            return "select_account",{}
        if action=="policy":
            match=re.search(r"\b(?:to|of|at|limit|cap|maximum)\s+(\d+)\b|\b(\d+)\s+(?:messages|contacts)\b",text)
            if match:
                spec["cap"]=int(match[1] or match[2])
        if action in {"accept","reject"} or action=="withdraw" and words&{"lesson","preference","variant"}:
            spec["lesson"]=True
            variant=re.search(r"variant\s*#?(\d+)",text)
            if variant:spec["variant"]=int(variant[1])
        return "task_"+action,spec
    if words&{"send","dispatch"}:
        return "delivery",{}
    if words&{"audit","accessed","log"}:
        return ("audit" if role=="privacy" else "denied"),{}
    if words&{"snapshot","stale","fresh","refresh"} and role in {"operations","lifecycle"}:
        return "snapshot",{}
    if words&{"copy","templates","template","message","messages","draft"} and role=="lifecycle" and not words&{"policy","limit","results"}:
        return "draft",spec
    if words&{"history","timeline","previously","interactions"} and account:
        return "history",{}
    if words&{"trace","trail","sources"} and role=="lifecycle":
        return "trace",{}
    if words&{"lessons","lesson","worked","conversion","conversions","results","outcomes","performance"} and role=="lifecycle":
        return "lessons",spec
    if words&{"rules","policy","cap","limit","frequency","brand"} and role in {"operations","lifecycle"} and not account:
        return "policy",{}
    if account and words&{"owns","owner","ownership","consent","profile","status","details","why","explain"} and not words&{"accounts","customers","list","count","many"}:
        return "profile",{}
    if words&{"show","list","which","count","many","group","breakdown","compare","who"} and not (account and words&{"profile","account","details","status","history"}) or (not account and stages):
        field={"support":"ticket","sales":"owner","privacy":"consent"}.get(role,"decision")
        if stages and role!="lifecycle":return "denied",{}
        if field=="decision":
            if words&{"optout","opted"}:spec["exact"]="Opted out"
            elif words&{"protected","sales","partner"}:spec["exact"]="Protected account"
            elif words&{"cooldown","deferred"}:spec["exact"]="Repeat cooldown"
            elif words&{"support","ticket","tickets"}:spec["exact"]="Support hold"
            elif words&{"disabled"}:spec["exact"]="Channel disabled"
            elif words&{"excluded","blocked","hold","holds","ineligible"} or "not eligible" in text:spec["filter"]="blocked"
            elif "eligible" in words:spec["filter"]="eligible"
            if words&{"email","sms_push","in_app_badge"}:
                spec["channel"]=sorted(words&{"email","sms_push","in_app_badge"})[0]
            if words&{"channel","channels","preferred","preference"}:spec["group"]="preferred"
            if words&{"stage","segment","stages","segments"} and role=="lifecycle":spec["group"]="stage"
        elif field=="ticket" and "resolved" in words:spec["exact"]="resolved"
        elif field=="ticket" and re.search(r"\bp[123]\b",text):spec["exact"]=re.search(r"\bp[123]\b",text)[0].upper()
        elif field=="ticket" and words&{"hold","holds","critical","urgent","open"}:spec["filter"]="urgent"
        elif field=="owner" and words&{"partner","direct","sales"} and "protected" not in words:spec["exact"]=sorted(words&{"partner","direct","sales"})[0]
        elif field=="owner" and words&{"protected","partner","sales"}:spec["filter"]="owned"
        elif field=="consent" and words&{"out","optout","revoked"}:spec["filter"]="no"
        if words&{"show","list","which","who"}:spec["list"]=True
        return "summary",spec
    if account and words&{"why","status","explain","details","eligible","consent","ownership","ticket","profile","preferred","stage"}:
        return "profile",{}
    return None,{}


def query_route(question,role,account,previous,revision):
    """Carry forward only filters from an explicit, same-revision read follow-up."""
    intent,spec=classify(question,role,account)
    if not previous or previous[-1].get("intent")!="summary" or previous[-1].get("revision")!=revision:
        return intent,spec
    if not re.match(r"(?i)^\s*(?:and|what about|how about|of those|among them|only|list them|show them)\b",question):
        return intent,spec
    if intent not in (None,"summary"):
        return intent,spec
    route,more=classify("count "+question,role,account)
    if route!="summary":return route,more
    prior=dict(previous[-1].get("spec",{}))
    if "exact" in more or "filter" in more:
        if re.match(r"(?i)^\s*(of those|among them|only)\b",question):
            if any(k in prior and k in more and prior[k]!=more[k] for k in ("filter","exact")):
                return "clarify",{}
        else:
            prior.pop("exact",None)
            prior.pop("filter",None)
    if "group" in more or re.search(r"(?i)\b(count|many)\b",question):prior.pop("list",None)
    return route,{**prior,**more}


def proposal(data,role,action,account,spec):
    if action not in RIGHTS[role]:
        return "That action requires a different workspace permission.",None
    label=ACTIONS[action]
    out={"action":action,"account":"","label":label}
    if action in ACCOUNT_ACTIONS:
        if not account or not any(r["account"]==account for r in data["rows"]):
            return "Choose a visible account first.",None
        out["account"]=account
        label+=f" for {account}"
    if spec.get("lesson"):
        allowed=list(data["lessons"]) if action=="withdraw" else [
            k for k,v in data["evidence"].items() if v["status"]=="pending"]
        stage=spec.get("stage") or (allowed[0] if len(allowed)==1 else None)
        if stage not in allowed:
            return ("Specify a stage from "+", ".join(allowed)+"." if allowed else "There are no matching lessons to review."),None
        out["stage"]=stage
        variant=data["lessons"][stage] if action=="withdraw" else data["evidence"][stage]["winner"]
        if "variant" in spec and spec["variant"]!=variant+1:
            return f"The verified {stage} recommendation is variant {variant+1}. Check the evidence first.",None
        label=f"{action.title()} {stage} variant {variant+1}"
    elif action in {"approve","export","results","withdraw","plan"}:
        status=data.get("status")
        if action=="approve" and status!="draft":return "Build a draft before approving it.",None
        if action in {"export","results"} and status!="approved":return "Approve the current draft first.",None
        if action=="withdraw" and not data["plan"]:return "There is no plan to withdraw.",None
        if action=="plan" and (status in ("draft","approved") or not any(r.get("decision")=="Eligible" for r in data["rows"])):
            return "Review the current plan, policy and snapshot before building a new draft.",None
        if action in {"approve","export","results"}:label+=f" ({len(data['plan'])} accounts)"
    if action=="policy":
        out["policy"]={**(data.get("policy") or {"channels":["email"],"passage":"","blocked":[],"cap":2})}
        if "cap" in spec:out["policy"]["cap"]=spec["cap"]
    out["label"]=label
    return label+". Check the details below. Nothing has changed yet.",out


def breakdown(data,role,spec):
    field={"support":"ticket","sales":"owner","privacy":"consent"}.get(role,"decision")
    cond=spec.get("filter")
    def matches(r):
        val=r[field]
        if spec.get("exact") and val!=spec["exact"]:return False
        if spec.get("stage") and r.get("stage")!=spec["stage"]:return False
        if spec.get("channel") and r.get("preferred")!=spec["channel"]:return False
        return {None:True,"blocked":val!="Eligible","eligible":val=="Eligible","urgent":val in ("P1","P2"),
                "owned":val!="direct","no":val=="no"}[cond]
    rows=[r for r in data["rows"] if matches(r)]
    group=spec.get("group",field)
    counts=Counter(r[group] for r in rows)
    filters=[str(spec[k]).replace("_"," ") for k in ("stage","channel","exact","filter") if k in spec]
    text=f"{len(rows)} of {len(data['rows'])} accounts match"+(" ("+", ".join(filters)+")" if filters else "")+"."
    if spec.get("list"):
        return text+f" Showing {min(len(rows),20)} of {len(rows)} matching accounts.",rows[:20]
    return text,[{group.title():key,"Accounts":n} for key,n in counts.most_common()]


def guide(topic):
    if topic in ("snapshot","results"):
        schema=Contact if topic=="snapshot" else Result
        columns=schema.model_json_schema()["properties"]
        return ("Use this CSV header in order. "+", ".join(columns)+". "+
                ("Use opaque references with letters and digits. Supply contacts from the past seven days. Ask me to import a CRM snapshot."
                 if schema==Contact else "Include every approved account exactly once. Ask me to analyze outcomes."),
                [{"Column":key,"Values":", ".join(meta.get("enum",[meta["type"]]))} for key,meta in columns.items()])
    return ({
        "freshness":"Snapshots expire after 24 hours. Recording outcomes also requires a new snapshot before planning again. Ask Operations to refresh the audience.",
        "operations":"Set a weekly cap and enabled channels. Paste an exact approved Meko brand passage. Import the CRM snapshot, then check exclusions. Ask for CSV columns for the required format.",
        "lifecycle":"Check eligibility, build a campaign draft and inspect the messages. Approve before export. Upload observed outcomes, compare the variants and review pending lessons. Refresh the snapshot before planning the next cycle.",
        "support":"List urgent tickets. Select one account and ask to place a support hold or resolve its hold. P1 and P2 prevent marketing. Check the ticket in your support system first.",
        "sales":"List protected accounts, then select an account. Ask to protect it or release it. Check the owner before confirming a change.",
        "privacy":"List opted out accounts or inspect the access log. Select one reference for an opt-out or deletion. Deletion requires typing the reference again. Check retention separately for external stores."
    }[topic],[])


READ_SOURCES=frozenset({"summary","profile","history","lessons","results","trace","policy","draft","snapshot","audit","guide"})


def topic_signature(words):
    """Match equivalent topic sets, never message text, suggestions or account values."""
    aliases={"customers":"accounts","customer":"account","timeline":"history",
             "interactions":"history","activity":"history","urgent":"critical",
             "blocked":"excluded","channels":"channel","segments":"segment",
             "limits":"limit","rules":"policy","lessons":"lesson","tickets":"ticket"}
    terms={aliases.get(w,w) for w in words if w not in {"tell","about","show","list","those","again","them","please"}}
    return sorted(terms) if len(terms)>=2 else []


def learned_source(turns,options,ref,query_key,words):
    # Exact matches take precedence. Ambiguous feedback on similar questions abstains.
    available=[t for t in turns if t.get("ref")==ref and "helpful" in t
               and t["intent"] in READ_SOURCES and t["intent"] in options]
    direct=next((t for t in reversed(available) if t.get("query_key")==query_key),None)
    if direct:return direct
    topics=topic_signature(words)
    if not topics:return None
    similar=[t for t in available if topic_signature(t.get("summary","").split())==topics]
    if len({(t["intent"],t["helpful"]) for t in similar})==1:
        return similar[-1]
    return None
