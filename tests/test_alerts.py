import smtplib
import socketserver
import threading
from datetime import datetime, timedelta, timezone
from email import message_from_bytes

import pytest
from click.testing import CliRunner

from app.db import get_db
from app.services import alerts
from app.services.alerts import MailError
from conftest import register_and_login, token

T0 = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
STAMP = "2026-11-29 10:00:00"


@pytest.fixture
def db(client):
    with client.application.app_context():
        yield get_db()


@pytest.fixture
def user(client, db):
    """A registered student (id 1) who saved opportunity 1."""
    register_and_login(client)
    db.execute("INSERT INTO saved_opportunities (user_id, opportunity_id, status) VALUES (1, 1, 'saved')")
    db.commit()
    return db.execute("SELECT * FROM users WHERE id = 1").fetchone()


def add_change(db, opp_id=1, kind="deadline", when="2026-11-29 11:00:00", review=0):
    cursor = db.execute(
        "INSERT INTO source_changes (opportunity_id, detected_at, change_type, old_text, new_text, summary, needs_review) "
        "VALUES (?, ?, ?, 'Deadline 1 Dec 2026', 'Deadline 15 Jan 2027', 'Deadline changed', ?)",
        (opp_id, when, kind, review))
    db.commit()
    return cursor.lastrowid


class Outbox:
    def __init__(self, fail=False):
        self.messages, self.fail = [], fail

    def __call__(self, message):
        if self.fail:
            raise MailError("Could not connect to the mail server.")
        self.messages.append(message)


def turn_on(db, **kw):
    args = dict(enabled=True, notify_changes=True, notify_new_matches=False,
                change_types=["deadline", "eligibility", "funding", "status"], now=T0)
    args.update(kw)
    alerts.save_preferences(db, 1, **args)


# ---------------------------------------------------------------- sending rules

def test_nothing_is_sent_while_alerts_are_off(db, user):
    add_change(db)
    box = Outbox()
    assert alerts.send_pending_alerts(db, mailer=box, now=T0)["emails_sent"] == 0
    assert box.messages == []


def test_change_alert_is_sent_once_with_details(db, user):
    turn_on(db)
    change_id = add_change(db)
    box = Outbox()
    summary = alerts.send_pending_alerts(db, mailer=box, now=T0)
    assert summary["emails_sent"] == 1 and summary["items_sent"] == 1
    body = box.messages[0].get_content()
    assert "Sample PhD A" in body and "15 Jan 2027" in body and "official page" in body.lower()
    assert box.messages[0]["To"] == "rafi@example.com"
    assert db.execute("SELECT notified FROM source_changes WHERE id = ?", (change_id,)).fetchone()[0] == 1
    # second run: no duplicate
    assert alerts.send_pending_alerts(db, mailer=box, now=T0)["emails_sent"] == 0
    assert len(box.messages) == 1


def test_changes_older_than_opt_in_are_not_emailed(db, user):
    add_change(db, when="2026-11-01 00:00:00")
    turn_on(db)
    assert alerts.send_pending_alerts(db, mailer=Outbox(), now=T0)["emails_sent"] == 0


def test_only_saved_and_chosen_types_are_emailed(db, user):
    turn_on(db, change_types=["deadline"])
    add_change(db, opp_id=2)                 # not saved by the student
    add_change(db, kind="funding")           # type not chosen
    assert alerts.send_pending_alerts(db, mailer=Outbox(), now=T0)["emails_sent"] == 0
    db.execute("UPDATE saved_opportunities SET status = 'dropped'")
    add_change(db)
    db.commit()
    assert alerts.send_pending_alerts(db, mailer=Outbox(), now=T0)["emails_sent"] == 0


def test_several_changes_go_in_one_digest(db, user):
    turn_on(db)
    add_change(db)
    add_change(db, kind="eligibility", review=1)
    box = Outbox()
    alerts.send_pending_alerts(db, mailer=box, now=T0)
    assert len(box.messages) == 1 and "2 updates" in box.messages[0]["Subject"]
    assert "could not classify" in box.messages[0].get_content()


def test_failed_send_is_logged_and_retried_without_duplicates(db, user):
    turn_on(db)
    cid = add_change(db)
    summary = alerts.send_pending_alerts(db, mailer=Outbox(fail=True), now=T0)
    assert summary["failed"] == 1 and summary["emails_sent"] == 0
    row = db.execute("SELECT status, detail FROM alert_log WHERE ref_id = ?", (cid,)).fetchone()
    assert row["status"] == "failed" and "mail server" in row["detail"]
    assert db.execute("SELECT notified FROM source_changes WHERE id = ?", (cid,)).fetchone()[0] == 0

    box = Outbox()
    assert alerts.send_pending_alerts(db, mailer=box, now=T0)["emails_sent"] == 1
    assert db.execute("SELECT COUNT(*) FROM alert_log WHERE ref_id = ?", (cid,)).fetchone()[0] == 1
    assert db.execute("SELECT status FROM alert_log WHERE ref_id = ?", (cid,)).fetchone()[0] == "sent"


def test_dry_run_sends_and_records_nothing(db, user):
    turn_on(db)
    add_change(db)
    box = Outbox()
    summary = alerts.send_pending_alerts(db, mailer=box, now=T0, dry_run=True)
    assert summary["users"] == 1 and box.messages == []
    assert db.execute("SELECT COUNT(*) FROM alert_log").fetchone()[0] == 0


def test_header_injection_in_name_is_neutralised(client, db):
    register_and_login(client, name="Rafi\r\nBcc: evil@example.com")
    turn_on(db)
    db.execute("INSERT INTO saved_opportunities (user_id, opportunity_id) VALUES (1, 1)")
    add_change(db)
    box = Outbox()
    alerts.send_pending_alerts(db, mailer=box, now=T0)
    assert box.messages[0]["Bcc"] is None


# ---------------------------------------------------------------- new matches

def test_new_matching_opportunities_only_after_opt_in(db, user):
    db.execute("INSERT INTO profiles (user_id, target_degree, field, research_interests) "
               "VALUES (1, 'phd', 'Computer Science', 'machine learning; medical imaging')")
    db.commit()
    turn_on(db, notify_changes=False, notify_new_matches=True)
    db.execute("INSERT INTO opportunities (title, provider, type, degree_level, field, source_url, description) "
               "VALUES ('Machine Learning PhD', 'Uni X', 'phd', 'phd', 'Computer Science', 'https://x.example', "
               "'Research in machine learning for medical imaging')")
    db.execute("INSERT INTO opportunities (title, provider, type, degree_level, field, source_url, description) "
               "VALUES ('Art History PhD', 'Uni Y', 'phd', 'phd', 'Art', 'https://y.example', 'Paintings')")
    db.execute("INSERT INTO opportunities (title, provider, type, degree_level, field, source_url, description) "
               "VALUES ('ML Masters', 'Uni Z', 'masters', 'masters', 'Computer Science', 'https://z.example', "
               "'machine learning')")
    db.commit()
    box = Outbox()
    alerts.send_pending_alerts(db, mailer=box, now=T0)
    body = box.messages[0].get_content()
    assert "Machine Learning PhD" in body and "Art History" not in body and "ML Masters" not in body
    assert alerts.send_pending_alerts(db, mailer=box, now=T0)["emails_sent"] == 0


def test_existing_opportunities_are_not_new_matches(db, user):
    db.execute("INSERT INTO profiles (user_id, target_degree, research_interests) VALUES (1, 'phd', 'sample')")
    db.commit()
    turn_on(db, notify_changes=False, notify_new_matches=True)
    assert alerts.send_pending_alerts(db, mailer=Outbox(), now=T0)["emails_sent"] == 0


# ---------------------------------------------------------------- settings page

def test_settings_page_requires_login(client):
    assert client.get("/alerts/").status_code == 302


def test_settings_can_be_saved_and_alerts_default_off(client):
    register_and_login(client)
    page = client.get("/alerts/").get_data(as_text=True)
    assert "Get an email when something changes" in page and 'name="enabled" value="1" checked' not in page
    client.post("/alerts/", data={"csrf_token": token(client, "/alerts/"), "enabled": "1",
                                  "notify_changes": "1", "change_types": ["deadline", "bogus"]})
    with client.application.app_context():
        prefs = alerts.get_preferences(get_db(), 1)
    assert prefs["enabled"] == 1 and prefs["change_types"] == "deadline" and prefs["enabled_at"]


def test_settings_post_needs_csrf_token(client):
    register_and_login(client)
    assert client.post("/alerts/", data={"enabled": "1"}).status_code == 400


def test_test_email_route_and_rate_limit(client, monkeypatch):
    register_and_login(client)
    sent = Outbox()
    monkeypatch.setattr(alerts, "smtp_send", sent)
    monkeypatch.setenv("SMTP_HOST", "mail.example")
    tok = token(client, "/alerts/")
    client.post("/alerts/test", data={"csrf_token": tok})
    page = client.post("/alerts/test", data={"csrf_token": tok}, follow_redirects=True).get_data(as_text=True)
    assert len(sent.messages) == 1 and "Please wait" in page


def test_test_email_without_smtp_shows_friendly_message(client, monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    register_and_login(client)
    page = client.post("/alerts/test", data={"csrf_token": token(client, "/alerts/")},
                       follow_redirects=True).get_data(as_text=True)
    assert "not set up" in page


def test_updates_page_links_to_alert_settings(client):
    register_and_login(client)
    assert "/alerts/" in client.get("/changes/").get_data(as_text=True)


# ---------------------------------------------------------------- full cycle and commands

def test_run_cycle_checks_pages_then_emails(db, user):
    turn_on(db)
    page = ["PhD in Data Science", "The department offers fully funded doctoral positions in data science.",
            "Application deadline: 1 December 2026.", "Applicants must hold a Master's degree.",
            "IELTS overall 6.5 is required.", "A stipend of 2000 EUR per month is paid."]
    pages = {"v": page}
    box = Outbox()
    db.execute("UPDATE opportunities SET source_url = 'https://a.example/1' WHERE id = 1")
    db.execute("UPDATE opportunities SET source_url = 'https://b.example/2' WHERE id = 2")
    db.commit()
    now = T0 + timedelta(minutes=5)
    alerts.run_cycle(db, fetcher=lambda url: pages["v"], mailer=box, delay=0, now=now)
    assert box.messages == []                       # first run = baseline only
    pages["v"] = [l.replace("1 December 2026", "15 January 2027") for l in page]
    mon, sent, note = alerts.run_cycle(db, fetcher=lambda url: pages["v"], mailer=box, delay=0, now=now)
    assert mon["changed"] == 2 and sent["emails_sent"] == 1 and len(box.messages) == 1
    assert "15 January 2027" in box.messages[0].get_content()
    assert "Sample Masters B" not in box.messages[0].get_content()


def test_run_cycle_without_smtp_still_monitors(db, user, monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    mon, sent, note = alerts.run_cycle(db, fetcher=lambda url: ["x " * 40], delay=0)
    assert sent is None and "not set up" in note


def test_send_alerts_command_dry_run(client, db, user):
    turn_on(db)
    add_change(db)
    result = CliRunner().invoke(client.application.cli, ["send-alerts", "--dry-run"])
    assert result.exit_code == 0 and "Dry run: 1 student" in result.output and "Sample PhD A" in result.output


def test_send_alerts_command_without_smtp_explains(client, db, user, monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    result = CliRunner().invoke(client.application.cli, ["send-alerts"])
    assert result.exit_code != 0 and "SMTP" in result.output


# ---------------------------------------------------------------- real SMTP conversation

class _SMTPStub(socketserver.StreamRequestHandler):
    def handle(self):
        w = lambda s: self.wfile.write((s + "\r\n").encode())
        w("220 stub ESMTP")
        data_mode, buf = False, []
        for raw in self.rfile:
            line = raw.decode().rstrip("\r\n")
            if data_mode:
                if line == ".":
                    self.server.messages.append("\n".join(buf).encode())
                    data_mode = False
                    w("250 queued")
                else:
                    buf.append(line)
                continue
            cmd = line.upper()
            if cmd.startswith("EHLO") or cmd.startswith("HELO"):
                w("250 stub")
            elif cmd.startswith("DATA"):
                data_mode, buf = True, []
                w("354 go")
            elif cmd.startswith("QUIT"):
                w("221 bye")
                return
            else:
                w("250 ok")


@pytest.fixture
def smtp_stub(monkeypatch):
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _SMTPStub)
    server.daemon_threads, server.messages = True, []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", str(server.server_address[1]))
    monkeypatch.setenv("SMTP_SECURITY", "none")
    monkeypatch.setenv("SMTP_USER", "")
    monkeypatch.setenv("MAIL_FROM", "alerts@scholarpath.test")
    yield server
    server.shutdown()


def test_real_smtp_delivery(db, user, smtp_stub):
    turn_on(db)
    add_change(db)
    assert alerts.send_pending_alerts(db, now=T0)["emails_sent"] == 1
    received = message_from_bytes(smtp_stub.messages[0])
    assert received["From"] == "alerts@scholarpath.test" and "ScholarPath AI" in received["Subject"]


def test_unreachable_mail_server_gives_friendly_error(db, user, monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", "1")
    monkeypatch.setenv("SMTP_SECURITY", "none")
    turn_on(db)
    add_change(db)
    summary = alerts.send_pending_alerts(db, now=T0)
    assert summary["failed"] == 1
    assert "Could not connect" in db.execute("SELECT detail FROM alert_log").fetchone()[0]
    assert "password" not in db.execute("SELECT detail FROM alert_log").fetchone()[0].lower()
