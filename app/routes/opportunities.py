
from flask import Blueprint, abort, g, render_template, request

from app.db import get_db
from app.services.eligibility import check_eligibility
from app.services.research_fit import get_research_fit
from app.services.universities import country_search_terms
from app.services.application import build_checklist
from app.services.monitoring import (
    CHANGE_LABELS,
    last_check_for_opportunity,
    recent_changes_for_opportunity,
)

bp = Blueprint("opportunities", __name__, url_prefix="/opportunities")


@bp.route("/")
def list_opportunities():
    filters = {
        "q": request.args.get("q", "").strip(),
        "degree": request.args.get("degree", "").strip(),
        "country": request.args.get("country", "").strip(),
        "field": request.args.get("field", "").strip(),
        "deadline_before": request.args.get("deadline_before", "").strip(),
        "upcoming": request.args.get("upcoming", "").strip(),
        "funding": request.args.get("funding", "").strip(),
    }

    conditions = []
    params = []

    # Keyword search: every word must appear in at least one of these columns.
    for word in filters["q"].split():
        conditions.append(
            "(title LIKE ? OR provider LIKE ? OR description LIKE ? OR field LIKE ?)"
        )
        params.extend([f"%{word}%"] * 4)

    if filters["degree"] in ("masters", "phd"):
        conditions.append("degree_level = ?")
        params.append(filters["degree"])

    if filters["country"]:
        terms = country_search_terms(filters["country"])
        conditions.append(
            "(" + " OR ".join(["country LIKE ?"] * len(terms)) + ")"
        )
        params.extend(f"%{term}%" for term in terms)

    if filters["field"]:
        conditions.append("field LIKE ?")
        params.append(f"%{filters['field']}%")

    if filters["deadline_before"]:
        conditions.append("deadline <= ?")
        params.append(filters["deadline_before"])

    if filters["funding"] == "full":
        conditions.append(
            "(funding LIKE 'Fully funded%' OR funding LIKE 'Full %')"
        )
    elif filters["funding"] == "listed":
        conditions.append("(funding IS NOT NULL AND TRIM(funding) != '')")

    if filters["upcoming"] == "1":
        conditions.append("deadline >= date('now')")

    where = ""
    if conditions:
        where = "WHERE " + " AND ".join(conditions)

    db = get_db()
    rows = db.execute(
        f"""
        SELECT id, title, provider, type, degree_level, country, funding, deadline,
               source_url, last_checked
        FROM opportunities
        {where}
        ORDER BY IFNULL(deadline < date('now', 'localtime'), 0), deadline IS NULL, deadline ASC
        """,
        params,
    ).fetchall()

    return render_template(
        "opportunities/list.html",
        opportunities=rows,
        filters=filters,
    )


@bp.route("/<int:opportunity_id>")
def detail(opportunity_id):
    db = get_db()

    opportunity = db.execute(
        "SELECT * FROM opportunities WHERE id = ?",
        (opportunity_id,),
    ).fetchone()

    if opportunity is None:
        abort(404)

    # Existing application tracker information.
    saved = None

    # Existing eligibility and research-fit information.
    eligibility = None
    research_fit = None
    has_profile = False

    # Persistent application checklist progress.
    completed_checklist = set()

    if g.user:
        # Load only this logged-in user's completed checklist items.
        completed_rows = db.execute(
            """
            SELECT item_key
            FROM application_checklist_progress
            WHERE user_id = ?
              AND opportunity_id = ?
            """,
            (g.user["id"], opportunity_id),
        ).fetchall()

        completed_checklist = {
            row["item_key"] for row in completed_rows
        }

        # Check whether the user has saved this opportunity.
        saved = db.execute(
            """
            SELECT id, status
            FROM saved_opportunities
            WHERE user_id = ?
              AND opportunity_id = ?
            """,
            (g.user["id"], opportunity_id),
        ).fetchone()

        # Load the user's academic profile.
        profile = db.execute(
            "SELECT * FROM profiles WHERE user_id = ?",
            (g.user["id"],),
        ).fetchone()

        # Run eligibility and research-fit checks when a profile exists.
        if profile is not None:
            has_profile = True
            eligibility = check_eligibility(profile, opportunity)
            research_fit = get_research_fit(dict(profile), opportunity)

    return render_template(
        "opportunities/detail.html",
        o=opportunity,
        saved=saved,
        eligibility=eligibility,
        has_profile=has_profile,
        research_fit=research_fit,
        is_phd=opportunity["degree_level"] == "phd",
        recent_changes=recent_changes_for_opportunity(
            db, opportunity_id
        ),
        last_check=last_check_for_opportunity(
            db, opportunity_id
        ),
        change_labels=CHANGE_LABELS,
        checklist=build_checklist(opportunity),
        completed_checklist=completed_checklist,
    )
