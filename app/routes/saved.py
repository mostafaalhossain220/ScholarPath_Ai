import sqlite3

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.db import get_db
from app.routes.auth import check_csrf, login_required

bp = Blueprint("saved", __name__, url_prefix="/saved")

STATUSES = ("saved", "preparing", "applied", "dropped")
NOTE_LIMIT = 500


@bp.route("/")
@login_required
def tracker():
    status = request.args.get("status", "").strip()
    db = get_db()

    conditions = ["s.user_id = ?"]
    params = [g.user["id"]]
    if status in STATUSES:
        conditions.append("s.status = ?")
        params.append(status)

    rows = db.execute(
        f"""
        SELECT s.id, s.status, s.note, o.id AS opportunity_id, o.title, o.provider,
               o.degree_level, o.country, o.deadline, o.last_checked,
               (SELECT MAX(c.checked_at) FROM source_checks c
                 WHERE c.opportunity_id = o.id
                   AND c.outcome IN ('baseline', 'unchanged', 'changed', 'minor')) AS auto_checked_at,
               (SELECT COUNT(*) FROM source_changes ch WHERE ch.opportunity_id = o.id) AS change_count,
               (SELECT ch.summary FROM source_changes ch WHERE ch.opportunity_id = o.id
                 ORDER BY ch.id DESC LIMIT 1) AS latest_change
        FROM saved_opportunities s
        JOIN opportunities o ON o.id = s.opportunity_id
        WHERE {" AND ".join(conditions)}
        ORDER BY o.deadline IS NULL, o.deadline ASC
        """,
        params,
    ).fetchall()

    counts = {s: 0 for s in STATUSES}
    for row in db.execute(
        "SELECT status, COUNT(*) AS total FROM saved_opportunities "
        "WHERE user_id = ? GROUP BY status", (g.user["id"],)
    ):
        counts[row["status"]] = row["total"]

    return render_template(
        "saved/tracker.html", items=rows, statuses=STATUSES,
        counts=counts, current=status if status in STATUSES else "",
    )


@bp.route("/add/<int:opportunity_id>", methods=("POST",))
@login_required
def add(opportunity_id):
    check_csrf()
    db = get_db()
    if db.execute("SELECT 1 FROM opportunities WHERE id = ?", (opportunity_id,)).fetchone() is None:
        abort(404)
    try:
        db.execute(
            "INSERT INTO saved_opportunities (user_id, opportunity_id) VALUES (?, ?)",
            (g.user["id"], opportunity_id),
        )
        db.commit()
        flash("Saved to your tracker.", "success")
    except sqlite3.IntegrityError:
        flash("You have already saved this opportunity.", "info")
    return redirect(url_for("opportunities.detail", opportunity_id=opportunity_id))


def get_own_saved_or_404(saved_id):
    """Fetch a saved row only if it belongs to the logged-in user."""
    row = get_db().execute(
        "SELECT id FROM saved_opportunities WHERE id = ? AND user_id = ?",
        (saved_id, g.user["id"]),
    ).fetchone()
    if row is None:
        abort(404)


@bp.route("/<int:saved_id>/update", methods=("POST",))
@login_required
def update(saved_id):
    check_csrf()
    get_own_saved_or_404(saved_id)
    status = request.form.get("status", "")
    note = request.form.get("note", "").strip()

    if status not in STATUSES:
        flash("Invalid status.", "danger")
    elif len(note) > NOTE_LIMIT:
        flash(f"Note must be {NOTE_LIMIT} characters or fewer.", "danger")
    else:
        db = get_db()
        db.execute(
            "UPDATE saved_opportunities SET status = ?, note = ? WHERE id = ? AND user_id = ?",
            (status, note or None, saved_id, g.user["id"]),
        )
        db.commit()
        flash("Updated.", "success")
    return redirect(url_for("saved.tracker"))


@bp.route("/<int:saved_id>/remove", methods=("POST",))
@login_required
def remove(saved_id):
    check_csrf()
    get_own_saved_or_404(saved_id)
    db = get_db()
    db.execute("DELETE FROM saved_opportunities WHERE id = ? AND user_id = ?",
               (saved_id, g.user["id"]))
    db.commit()
    flash("Removed from your tracker.", "info")
    return redirect(url_for("saved.tracker"))


def _set_status(opportunity_id, status, message):
    """Save the opportunity if needed and set its tracker status."""
    db = get_db()
    if db.execute("SELECT 1 FROM opportunities WHERE id = ?", (opportunity_id,)).fetchone() is None:
        abort(404)
    row = db.execute(
        "SELECT id, status FROM saved_opportunities WHERE user_id = ? AND opportunity_id = ?",
        (g.user["id"], opportunity_id),
    ).fetchone()
    if row is None:
        db.execute(
            "INSERT INTO saved_opportunities (user_id, opportunity_id, status) VALUES (?, ?, ?)",
            (g.user["id"], opportunity_id, status),
        )
    else:
        db.execute("UPDATE saved_opportunities SET status = ? WHERE id = ?", (status, row["id"]))
    db.commit()
    flash(message, "success")
    return redirect(url_for("opportunities.detail", opportunity_id=opportunity_id) + "#apply")


@bp.route("/start/<int:opportunity_id>", methods=("POST",))
@login_required
def start_application(opportunity_id):
    """'Start my application': save it and mark it as Preparing."""
    check_csrf()
    return _set_status(opportunity_id, "preparing", "Added to your tracker as Preparing.")


@bp.route("/applied/<int:opportunity_id>", methods=("POST",))
@login_required
def mark_applied(opportunity_id):
    """'I have applied': mark it as Applied in the tracker."""
    check_csrf()
    return _set_status(opportunity_id, "applied", "Marked as Applied in your tracker.")
