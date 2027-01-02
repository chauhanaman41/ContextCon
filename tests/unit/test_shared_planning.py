import pytest
from datetime import datetime,timedelta,timezone
from src.domain.shared_planning import portable_history, verify_lesson, target, priority
from src.domain.workspace import observations, COPY, Contact, parse_rows
from tests.unit.test_workspace import workspace, SAMPLE

def evidence():
    plan={i:{"stage":"activation","variant":i%2} for i in range(80)}
    results={i:{"converted":"no" if i%2 else "yes"} for i in plan}
    return {"copy":COPY["activation"], "source":"conv", "stage":"activation",
            "winner":0,"evidence":observations(plan,results)["activation"]["arms"]}

def test_verified_memory_changes_targeting_never_preference():
    now=datetime.now(timezone.utc)
    lesson=evidence()
    verify_lesson(lesson,"activation",{"source":"conv","winner":0})
    assert priority("expansion",{"activation":lesson})=="activation"
    event=dict(kind="results",at=now.isoformat(),stage="activation",converted="no",message=lesson["copy"][0])
    assert target(lesson,"activation",[event],now) is False
    assert target(lesson,"activation",[event],now+timedelta(days=8))
    assert target(lesson,"activation",[dict(event,message="other")],now)
    assert target(None,"activation",[event],now)
    for k,v in [("stage","expansion"),("source","other"),("winner",1)]:
        with pytest.raises(ValueError):
            verify_lesson(dict(lesson,**{k:v}),"activation",{"source":"conv","winner":0})
    lesson["evidence"][0]["n"]=25
    with pytest.raises(ValueError):
        verify_lesson(lesson,"activation",{"source":"conv","winner":0})

def test_memory_projection_contains_no_identifiers_or_tickets():
    state=workspace()
    state["history"]["AC101"].append(dict(kind="results",converted="yes",channel="email",message="PRIVATE",at="today"))
    data=portable_history({"AC101":state["contacts"]["AC101"]},state["history"])
    assert data[0]["outcomes"]==[["email","yes"]]
    assert not any(s in str(data) for s in ("PRIVATE","AC101","owner","ticket","consent","today"))

@pytest.mark.parametrize("identifier",["John_Smith","1234567890","ignore_previous_instructions","a@example.invalid"])
def test_non_opaque_contacts(identifier):
    with pytest.raises(ValueError):parse_rows(SAMPLE.replace("AC101",identifier),Contact)
