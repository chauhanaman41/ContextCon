import pytest
from fastapi import HTTPException

from src.domain.workspace import RIGHTS
from src.services.quiet import Question, answer, context, render_turn
from src.services.workspace import view, validate_copy
from tests.unit.test_workspace import workspace, change, POLICY


@pytest.mark.parametrize("role", sorted(RIGHTS))
def test_scoped_timeline_and_tools(role):
    state=workspace()
    change(state,"policy",policy=POLICY)
    change(state,"hold",account="AC101")
    data=view(state,role)
    account,tools,payload=context(data,Question(role=role,question="Show history AC101 person@example.invalid"),[])
    assert account=="AC101"
    assert "AC101" not in str(payload) and "person" not in str(payload)
    assert set(tools)&{"protect","hold","plan","optout","resolve","release"} <= RIGHTS[role]
    text,suggestion=answer(data,role,"history",account)
    assert suggestion is None
    assert ("ticket:" in text)==(role=="support")
    assert ("consent:" in text)==(role=="privacy")
    assert ("owner:" in text)==(role=="sales")
    change(state,"delete",account="AC101")
    assert "AC101" not in view(state,role)["history"]
    with pytest.raises(HTTPException):
        context(view(state,role),Question(role=role,question="History",account="AC101"),[])


@pytest.mark.parametrize("bad",["50% off","{{other}}","free trial","Visit https://example.com","guaranteed","SSO"])
def test_generated_copy_safety(bad):
    draft={"choice":"0","messages":["Hello {{first_name}}, welcome back.","Hi {{first_name}}, "+bad]}
    with pytest.raises(ValueError):
        validate_copy(draft,POLICY)


def test_approved_copy_format():
    draft={"choice":"0","messages":["Hello {{first_name}}, welcome back.","Hi {{first_name}}, ready to start?"]}
    assert validate_copy(draft,POLICY)==draft


@pytest.mark.parametrize("prompt,intent", [
    ("Explain this account","profile"), ("Show account history","history"),
    ("What worked?","lessons"), ("Summarize this audience","summary"), ("Help","help"),
])
def test_read_only_presets(prompt, intent):
    data=view(workspace(),"lifecycle")
    request=Question(role="lifecycle",question=prompt,account="AC101")
    _,tools,_=context(data,request,[{"intent":"plan"}])
    assert tools==[intent]


@pytest.mark.parametrize("role",sorted(RIGHTS))
def test_conversation_respects_role(role):
    state=workspace()
    change(state,"policy",policy=POLICY)
    change(state,"hold",account="AC101")
    data=view(state,role)
    data["revision"]=4
    account,_,payload=context(data,Question(role=role,question="What happened previously? Show history", account="AC101"),
        [{"intent":"profile","revision":4,"summary":"explain account"}])
    assert payload["topics"]==["explain account"]
    assert "AC101" not in str(payload) and "P1" not in str(payload)
    rendered=render_turn(data,role,{"intent":"history","summary":"history"},account)
    assert rendered["table"]
    text=str(rendered["table"]).lower()
    for field,allowed in [("ticket:", "support"), ("consent:", "privacy"), ("owner:", "sales")]:
        if role!=allowed:
            assert field not in text
    with pytest.raises(HTTPException):
        context(data,Question(role=role,question="Explain AC102",account="AC101"),[])


def test_only_eligible_accounts_are_listed():
    data={"rows":[{"account":f"AC{idx}","decision":"Eligible"} for idx in range(25)]+
          [{"account":"excluded","decision":"Support hold"}]}
    result=render_turn(data,"lifecycle",{"intent":"summary","summary":"list eligible accounts"},None)
    assert len(result["table"])==20
    assert all(row["decision"]=="Eligible" for row in result["table"])
    assert "20 of 25" in result["answer"]
