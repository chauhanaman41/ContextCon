from datetime import datetime, timedelta, timezone
from src.services.operations import costs, live_turns, meter_scope


def test_window():
    now=datetime.now(timezone.utc)
    rows=[{"at":(now-timedelta(days=n)).isoformat()} for n in [30,29,0,-1]]
    assert live_turns(rows+[{},{"at":"bad"}],now)==rows[1:3]
    assert len(live_turns([rows[2]]*55,now))==40
    assert meter_scope("one")!=meter_scope("two")


def test_estimate_and_unknown_costs():
    missing=dict(calls=1,missing=1,model=None,inputs=0,outputs=0)
    other=dict(calls=1,missing=0,model="different",inputs=2,outputs=1)
    assert costs([missing,other])["estimate_usd"] is None
    report=costs([missing,other,dict(calls=2,missing=0,model="gemini-3.5-flash-lite",
                                    inputs=1_000_000,outputs=1_000_000)])
    assert report==dict(calls=4,missing=1,unpriced=1,tokens=2000003,estimate_usd="2.800000")


def test_paired_bootstrap_requires_predeclared_seeds():
    import pytest
    from scripts.publish_paired import summarize
    with pytest.raises(ValueError):
        summarize([{"seed":101}])
    with pytest.raises(ValueError):
        summarize([{"seed":101}]*20)


def test_chat_scope_separates_roles_users_and_workspaces():
    from src.services.operations import chat_scope
    start=["pack","workspace","actor","support"]
    for position in range(4):
        other=start.copy()
        other[position]="different"
        assert chat_scope(*start)!=chat_scope(*other)
