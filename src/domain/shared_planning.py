"""Portable context and deterministic targeting. Account joins stay inside AMP."""
from collections import Counter
from datetime import datetime,timedelta
from src.domain.workspace import interval


def portable_history(rows, history):
    # No CRM key, timestamp, ticket, free text or stable cross-run identifier.
    profiles=[]
    for key,row in rows.items():
        events=history.get(key,[])
        profiles.append(dict(stage=row["stage"],preferred=row["preferred"],
            contacts=min(row["contacts"],10),
            outcomes=[[e["channel"],e["converted"]] for e in events if e["kind"]=="results"][-6:],
            preferences=[e["preferred"] for e in events if e["kind"]=="import" and "preferred" in e][-4:]))
    return sorted(profiles,key=lambda p:(p["stage"],p["preferred"],p["contacts"],p["outcomes"],p["preferences"]))


def signals(profiles):
    return dict(preferences=dict(Counter(p["preferred"] for p in profiles)),
        returning=sum(bool(p["outcomes"]) for p in profiles),
        prior_outcomes=dict(Counter(outcome for p in profiles for _,outcome in p["outcomes"])),
        recent_contacts=sum(p["contacts"] for p in profiles),
        changed_preference=sum(len(set(p["preferences"]))>1 for p in profiles))


def verify_lesson(material,stage,stored):
    if (material.get("stage")!=stage or material.get("winner")!=stored["winner"]
            or not material.get("source") or material["source"]!=stored.get("source",material["source"])
            or len(material.get("copy",[]))!=2 or stored["winner"] not in (0,1)):
        raise ValueError("Lesson source or scope changed.")
    arms=material.get("evidence",[])
    if len(arms)!=2:
        raise ValueError("Incomplete lesson evidence.")
    bounds=[]
    for i,arm in enumerate(arms):
        n,w=arm["n"],arm["wins"]
        if arm["variant"]!=i or n<30 or not 0<=w<=n:
            raise ValueError("Invalid support for approved lesson.")
        bounds.append(interval(w,n))
    winner=stored["winner"]
    if bounds[winner][0]<=bounds[1-winner][1]:
        raise ValueError("The recorded evidence does not support this preference.")


def priority(proposed,verified):
    # Use the strongest conservative separation, with a stable stage tie break.
    def strength(stage):
        m=verified[stage]
        def bounds(i):
            arm=m["evidence"][i]
            return interval(arm["wins"],arm["n"])
        return bounds(m["winner"])[0]-bounds(1-m["winner"])[1]
    return max(sorted(verified),key=strength,default=proposed)


def target(lesson,stage,history,now):
    if not lesson:
        return True
    prior=next((e for e in reversed(history) if e["kind"]=="results" and e["stage"]==stage),None)
    return not (prior and prior["converted"]=="no"
        and prior["message"]==lesson["copy"][lesson["winner"]]
        and datetime.fromisoformat(prior["at"])>now-timedelta(days=7))
