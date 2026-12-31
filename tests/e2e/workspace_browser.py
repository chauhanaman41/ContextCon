"""Read-only browser regression for a seeded, isolated CRM integration instance."""
from playwright.sync_api import sync_playwright,expect

CASES = {
    "Campaigns":["Campaign plan","Audience","Lessons","Decision trail"],
    "Policy & imports":["Contact policy","CRM import","Contact activity"],
    "Support holds":["Support holds","All accounts"],
    "Account protection":["Account protection","All accounts"],
    "Privacy & consent":["Consent requests","Access log"],
}


def main():
    with sync_playwright() as p:
        browser=p.chromium.launch(channel="chrome",headless=True)
        for role,tabs in CASES.items():
            page=browser.new_page()
            errors=[]
            page.on("pageerror",lambda err:errors.append(type(err).__name__))
            area = dict(zip(CASES, ["lifecycle","operations","support","sales","privacy"]))[role]
            with page.expect_response(lambda r: "/api/proxy/workspace?role=" in r.url, timeout=75000) as loaded:
                page.goto("http://localhost:3000/tool?role="+area)
            expect(page.locator(".railRoleBtn.active")).to_have_text(role)
            assert loaded.value.status == 200
            data = loaded.value.json()
            assert data["revision"] == 15 and len(data["rows"]) == 87
            if role == "Campaigns":
                plan = data["plan"]
                assert len(plan) == 83 and data["status"] == "draft"
                assert not {"AC103", "AC105", "AC106", "AC107", "AC108"}.intersection(plan)
                activation = [p["variant"] for p in plan.values() if p["stage"] == "activation"]
                assert activation == [0] * 81 and data["lessons"]["activation"] == 0
                assert any(t.get("lesson") and t["agent"] == "copy" for t in data["trace"])
            else:
                assert "plan" not in data and "trace" not in data
            expect(page.locator(".stats")).to_be_visible(timeout=45000)
            expect(page.locator(".stats b").first).to_have_text("87")
            expect(page.get_by_role("heading",level=1)).to_have_text(tabs[0])
            expect(page.locator(".rail nav button")).to_have_text(tabs)
            for width in (1280,390):
                page.set_viewport_size({"width":width,"height":860})
                for tab in tabs:
                    page.locator(".rail nav").get_by_text(tab,exact=True).click()
                    expect(page.get_by_role("heading",level=1)).to_have_text(tab)
                    assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"),(role,tab,width)
            assert not errors,errors
            print(role,"passed",flush=True)
            page.close()
        browser.close()


if __name__=="__main__":
    main()
