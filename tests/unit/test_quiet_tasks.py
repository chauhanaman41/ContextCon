import pytest
from fastapi import HTTPException
from src.domain.workspace import RIGHTS
from src.services.quiet import Question, context, render_turn
from src.services.quiet_tools import classify, proposal
from src.services.workspace import view
from tests.unit.test_workspace import workspace, change

REQUESTS = {
    "hold":"Place a support hold", "resolve":"Resolve this hold",
    "protect":"Protect this account", "release":"Release this account",
    "optout":"Opt out this account", "delete":"Delete AC101",
    "policy":"Set contact limit to 3", "import":"Import CRM snapshot",
    "approve":"Approve plan", "plan":"Draft a campaign", "export":"Export plan",
    "withdraw":"Withdraw plan", "accept":"Approve lesson", "reject":"Reject lesson",
    "results":"Upload outcomes",
}


@pytest.mark.parametrize("role",RIGHTS)
def test_requests(role):
    assert set(REQUESTS)==set.union(*RIGHTS.values())
    for action,text in REQUESTS.items():
        intent,_=classify("Please "+text,role,"AC101")
        assert intent==("task_"+action if action in RIGHTS[role] else "denied")


def test_ambiguity():
    for text in ["Do not delete", "Delete AC101 and opt out AC102","Delete all accounts","How do I delete an account?"]:
        assert not str(classify(text,"privacy","AC101")[0]).startswith("task_")
    with pytest.raises(HTTPException):
        context(view(workspace(),"privacy"),Question(role="privacy",question="Explain AC9999",account="AC101"),[])
    assert classify("Change contact limit to 4","operations",None)[1]["cap"]==4
    intent,spec=classify("Approve activation variant 2","lifecycle",None)
    assert intent=="task_accept"
    data={"evidence":{"activation":{"status":"pending","winner":0}}}
    assert proposal(data,"lifecycle","accept",None,spec)[1] is None


def test_source():
    state=workspace()
    change(state,"hold",account="AC101")
    for role,question in [("support","List urgent tickets"),("operations","What columns are required in my CRM CSV?")]:
        data=view(state,role)
        intent,spec=classify(question,role,None)
        result=render_turn(data,role,{"intent":intent,"spec":spec,"summary":""},None)
        assert result["source"] and result["table"] and not result["suggestion"]
        if role=="support":
            assert {"account":"AC101","ticket":"P1"} in result["table"]
            assert all(set(r)=={"account","ticket"} for r in result["table"])
        else:
            assert result["table"][0]["Column"]=="account"


def test_followup_filters_expire_and_do_not_execute_commands():
    from src.services.quiet_tools import query_route
    prev=[{"intent":"summary","revision":3,"spec":{"filter":"eligible","stage":"activation"}}]
    intent,spec=query_route("Of those, how many prefer email?","lifecycle",None,prev,3)
    assert intent=="summary" and spec=={"filter":"eligible","stage":"activation","channel":"email"}
    assert "stage" not in query_route("Of those, how many prefer email?","lifecycle",None,prev,4)[1]
    assert classify("delete my history","privacy","AC101")[0]=="clarify"
    assert classify("Who owns this account?","sales","AC101")[0]=="profile"
    assert classify("List resolved tickets","support",None)[1]["exact"]=="resolved"


def test_learning_generalizes_only_unambiguous_permitted_sources():
    from src.services.quiet_tools import learned_source
    turn={"ref":"abc","intent":"history","summary":"show ticket history","helpful":True,"query_key":"old"}
    words=["ticket","timeline"]
    def route(items,ref="abc",options=("history","profile")):
        return learned_source(items,options,ref,"new",words)
    assert route([turn])==turn
    assert route([turn],"def") is None
    assert route([turn],options=("profile",)) is None
    assert route([turn,dict(turn,intent="profile")]) is None
    assert route([turn,dict(turn,helpful=False)]) is None
    assert route([dict(turn,intent="task_delete")],options=("task_delete",)) is None
