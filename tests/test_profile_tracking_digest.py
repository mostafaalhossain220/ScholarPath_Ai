from datetime import timedelta

from app.db import add_missing_columns, get_db
from app.services import alerts
from conftest import register_and_login, token
from test_alerts import T0, Outbox, add_change, db, turn_on, user  # noqa: F401


def test_profile_saves_degree_graduation_and_language_status(client, db):
    register_and_login(client)
    data = {"current_degree": "bachelors", "graduation_status": "final_year",
            "language_test_status": "scheduled", "csrf_token": token(client, "/profile/")}
    assert client.post("/profile/", data=data).status_code == 302
    row = db.execute("SELECT * FROM profiles WHERE user_id = 1").fetchone()
    assert (row["current_degree"], row["graduation_status"], row["language_test_status"]) == (
        "bachelors", "final_year", "scheduled")

    data["graduation_status"] = "nonsense"
    assert "Choose one of the listed options" in client.post("/profile/", data=data).get_data(as_text=True)


def test_tracking_off_stops_alerts_and_on_starts_from_now(client, db, user):
    turn_on(db)
    csrf = token(client, "/saved/")
    client.post("/saved/1/tracking", data={"tracking": "0", "csrf_token": csrf})
    assert "Tracking off" in client.get("/saved/").get_data(as_text=True)

    add_change(db, when="2026-11-29 11:00:00")
    outbox = Outbox()
    alerts.send_pending_alerts(db, mailer=outbox)
    assert outbox.messages == []

    client.post("/saved/1/tracking", data={"tracking": "1", "csrf_token": csrf})
    alerts.send_pending_alerts(db, mailer=outbox)
    assert outbox.messages == []          # the change made while off stays unsent

    add_change(db, when="2099-01-01 00:00:00")
    alerts.send_pending_alerts(db, mailer=outbox)
    assert len(outbox.messages) == 1


def test_tracking_cannot_be_changed_by_another_student(client, db, user):
    client.post("/auth/logout", data={"csrf_token": token(client, "/profile/")})
    register_and_login(client, email="other@example.com")
    csrf = token(client, "/profile/")
    assert client.post("/saved/1/tracking", data={"tracking": "0", "csrf_token": csrf}).status_code == 404


def test_weekly_digest_waits_seven_days(db, user):
    turn_on(db, frequency="weekly")
    outbox = Outbox()
    add_change(db)
    alerts.send_pending_alerts(db, mailer=outbox, now=T0)
    add_change(db, when="2026-11-30 11:00:00")
    alerts.send_pending_alerts(db, mailer=outbox, now=T0 + timedelta(days=6))
    assert len(outbox.messages) == 1
    alerts.send_pending_alerts(db, mailer=outbox, now=T0 + timedelta(days=7))
    assert len(outbox.messages) == 2


def test_missing_columns_are_added_without_losing_data(db, user):
    db.execute("ALTER TABLE saved_opportunities DROP COLUMN tracking")
    add_missing_columns(db)
    add_missing_columns(db)               # safe to run twice
    assert db.execute("SELECT tracking FROM saved_opportunities").fetchone()[0] == 1
