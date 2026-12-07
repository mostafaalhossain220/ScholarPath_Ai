from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.db import get_db
from app.routes.auth import check_csrf, login_required
from app.services import alerts as service
from app.services.monitoring import CHANGE_LABELS

bp = Blueprint("alerts", __name__, url_prefix="/alerts")


@bp.route("/", methods=("GET", "POST"))
@login_required
def settings():
    """Switch email alerts on or off and choose what to receive."""
    db = get_db()
    if request.method == "POST":
        check_csrf()
        chosen = [t for t in request.form.getlist("change_types") if t in service.ALL_CHANGE_TYPES]
        enabled = request.form.get("enabled") == "1"
        notify_changes = request.form.get("notify_changes") == "1"
        notify_matches = request.form.get("notify_new_matches") == "1"
        if enabled and not (notify_changes or notify_matches):
            flash("Choose at least one kind of alert, or switch alerts off.", "warning")
        elif enabled and notify_changes and not chosen:
            flash("Choose at least one type of change.", "warning")
        else:
            service.save_preferences(db, g.user["id"], enabled, notify_changes, notify_matches, chosen,
                                     frequency=request.form.get("frequency"))
            flash("Email alerts are on." if enabled else "Email alerts are off.", "success")
        return redirect(url_for("alerts.settings"))

    prefs = service.get_preferences(db, g.user["id"])
    return render_template(
        "alerts/settings.html", prefs=prefs, selected=service.parse_change_types(prefs["change_types"]),
        labels=CHANGE_LABELS, types=service.ALL_CHANGE_TYPES, configured=service.mail_configured(),
        history=service.recent_alerts(db, g.user["id"]),
        frequencies=service.FREQUENCIES)


@bp.route("/test", methods=("POST",))
@login_required
def test():
    """Send one test email to the logged-in student."""
    check_csrf()
    try:
        service.send_test_email(get_db(), g.user)
        flash(f"Test email sent to {g.user['email']}. Please check your inbox and spam folder.", "success")
    except service.MailError as error:
        flash(str(error), "danger")
    return redirect(url_for("alerts.settings"))
