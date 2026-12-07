"""Email alerts (FR-13) and scheduled monitoring.

What it does
------------
* A student can switch on email alerts (opt-in) and choose what to receive:
  - changes found on the official pages of opportunities they saved, and/or
  - new opportunities added after they switched alerts on that match their profile.
* ``send_pending_alerts`` builds ONE digest email per student and sends it by SMTP.
* Duplicate alerts are suppressed: every sent item is written to ``alert_log`` and
  is never sent to the same student twice. Failed sends are logged and retried on
  the next run (the student is not alerted twice, because only successful sends
  count as "sent").
* ``run_cycle`` = check the official pages (source monitoring) + send the alerts.
  It is started by the commands below, by a scheduler (cron / Task Scheduler /
  PythonAnywhere scheduled task) or by ``monitor-loop``.

Commands::

    flask --app run send-alerts [--dry-run] [--user-id N]
    flask --app run monitor-cycle [--saved-only] [--no-email] [--delay S]
    flask --app run monitor-loop --every-minutes 1440

Email settings come from the .env file (see .env.example): SMTP_HOST, SMTP_PORT,
SMTP_SECURITY (starttls | ssl | none), SMTP_USER, SMTP_PASSWORD, MAIL_FROM and
APP_BASE_URL. Passwords are never logged or shown.
"""
import os
import re
import smtplib
import ssl
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import click

from app.services.eligibility import check_eligibility
from app.services.keyword_matcher import keyword_score
from app.services.monitoring import CHANGE_LABELS

ALL_CHANGE_TYPES = ("deadline", "eligibility", "funding", "status", "other")
DEFAULT_CHANGE_TYPES = ("deadline", "eligibility", "funding", "status")
FREQUENCIES = {
    "each_check": "As soon as changes are found (after each check)",
    "weekly": "Weekly digest (at most one email every 7 days)",
}
WEEKLY_INTERVAL = timedelta(days=7)
MAX_ITEMS_PER_EMAIL = 40
SMTP_TIMEOUT_SECONDS = 20
TEST_EMAIL_COOLDOWN_SECONDS = 60
SNIPPET_CHARS = 220


class MailError(Exception):
    """The email could not be sent. The message is safe to show to the student."""


# ---------------------------------------------------------------------------
# 1. Settings and sending
# ---------------------------------------------------------------------------

def mail_settings():
    """Read the SMTP settings from the environment (None if email is not set up)."""
    host = os.environ.get("SMTP_HOST", "").strip()
    if not host:
        return None
    security = os.environ.get("SMTP_SECURITY", "starttls").strip().lower()
    if security not in ("starttls", "ssl", "none"):
        security = "starttls"
    try:
        port = int(os.environ.get("SMTP_PORT", "465" if security == "ssl" else "587"))
    except ValueError:
        port = 587
    user = os.environ.get("SMTP_USER", "").strip()
    return {
        "host": host, "port": port, "security": security, "user": user,
        "password": os.environ.get("SMTP_PASSWORD", ""),
        "sender": os.environ.get("MAIL_FROM", "").strip() or user or "scholarpath@localhost",
    }


def mail_configured():
    return mail_settings() is not None


def app_base_url():
    return os.environ.get("APP_BASE_URL", "http://127.0.0.1:5000").rstrip("/")


def smtp_send(message):
    """Send one EmailMessage with the SMTP settings. Raises MailError."""
    settings = mail_settings()
    if settings is None:
        raise MailError("Email is not set up on this server yet.")
    context = ssl.create_default_context()      # certificates are always checked
    try:
        if settings["security"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"],
                                      timeout=SMTP_TIMEOUT_SECONDS, context=context)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=SMTP_TIMEOUT_SECONDS)
        with server:
            if settings["security"] == "starttls":
                server.starttls(context=context)
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except smtplib.SMTPAuthenticationError:
        raise MailError("The mail server rejected the login (check SMTP_USER and SMTP_PASSWORD).") from None
    except smtplib.SMTPRecipientsRefused:
        raise MailError("The mail server refused the recipient address.") from None
    except smtplib.SMTPException as error:
        raise MailError(f"The mail server reported an error ({error.__class__.__name__}).") from None
    except ssl.SSLError:
        raise MailError("A secure connection to the mail server could not be made.") from None
    except (OSError, TimeoutError):
        raise MailError("Could not connect to the mail server.") from None


# ---------------------------------------------------------------------------
# 2. Which alerts are waiting for a student
# ---------------------------------------------------------------------------

def _now(now):
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d %H:%M:%S")


def _one_line(text, limit=None):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if limit and len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


def parse_change_types(value):
    return [t for t in ALL_CHANGE_TYPES if t in (value or "").split(",")]


def get_preferences(db, user_id):
    row = db.execute("SELECT * FROM alert_preferences WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        return {"user_id": user_id, "enabled": 0, "notify_changes": 1, "notify_new_matches": 0,
                "change_types": ",".join(DEFAULT_CHANGE_TYPES), "enabled_at": None,
                "match_after_id": 0, "last_test_at": None,
                "frequency": "each_check", "last_digest_at": None}
    return dict(row)


def save_preferences(db, user_id, enabled, notify_changes, notify_new_matches, change_types, now=None,
                     frequency=None):
    """Store the student's choices. Switching alerts on starts from *now*, so old
    changes and old opportunities are never emailed as if they were new."""
    old = get_preferences(db, user_id)
    stamp = _now(now)
    change_types = [t for t in ALL_CHANGE_TYPES if t in change_types]
    enabled_at = old["enabled_at"]
    match_after = old["match_after_id"]
    if enabled and not old["enabled"]:
        enabled_at = stamp
    if enabled and notify_new_matches and not (old["enabled"] and old["notify_new_matches"]):
        match_after = db.execute("SELECT COALESCE(MAX(id), 0) FROM opportunities").fetchone()[0]
    if frequency not in FREQUENCIES:
        frequency = old["frequency"]
    db.execute(
        """
        INSERT INTO alert_preferences
            (user_id, enabled, notify_changes, notify_new_matches, change_types,
             enabled_at, match_after_id, updated_at, frequency)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            enabled = excluded.enabled, notify_changes = excluded.notify_changes,
            notify_new_matches = excluded.notify_new_matches, change_types = excluded.change_types,
            enabled_at = excluded.enabled_at, match_after_id = excluded.match_after_id,
            updated_at = excluded.updated_at, frequency = excluded.frequency
        """,
        (user_id, int(bool(enabled)), int(bool(notify_changes)), int(bool(notify_new_matches)),
         ",".join(change_types), enabled_at, match_after, stamp, frequency),
    )
    db.commit()


def digest_due(prefs, now=None):
    """False while a weekly-digest student was emailed less than 7 days ago."""
    if prefs["frequency"] != "weekly" or not prefs["last_digest_at"]:
        return True
    last = datetime.strptime(prefs["last_digest_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return (now or datetime.now(timezone.utc)) - last >= WEEKLY_INTERVAL


def pending_changes(db, prefs):
    """Detected changes on the student's saved opportunities that were not emailed yet."""
    types = parse_change_types(prefs["change_types"])
    if not prefs["notify_changes"] or not types or not prefs["enabled_at"]:
        return []
    marks = ",".join("?" for _ in types)
    return db.execute(
        f"""
        SELECT c.*, o.title, o.provider, o.source_url
        FROM source_changes c
        JOIN opportunities o ON o.id = c.opportunity_id
        JOIN saved_opportunities s ON s.opportunity_id = c.opportunity_id
                                  AND s.user_id = ? AND s.status != 'dropped'
                                  AND s.tracking = 1
                                  AND c.detected_at >= COALESCE(s.tracking_since, '')
        WHERE c.change_type IN ({marks})
          AND c.detected_at >= ?
          AND NOT EXISTS (SELECT 1 FROM alert_log a WHERE a.user_id = ? AND a.kind = 'change'
                          AND a.ref_id = c.id AND a.status = 'sent')
        ORDER BY c.id LIMIT ?
        """,
        (prefs["user_id"], *types, prefs["enabled_at"], prefs["user_id"], MAX_ITEMS_PER_EMAIL),
    ).fetchall()


def pending_matches(db, prefs):
    """New opportunities (added after alerts were switched on) that fit the profile."""
    if not prefs["notify_new_matches"]:
        return []
    profile = db.execute("SELECT * FROM profiles WHERE user_id = ?", (prefs["user_id"],)).fetchone()
    if profile is None:
        return []
    profile = dict(profile)
    rows = db.execute(
        """
        SELECT o.* FROM opportunities o
        WHERE o.id > ?
          AND o.id NOT IN (SELECT opportunity_id FROM saved_opportunities WHERE user_id = ?)
          AND NOT EXISTS (SELECT 1 FROM alert_log a WHERE a.user_id = ? AND a.kind = 'new_match'
                          AND a.ref_id = o.id AND a.status = 'sent')
        ORDER BY o.id
        """,
        (prefs["match_after_id"], prefs["user_id"], prefs["user_id"]),
    ).fetchall()

    student_text = ". ".join(p for p in (profile.get("research_interests"), profile.get("field"),
                                         profile.get("skills")) if p and p.strip())
    matches = []
    for opp in rows:
        if profile.get("target_degree") and opp["degree_level"] != profile["target_degree"]:
            continue
        eligibility = check_eligibility(profile, opp)
        if eligibility["overall"] == "not_satisfied":
            continue
        shared = []
        if student_text:
            opp_text = " ".join(p for p in (opp["title"], opp["field"], opp["description"]) if p)
            score, shared = keyword_score(student_text, opp_text)
            if score <= 0:
                continue
        matches.append({"opportunity": opp, "eligibility": eligibility["overall"], "shared": shared})
        if len(matches) >= MAX_ITEMS_PER_EMAIL:
            break
    return matches


# ---------------------------------------------------------------------------
# 3. Writing the email
# ---------------------------------------------------------------------------

def build_digest(user, changes, matches):
    """Return an EmailMessage (plain text) with all waiting alerts for one student."""
    base = app_base_url()
    parts = []
    if changes:
        parts.append(f"{len(changes)} update{'s' if len(changes) != 1 else ''}")
    if matches:
        parts.append(f"{len(matches)} new match{'es' if len(matches) != 1 else ''}")
    subject = "ScholarPath AI: " + " and ".join(parts)

    lines = [f"Hello {_one_line(user['name'], 80)},", ""]
    if changes:
        lines += ["CHANGES ON YOUR SAVED OPPORTUNITIES", "-" * 36]
        for number, c in enumerate(changes, 1):
            lines.append(f"{number}. {_one_line(c['title'], 150)} ({_one_line(c['provider'], 80)})")
            lines.append(f"   {CHANGE_LABELS.get(c['change_type'], 'Change')} detected on {c['detected_at']} UTC.")
            if c["needs_review"]:
                lines.append("   We could not classify this change. Please read the official page.")
            if c["old_text"]:
                lines.append(f"   Before: {_one_line(c['old_text'], SNIPPET_CHARS)}")
            if c["new_text"]:
                lines.append(f"   After:  {_one_line(c['new_text'], SNIPPET_CHARS)}")
            lines.append(f"   Official page: {_one_line(c['source_url'])}")
            lines.append("")
    if matches:
        lines += ["NEW OPPORTUNITIES THAT MATCH YOUR PROFILE", "-" * 41]
        for number, m in enumerate(matches, 1):
            o = m["opportunity"]
            lines.append(f"{number}. {_one_line(o['title'], 150)} ({_one_line(o['provider'], 80)})")
            where = _one_line(o["country"]) or "country not listed"
            when = _one_line(o["deadline"]) or "no deadline listed"
            lines.append(f"   {where}; deadline: {when}.")
            if m["shared"]:
                lines.append("   Shared keywords: " + ", ".join(m["shared"][:8]) + ".")
            status = {"satisfied": "your profile meets the checked requirements",
                      "needs_verification": "some requirements need to be verified"}.get(
                          m["eligibility"], "check the requirements")
            lines.append(f"   Eligibility check: {status}.")
            lines.append(f"   Details: {base}/opportunities/{o['id']}")
            lines.append(f"   Official page: {_one_line(o['source_url'])}")
            lines.append("")
    lines += [
        "These alerts are produced automatically and can be wrong or incomplete.",
        "Always confirm the details on the official page before you apply.",
        "",
        f"Manage or switch off alerts: {base}/alerts/",
    ]
    settings = mail_settings()
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"] if settings else "scholarpath@localhost"
    message["To"] = _one_line(user["email"])
    message.set_content("\n".join(lines))
    return message


# ---------------------------------------------------------------------------
# 4. Sending and logging
# ---------------------------------------------------------------------------

def _log(db, user_id, kind, ref_id, status, detail, now):
    stamp = _now(now)
    if ref_id is not None:
        cursor = db.execute(
            "UPDATE alert_log SET status = ?, detail = ?, attempted_at = ? "
            "WHERE user_id = ? AND kind = ? AND ref_id = ?",
            (status, detail, stamp, user_id, kind, ref_id))
        if cursor.rowcount:
            return
    db.execute(
        "INSERT INTO alert_log (user_id, kind, ref_id, status, detail, attempted_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, kind, ref_id, status, detail, stamp))


def send_pending_alerts(db, mailer=None, now=None, dry_run=False, only_user=None, progress=None):
    """Send every waiting alert. Returns a summary dict.

    ``mailer`` is a function taking an EmailMessage (default: real SMTP). With
    ``dry_run`` nothing is sent or logged. Raises MailError if no mailer is
    given and email is not set up (unless dry_run).
    """
    if mailer is None and not dry_run and not mail_configured():
        raise MailError("Email is not set up. Add the SMTP_* settings to the .env file.")
    mailer = mailer or smtp_send

    summary = {"users": 0, "emails_sent": 0, "items_sent": 0, "failed": 0, "dry_run": dry_run}
    sql = ("SELECT u.id, u.name, u.email FROM users u JOIN alert_preferences p ON p.user_id = u.id "
           "WHERE p.enabled = 1")
    params = []
    if only_user is not None:
        sql += " AND u.id = ?"
        params.append(only_user)
    for user in db.execute(sql + " ORDER BY u.id", params).fetchall():
        prefs = get_preferences(db, user["id"])
        if not digest_due(prefs, now):
            continue
        changes = pending_changes(db, prefs)
        matches = pending_matches(db, prefs)
        if not changes and not matches:
            continue
        summary["users"] += 1
        message = build_digest(user, changes, matches)
        if dry_run:
            if progress:
                progress(user, message, "dry-run")
            continue
        try:
            mailer(message)
        except MailError as error:
            summary["failed"] += 1
            for c in changes:
                _log(db, user["id"], "change", c["id"], "failed", str(error), now)
            for m in matches:
                _log(db, user["id"], "new_match", m["opportunity"]["id"], "failed", str(error), now)
            db.commit()
            if progress:
                progress(user, message, f"failed: {error}")
            continue
        for c in changes:
            _log(db, user["id"], "change", c["id"], "sent", None, now)
        for m in matches:
            _log(db, user["id"], "new_match", m["opportunity"]["id"], "sent", None, now)
        db.execute("UPDATE alert_preferences SET last_digest_at = ? WHERE user_id = ?",
                   (_now(now), user["id"]))
        summary["emails_sent"] += 1
        summary["items_sent"] += len(changes) + len(matches)
        db.commit()
        if progress:
            progress(user, message, "sent")

    if not dry_run:
        mark_changes_notified(db)
        db.commit()
    return summary


def mark_changes_notified(db):
    """source_changes.notified = 1 once every opted-in student who should hear about the
    change has been emailed (so nobody is still waiting for it)."""
    db.execute(
        """
        UPDATE source_changes SET notified = 1
        WHERE notified = 0 AND EXISTS (
            SELECT 1 FROM alert_log a WHERE a.kind = 'change' AND a.ref_id = source_changes.id
                                        AND a.status = 'sent')
          AND NOT EXISTS (
            SELECT 1 FROM saved_opportunities s
            JOIN alert_preferences p ON p.user_id = s.user_id
            WHERE s.opportunity_id = source_changes.opportunity_id AND s.status != 'dropped'
              AND s.tracking = 1 AND source_changes.detected_at >= COALESCE(s.tracking_since, '')
              AND p.enabled = 1 AND p.notify_changes = 1 AND p.enabled_at <= source_changes.detected_at
              AND instr(',' || p.change_types || ',', ',' || source_changes.change_type || ',') > 0
              AND NOT EXISTS (SELECT 1 FROM alert_log a2 WHERE a2.user_id = s.user_id
                              AND a2.kind = 'change' AND a2.ref_id = source_changes.id
                              AND a2.status = 'sent'))
        """
    )


def send_test_email(db, user, now=None, mailer=None):
    """Send a short test message to the student. Raises MailError with a friendly text."""
    prefs = get_preferences(db, user["id"])
    moment = now or datetime.now(timezone.utc)
    if prefs["last_test_at"]:
        last = datetime.strptime(prefs["last_test_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        wait = TEST_EMAIL_COOLDOWN_SECONDS - (moment - last).total_seconds()
        if wait > 0:
            raise MailError(f"Please wait {int(wait) + 1} seconds before sending another test email.")
    if mailer is None and not mail_configured():
        raise MailError("Email is not set up on this server yet, so no email can be sent.")
    settings = mail_settings()
    message = EmailMessage()
    message["Subject"] = "ScholarPath AI: test email"
    message["From"] = settings["sender"] if settings else "scholarpath@localhost"
    message["To"] = _one_line(user["email"])
    message.set_content(
        f"Hello {_one_line(user['name'], 80)},\n\nThis is a test email from ScholarPath AI. "
        "If you can read it, email alerts can reach you.\n\n"
        f"Manage alerts: {app_base_url()}/alerts/\n")
    try:
        (mailer or smtp_send)(message)
    except MailError as error:
        _log(db, user["id"], "test", None, "failed", str(error), now)
        db.execute("INSERT INTO alert_preferences (user_id, last_test_at) VALUES (?, ?) "
                   "ON CONFLICT(user_id) DO UPDATE SET last_test_at = excluded.last_test_at",
                   (user["id"], _now(now)))
        db.commit()
        raise
    _log(db, user["id"], "test", None, "sent", None, now)
    db.execute("INSERT INTO alert_preferences (user_id, last_test_at) VALUES (?, ?) "
               "ON CONFLICT(user_id) DO UPDATE SET last_test_at = excluded.last_test_at",
               (user["id"], _now(now)))
    db.commit()


def recent_alerts(db, user_id, limit=10):
    return db.execute(
        """
        SELECT a.*, c.summary AS change_summary, co.title AS change_title, mo.title AS match_title
        FROM alert_log a
        LEFT JOIN source_changes c ON a.kind = 'change' AND c.id = a.ref_id
        LEFT JOIN opportunities co ON co.id = c.opportunity_id
        LEFT JOIN opportunities mo ON a.kind = 'new_match' AND mo.id = a.ref_id
        WHERE a.user_id = ? ORDER BY a.id DESC LIMIT ?
        """, (user_id, limit)).fetchall()


# ---------------------------------------------------------------------------
# 5. One full cycle: check the pages, then send alerts
# ---------------------------------------------------------------------------

def run_cycle(db, fetcher=None, mailer=None, only_saved=False, delay=2.0, send_email=True,
              sleep=time.sleep, now=None):
    """Check official pages, then email waiting alerts. Returns (monitoring, alerts, note)."""
    from app.services.monitoring import run_monitoring
    monitoring = run_monitoring(db, fetcher=fetcher, only_saved=only_saved, delay=delay,
                                sleep=sleep, now=now)
    if not send_email:
        return monitoring, None, "email step skipped"
    if mailer is None and not mail_configured():
        return monitoring, None, "email is not set up (SMTP_* settings missing), alerts were not sent"
    return monitoring, send_pending_alerts(db, mailer=mailer, now=now), None


# ---------------------------------------------------------------------------
# 6. Commands
# ---------------------------------------------------------------------------

def _print_cycle(monitoring, alerts, note):
    click.echo("Monitoring: checked {checked}: {baseline} baseline, {unchanged} unchanged, {changed} changed "
               "({changes} change records), {minor} minor, {blocked} blocked, {error} errors.".format(**monitoring))
    if note:
        click.echo(f"Alerts: {note}.")
    elif alerts:
        click.echo("Alerts: {emails_sent} email(s) sent to {users} student(s), {items_sent} item(s), "
                   "{failed} failed.".format(**alerts))


@click.command("send-alerts")
@click.option("--dry-run", is_flag=True, help="Show the emails but do not send or record anything.")
@click.option("--user-id", type=int, default=None, help="Only this user.")
def send_alerts_command(dry_run, user_id):
    """Email waiting alerts to students who switched alerts on."""
    from app.db import get_db

    def show(user, message, outcome):
        click.echo(f"[{outcome}] {user['email']}: {message['Subject']}")
        if dry_run:
            click.echo(message.get_content())
            click.echo("-" * 60)

    try:
        summary = send_pending_alerts(get_db(), dry_run=dry_run, only_user=user_id, progress=show)
    except MailError as error:
        raise click.ClickException(str(error)) from None
    click.echo("{emails_sent} email(s) sent to {users} student(s), {items_sent} item(s), {failed} failed.".format(**summary)
               if not dry_run else f"Dry run: {summary['users']} student(s) would receive an email.")


@click.command("monitor-cycle")
@click.option("--saved-only", is_flag=True, help="Only check opportunities that a student saved.")
@click.option("--no-email", is_flag=True, help="Check the pages but do not send emails.")
@click.option("--delay", type=float, default=2.0, show_default=True, help="Seconds between different websites.")
def monitor_cycle_command(saved_only, no_email, delay):
    """Check the official pages, then email the alerts (use this in a scheduler)."""
    from app.db import get_db
    _print_cycle(*run_cycle(get_db(), only_saved=saved_only, delay=delay, send_email=not no_email))


@click.command("monitor-loop")
@click.option("--every-minutes", type=click.IntRange(min=1), default=1440, show_default=True,
              help="Minutes between two cycles (1440 = once a day).")
@click.option("--saved-only", is_flag=True)
@click.option("--no-email", is_flag=True)
@click.option("--delay", type=float, default=2.0, show_default=True)
def monitor_loop_command(every_minutes, saved_only, no_email, delay):
    """Keep running monitor-cycle on a timer until you press Ctrl+C."""
    from app.db import get_db
    click.echo(f"Monitoring every {every_minutes} minute(s). Press Ctrl+C to stop.")
    try:
        while True:
            click.echo(f"--- cycle started {_now(None)} UTC ---")
            try:
                _print_cycle(*run_cycle(get_db(), only_saved=saved_only, delay=delay, send_email=not no_email))
            except Exception as error:          # one bad cycle must not stop the loop
                click.echo(f"Cycle failed: {error.__class__.__name__}: {error}")
            time.sleep(every_minutes * 60)
    except KeyboardInterrupt:
        click.echo("Stopped.")


def init_app(app):
    app.cli.add_command(send_alerts_command)
    app.cli.add_command(monitor_cycle_command)
    app.cli.add_command(monitor_loop_command)
