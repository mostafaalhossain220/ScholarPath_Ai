"""UI tests for Ayesha's screens: research fit, Alerts nav link, opportunity filters/cards and tracker."""
from tests.conftest import register_and_login
from tests.test_dashboard_and_evidence import save_profile, set_opportunity


def test_detail_page_shows_research_fit_for_phd(client):
    register_and_login(client)
    save_profile(client, research_interests="neural machine translation", skills="Python")
    set_opportunity(client, 1, description="Research on neural machine translation using Python.")
    html = client.get("/opportunities/1").get_data(as_text=True)
    assert "PhD research fit" in html
    assert "translation" in html
    assert "python" in html


def test_detail_page_hides_research_fit_for_masters(client):
    register_and_login(client)
    save_profile(client)
    set_opportunity(client, 2, degree_level="masters", description="A taught master's programme.")
    html = client.get("/opportunities/2").get_data(as_text=True)
    assert "PhD research fit" not in html


def test_detail_page_asks_for_interests_when_missing(client):
    register_and_login(client)
    save_profile(client, research_interests="")
    set_opportunity(client, 1, description="Research on robotics.")
    html = client.get("/opportunities/1").get_data(as_text=True)
    assert "PhD research fit" in html
    assert "Add research interests" in html


def test_navbar_links_to_email_alerts_when_logged_in(client):
    register_and_login(client)
    html = client.get("/").get_data(as_text=True)
    assert 'href="/alerts/"' in html


def test_navbar_hides_alerts_when_logged_out(client):
    html = client.get("/opportunities/").get_data(as_text=True)
    assert 'href="/alerts/"' not in html


# ---------- Find opportunities: funding filter and source info ----------

def test_funding_filter_fully_funded(client):
    set_opportunity(client, 1, funding="Fully funded: tuition and stipend")
    set_opportunity(client, 2, funding="Not a full scholarship")
    html = client.get("/opportunities/?funding=full").get_data(as_text=True)
    assert "Sample PhD A" in html
    assert "Sample Masters B" not in html


def test_funding_filter_listed(client):
    set_opportunity(client, 1, funding="Partial support")
    html = client.get("/opportunities/?funding=listed").get_data(as_text=True)
    assert "Sample PhD A" in html
    assert "Sample Masters B" not in html


def test_cards_show_source_and_last_checked(client):
    set_opportunity(client, 1, last_checked="2026-11-01")
    html = client.get("/opportunities/").get_data(as_text=True)
    assert "example.com" in html
    assert "Checked 2026-11-01" in html


# ---------- Tracker: last checked and detected changes ----------

def _add_change(client, opportunity_id):
    from app.db import get_db
    with client.application.app_context():
        db = get_db()
        db.execute("INSERT INTO source_checks (opportunity_id, outcome, checked_at) VALUES (?, 'changed', '2026-11-20 08:00')",
                   (opportunity_id,))
        db.execute("INSERT INTO source_changes (opportunity_id, detected_at, change_type, summary) "
                   "VALUES (?, '2026-11-20 08:00', 'deadline', 'Deadline moved')", (opportunity_id,))
        db.commit()


def test_tracker_shows_last_check_and_changes(client):
    from tests.conftest import token
    register_and_login(client)
    client.post("/saved/add/1", data={"csrf_token": token(client, "/opportunities/1")})
    _add_change(client, 1)
    html = client.get("/saved/").get_data(as_text=True)
    assert "2026-11-20 08:00 UTC (automatic)" in html
    assert "1 change detected" in html


def test_tracker_without_checks_shows_unknown(client):
    from tests.conftest import token
    register_and_login(client)
    client.post("/saved/add/2", data={"csrf_token": token(client, "/opportunities/2")})
    html = client.get("/saved/").get_data(as_text=True)
    assert "Last checked:" in html
    assert "change detected" not in html
