from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from app.db import get_db
from app.routes.auth import (
    login_required,
    admin_required,
    check_csrf,
)

bp = Blueprint("admin", __name__, url_prefix="/admin")

ALLOWED_TYPES = {
    "scholarship",
    "phd",
    "masters",
    "admission",
    "admission_and_scholarship",
}

ALLOWED_DEGREES = {"masters", "phd"}


def get_opportunity_form_data():
    """Validate and collect opportunity form fields."""

    data = {
        "title": request.form.get("title", "").strip(),
        "provider": request.form.get("provider", "").strip(),
        "type": request.form.get("type", "").strip(),
        "degree_level": request.form.get("degree_level", "").strip(),
        "field": request.form.get("field", "").strip(),
        "country": request.form.get("country", "").strip(),
        "funding": request.form.get("funding", "").strip(),
        "min_cgpa": request.form.get("min_cgpa", "").strip(),
        "min_ielts": request.form.get("min_ielts", "").strip(),
        "deadline": request.form.get("deadline", "").strip(),
        "description": request.form.get("description", "").strip(),
        "requirements_text": request.form.get("requirements_text", "").strip(),
        "source_url": request.form.get("source_url", "").strip(),
    }

    if not data["title"] or not data["provider"]:
        raise ValueError("Title and provider are required.")

    if data["type"] not in ALLOWED_TYPES:
        raise ValueError("Please select a valid opportunity type.")

    if data["degree_level"] not in ALLOWED_DEGREES:
        raise ValueError("Please select a valid degree level.")

    if not data["source_url"].startswith(("https://", "http://")):
        raise ValueError("Please enter a valid official source URL.")

    for field in ("min_cgpa", "min_ielts"):
        if data[field]:
            try:
                number = float(data[field])
            except ValueError:
                raise ValueError(f"{field.replace('_', ' ').upper()} must be a number.")

            if number < 0 or number > 10:
                raise ValueError(f"{field.replace('_', ' ').upper()} must be between 0 and 10.")

            data[field] = number
        else:
            data[field] = None

    for field in (
        "field",
        "country",
        "funding",
        "deadline",
        "description",
        "requirements_text",
    ):
        if not data[field]:
            data[field] = None

    return data


@bp.route("/")
@login_required
@admin_required
def dashboard():
    """Admin dashboard with system statistics."""

    db = get_db()

    stats = {
        "total_users": db.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0],
        "total_students": db.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'student'"
        ).fetchone()[0],
        "total_admins": db.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'admin'"
        ).fetchone()[0],
        "total_opportunities": db.execute(
            "SELECT COUNT(*) FROM opportunities"
        ).fetchone()[0],
        "total_universities": db.execute(
            "SELECT COUNT(*) FROM universities"
        ).fetchone()[0],
        "total_saved": db.execute(
            "SELECT COUNT(*) FROM saved_opportunities"
        ).fetchone()[0],
        "total_source_checks": db.execute(
            "SELECT COUNT(*) FROM source_checks"
        ).fetchone()[0],
        "total_changes": db.execute(
            "SELECT COUNT(*) FROM source_changes"
        ).fetchone()[0],
    }

    recent_users = db.execute(
        """
        SELECT id, name, email, role, created_at
        FROM users
        ORDER BY id DESC
        LIMIT 5
        """
    ).fetchall()

    recent_opportunities = db.execute(
        """
        SELECT id, title, provider, country, degree_level
        FROM opportunities
        ORDER BY id DESC
        LIMIT 5
        """
    ).fetchall()

    recent_changes = db.execute(
        """
        SELECT sc.id, sc.change_type, sc.summary,
               sc.detected_at, o.title AS opportunity_title
        FROM source_changes AS sc
        JOIN opportunities AS o
            ON o.id = sc.opportunity_id
        ORDER BY sc.id DESC
        LIMIT 5
        """
    ).fetchall()

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        recent_users=recent_users,
        recent_opportunities=recent_opportunities,
        recent_changes=recent_changes,
        current_user=g.user,
    )


@bp.route("/opportunities")
@login_required
@admin_required
def opportunities():
    """List and search all opportunities."""

    db = get_db()

    q = request.args.get("q", "").strip()
    degree = request.args.get("degree", "").strip()
    country = request.args.get("country", "").strip()

    conditions = []
    params = []

    if q:
        conditions.append(
            "(title LIKE ? OR provider LIKE ? OR country LIKE ?)"
        )
        params.extend([f"%{q}%"] * 3)

    if degree in ALLOWED_DEGREES:
        conditions.append("degree_level = ?")
        params.append(degree)

    if country:
        conditions.append("country LIKE ?")
        params.append(f"%{country}%")

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    rows = db.execute(
        f"""
        SELECT id, title, provider, type, degree_level,
               country, funding, deadline
        FROM opportunities
        {where}
        ORDER BY id DESC
        """,
        params,
    ).fetchall()

    return render_template(
        "admin/opportunities.html",
        opportunities=rows,
        filters={"q": q, "degree": degree, "country": country},
    )


@bp.route("/opportunities/new", methods=("GET", "POST"))
@login_required
@admin_required
def opportunity_create():
    """Create a new opportunity."""

    if request.method == "POST":
        check_csrf()

        try:
            data = get_opportunity_form_data()
            db = get_db()

            db.execute(
                """
                INSERT INTO opportunities (
                    title, provider, type, degree_level, field,
                    country, funding, min_cgpa, min_ielts,
                    deadline, description, requirements_text,
                    source_url
                )
                VALUES (
                    :title, :provider, :type, :degree_level, :field,
                    :country, :funding, :min_cgpa, :min_ielts,
                    :deadline, :description, :requirements_text,
                    :source_url
                )
                """,
                data,
            )
            db.commit()

            flash("Opportunity added successfully.", "success")
            return redirect(url_for("admin.opportunities"))

        except ValueError as error:
            flash(str(error), "danger")

    return render_template(
        "admin/opportunity_form.html",
        opportunity=None,
        page_title="Add Opportunity",
        types=sorted(ALLOWED_TYPES),
        degrees=sorted(ALLOWED_DEGREES),
    )


@bp.route("/opportunities/<int:opportunity_id>/edit", methods=("GET", "POST"))
@login_required
@admin_required
def opportunity_edit(opportunity_id):
    """Edit an existing opportunity."""

    db = get_db()

    opportunity = db.execute(
        "SELECT * FROM opportunities WHERE id = ?",
        (opportunity_id,),
    ).fetchone()

    if opportunity is None:
        abort(404)

    if request.method == "POST":
        check_csrf()

        try:
            data = get_opportunity_form_data()
            data["id"] = opportunity_id

            db.execute(
                """
                UPDATE opportunities
                SET title = :title,
                    provider = :provider,
                    type = :type,
                    degree_level = :degree_level,
                    field = :field,
                    country = :country,
                    funding = :funding,
                    min_cgpa = :min_cgpa,
                    min_ielts = :min_ielts,
                    deadline = :deadline,
                    description = :description,
                    requirements_text = :requirements_text,
                    source_url = :source_url
                WHERE id = :id
                """,
                data,
            )
            db.commit()

            flash("Opportunity updated successfully.", "success")
            return redirect(url_for("admin.opportunities"))

        except ValueError as error:
            flash(str(error), "danger")

    return render_template(
        "admin/opportunity_form.html",
        opportunity=opportunity,
        page_title="Edit Opportunity",
        types=sorted(ALLOWED_TYPES),
        degrees=sorted(ALLOWED_DEGREES),
    )


@bp.route("/opportunities/<int:opportunity_id>/delete", methods=("POST",))
@login_required
@admin_required
def opportunity_delete(opportunity_id):
    """Delete only opportunities without dependent records."""

    check_csrf()
    db = get_db()

    opportunity = db.execute(
        "SELECT id FROM opportunities WHERE id = ?",
        (opportunity_id,),
    ).fetchone()

    if opportunity is None:
        abort(404)

    dependent_tables = (
        "saved_opportunities",
        "source_snapshots",
        "source_checks",
        "source_changes",
        "source_chunks",
        "application_checklist_progress",
    )

    for table in dependent_tables:
        count = db.execute(
            f"SELECT COUNT(*) FROM {table} WHERE opportunity_id = ?",
            (opportunity_id,),
        ).fetchone()[0]

        if count:
            flash(
                "This opportunity has student or monitoring records. "
                "Deletion is blocked to protect existing data.",
                "warning",
            )
            return redirect(url_for("admin.opportunities"))

    db.execute(
        "DELETE FROM opportunities WHERE id = ?",
        (opportunity_id,),
    )
    db.commit()

    flash("Opportunity deleted successfully.", "success")
    return redirect(url_for("admin.opportunities"))


def get_university_form_data():
    """Validate university form data."""

    data = {
        "name": request.form.get("name", "").strip(),
        "country": request.form.get("country", "").strip(),
        "state_province": request.form.get("state_province", "").strip(),
        "website": request.form.get("website", "").strip(),
        "domain": request.form.get("domain", "").strip(),
        "country_code": request.form.get("country_code", "").strip().upper(),
    }

    if not data["name"] or not data["country"]:
        raise ValueError("University name and country are required.")

    for field in ("website",):
        if data[field] and not data[field].startswith(("https://", "http://")):
            raise ValueError("Website must start with http:// or https://.")

    if data["country_code"] and (
        len(data["country_code"]) != 2
        or not data["country_code"].isalpha()
    ):
        raise ValueError("Country code must contain exactly two letters.")

    for field in ("state_province", "website", "domain", "country_code"):
        if not data[field]:
            data[field] = None

    return data


@bp.route("/universities")
@login_required
@admin_required
def university_list():
    """List and search universities."""

    db = get_db()
    q = request.args.get("q", "").strip()
    country = request.args.get("country", "").strip()

    conditions = []
    params = []

    if q:
        conditions.append("(name LIKE ? OR domain LIKE ? OR country LIKE ?)")
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])

    if country:
        conditions.append("country LIKE ?")
        params.append(f"%{country}%")

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    universities = db.execute(
        f"""
        SELECT id, name, country, state_province,
               website, domain, country_code
        FROM universities
        {where}
        ORDER BY country COLLATE NOCASE, name COLLATE NOCASE
        """,
        params,
    ).fetchall()

    countries = db.execute(
        "SELECT DISTINCT country FROM universities ORDER BY country COLLATE NOCASE"
    ).fetchall()

    return render_template(
        "admin/universities.html",
        universities=universities,
        countries=countries,
        filters={"q": q, "country": country},
    )


@bp.route("/universities/new", methods=("GET", "POST"))
@login_required
@admin_required
def university_create():
    """Add a university to the directory."""

    if request.method == "POST":
        check_csrf()

        try:
            data = get_university_form_data()
            db = get_db()

            db.execute(
                """
                INSERT INTO universities (
                    name, country, state_province,
                    website, domain, country_code
                )
                VALUES (
                    :name, :country, :state_province,
                    :website, :domain, :country_code
                )
                """,
                data,
            )
            db.commit()

            flash("University added successfully.", "success")
            return redirect(url_for("admin.university_list"))

        except ValueError as error:
            flash(str(error), "danger")
        except Exception as error:
            if "UNIQUE constraint failed" in str(error):
                flash("This university already exists in this country.", "warning")
            else:
                raise

    return render_template(
        "admin/university_form.html",
        university=None,
        page_title="Add University",
    )


@bp.route("/universities/<int:university_id>/edit", methods=("GET", "POST"))
@login_required
@admin_required
def university_edit(university_id):
    """Edit an existing university."""

    db = get_db()

    university = db.execute(
        "SELECT * FROM universities WHERE id = ?",
        (university_id,),
    ).fetchone()

    if university is None:
        abort(404)

    if request.method == "POST":
        check_csrf()

        try:
            data = get_university_form_data()
            data["id"] = university_id

            db.execute(
                """
                UPDATE universities
                SET name = :name,
                    country = :country,
                    state_province = :state_province,
                    website = :website,
                    domain = :domain,
                    country_code = :country_code
                WHERE id = :id
                """,
                data,
            )
            db.commit()

            flash("University updated successfully.", "success")
            return redirect(url_for("admin.university_list"))

        except ValueError as error:
            flash(str(error), "danger")
        except Exception as error:
            if "UNIQUE constraint failed" in str(error):
                flash("Another university with this name already exists in this country.", "warning")
            else:
                raise

    return render_template(
        "admin/university_form.html",
        university=university,
        page_title="Edit University",
    )


@bp.route("/universities/<int:university_id>/delete", methods=("POST",))
@login_required
@admin_required
def university_delete(university_id):
    """Delete a university directory entry."""

    check_csrf()
    db = get_db()

    result = db.execute(
        "DELETE FROM universities WHERE id = ?",
        (university_id,),
    )

    if result.rowcount == 0:
        abort(404)

    db.commit()
    flash("University deleted from the directory.", "success")

    return redirect(url_for("admin.university_list"))
