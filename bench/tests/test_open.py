import asyncio
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from inforce import open as open_page
from inforce.serve import app

HELD = "Equality Act 2010, section 124"


@pytest.fixture
def site(monkeypatch):
    async def section(search, ref, date):
        return {"opened": ref, "on": date}

    async def act(search, name):
        return {"act": {"name": name}} if name == "Finance Act 2026" else None

    monkeypatch.setenv("SITE_KEY", "right")
    monkeypatch.setattr(open_page, "section", section)
    monkeypatch.setattr(open_page, "act", act)
    app.state.library = SimpleNamespace(graph=SimpleNamespace(corpus=SimpleNamespace(by_ref={HELD: None})))
    app.state.reads = asyncio.Semaphore(4)
    client = TestClient(app)
    return lambda key="right", **wanted: client.get("/api/open", params=wanted, headers={"x-site-key": key})


def test_only_the_website_can_open_a_section(site):
    assert site(key="wrong", section=HELD).status_code == 403
    assert site(section=HELD).status_code == 200


def test_a_section_opens_on_the_date_asked(site):
    assert site(section=HELD, on="2012-06-01").json() == {"opened": HELD, "on": "2012-06-01"}
    assert site(section=HELD).json()["on"] is None


def test_a_date_that_does_not_exist_is_refused(site):
    assert site(section=HELD, on="2012-13-01").status_code == 400
    assert site(section=HELD, on="yesterday").status_code == 400


def test_an_act_is_not_said_to_change_its_own_sections(monkeypatch):
    async def changed_by(search, names, plan):
        return [{"ref": "Finance Act 2003, section 28"}, {"ref": "Income Tax (Earnings and Pensions) Act 2003, Schedule 5 paragraph 5"}]

    monkeypatch.setattr(open_page, "changed_by", changed_by)
    rows = asyncio.run(open_page.changes(None, "Finance Act 2003", ["Finance Act 2003"]))
    assert [r["ref"] for r in rows] == ["Income Tax (Earnings and Pensions) Act 2003, Schedule 5 paragraph 5"]


def test_what_is_not_held_is_said_to_be_not_held(site):
    assert site(act="Finance Act 2026").json() == {"act": {"name": "Finance Act 2026"}}
    assert site(act="No Such Act 1999").status_code == 404
    assert site(section="Equality Act 2010, section 999").status_code == 404
    assert site().status_code == 404
