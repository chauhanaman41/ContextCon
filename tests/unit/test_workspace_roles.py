"""Pure role and state transitions. No simulated remote acknowledgements."""
import pytest
from src.domain.workspace import RIGHTS, FIELDS, guard
from src.services.workspace import view
from tests.unit.test_workspace import workspace, change, SAMPLE, POLICY


@pytest.mark.parametrize("role",sorted(RIGHTS))
def test_workspace_fields(role):
    state=workspace()
    data=view(state,role)
    fields=set(FIELDS[role])
    if role in ("operations","lifecycle"):
        fields.add("decision")
    assert all(set(r)==fields for r in data["rows"])
    assert ("plan" in data)==(role=="lifecycle")
    assert ("policy" in data)==(role in ("operations","lifecycle"))


def test_cross_role_guards_and_approval():
    state=workspace()
    change(state,"policy",policy=POLICY)
    for action,key,expected in [
        ("hold","AC101","Support hold"),("resolve","AC101","Eligible"),
        ("protect","AC102","Protected account"),("release","AC102","Eligible"),
        ("optout","AC107","Opted out")]:
        change(state,action,account=key)
        assert guard(state["contacts"][key],POLICY)==expected
    state.update(status="draft",plan={"AC101":{},"AC102":{}})
    change(state,"approve")
    change(state,"export")
    change(state,"delete",account="AC102")
    with pytest.raises(ValueError):
        change(state,"export")
    with pytest.raises(ValueError):
        change(state,"import",csv=SAMPLE)


def test_stale_and_partial_imports():
    state=workspace()
    change(state,"import",csv="\n".join(SAMPLE.splitlines()[:2]))
    assert len([r for r in view(state,"lifecycle")["rows"] if r["decision"]=="Eligible"])==1
    state["snapshot"]="2020-01-01T00:00:00+00:00"
    state.update(status="approved",plan={"AC101":{}})
    with pytest.raises(ValueError,match="Refresh"):
        change(state,"export")
