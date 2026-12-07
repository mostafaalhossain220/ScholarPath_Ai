from flask import Blueprint, g, render_template, request

from app.db import get_db
from app.routes.auth import login_required
from app.services.ranking import rank_opportunities
from app.services.rag import retrieve_evidence
from app.services.generation import generate_grounded_answer

bp = Blueprint("matching", __name__, url_prefix="/matching")

FORM_FIELDS = [
    "target_degree", "cgpa", "ielts", "field",
    "preferred_countries", "research_interests", "skills",
]


def parse_number(value, low, high, label):
    """Return (number or None, error message or None)."""
    value = (value or "").strip()

    if not value:
        return None, None

    try:
        number = float(value)
    except ValueError:
        return None, f"{label} must be a number."

    if not low <= number <= high:
        return None, f"{label} must be between {low} and {high}."

    return number, None


@bp.route("/", methods=["GET", "POST"])
@login_required
def match():
    form = {name: "" for name in FORM_FIELDS}
    errors = []
    results = []
    ai_question = ""
    ai_answer = None
    ai_opportunity_id = ""

    if request.method == "GET" and g.user:
        db = get_db()
        db_profile = db.execute(
            "SELECT * FROM profiles WHERE user_id = ?", (g.user["id"],)
        ).fetchone()

        if db_profile:
            for field in FORM_FIELDS:
                val = db_profile[field]
                form[field] = "" if val is None else str(val)

    if request.method == "POST":
        form = {
            name: request.form.get(name, "").strip()
            for name in FORM_FIELDS
        }

        action = request.form.get("action", "match")
        ai_question = request.form.get("ai_question", "").strip()
        ai_opportunity_id = request.form.get(
            "ai_opportunity_id", ""
        ).strip()

        cgpa, error = parse_number(
            form["cgpa"], 0, 4, "CGPA (on a 4.0 scale)"
        )
        if error:
            errors.append(error)

        ielts, error = parse_number(form["ielts"], 0, 9, "IELTS")
        if error:
            errors.append(error)

        if form["target_degree"] not in ("", "masters", "phd"):
            errors.append("Choose a valid degree level.")

        if action not in ("match", "ask_ai"):
            errors.append("Invalid form action.")

        if action == "match":
            if not form["research_interests"] and not form["field"]:
                errors.append(
                    "Enter your field or research interests so we can compare them."
                )

        if action == "ask_ai" and not ai_question:
            errors.append("Enter a question for the AI assistant.")

        db = get_db()

        profile = {
            "target_degree": form["target_degree"] or None,
            "cgpa": cgpa,
            "ielts": ielts,
            "field": form["field"],
            "preferred_countries": form["preferred_countries"],
            "research_interests": form["research_interests"],
            "skills": form["skills"],
        }

        if not errors:
            # Rebuild matching results so they remain visible after asking AI.
            if form["field"] or form["research_interests"]:
                rows = db.execute(
                    "SELECT * FROM opportunities"
                ).fetchall()

                results = rank_opportunities(
                    profile,
                    rows,
                    with_evidence=True,
                    db=db,
                )

            if action == "ask_ai":
                opportunity_id = None

                if ai_opportunity_id:
                    try:
                        opportunity_id = int(ai_opportunity_id)
                    except ValueError:
                        errors.append("Invalid opportunity selection.")

                    if opportunity_id is not None:
                        exists = db.execute(
                            "SELECT id FROM opportunities WHERE id = ?",
                            (opportunity_id,),
                        ).fetchone()

                        if exists is None:
                            errors.append("Selected opportunity was not found.")

                if not errors:
                    evidence = retrieve_evidence(
                        db,
                        ai_question,
                        top_k=5,
                        opportunity_id=opportunity_id,
                    )

                    ai_answer = generate_grounded_answer(
                        ai_question,
                        evidence,
                    )

    db = get_db()
    indexed_opportunities = db.execute("""
        SELECT DISTINCT o.id, o.title, o.provider, o.country
        FROM opportunities o
        INNER JOIN source_chunks sc
            ON sc.opportunity_id = o.id
        ORDER BY o.title, o.provider
    """).fetchall()

    return render_template(
        "matching/match.html",
        form=form,
        errors=errors,
        results=results,
        ai_question=ai_question,
        ai_answer=ai_answer,
        ai_opportunity_id=ai_opportunity_id,
        indexed_opportunities=indexed_opportunities,
    )
