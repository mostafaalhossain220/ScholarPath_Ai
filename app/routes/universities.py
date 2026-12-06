from flask import Blueprint, render_template, request

from app.services import universities as uni

bp = Blueprint("universities", __name__, url_prefix="/universities")


@bp.route("/")
def directory():
    country = request.args.get("country", "").strip()
    q = request.args.get("q", "").strip()
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        page = 1

    countries = uni.country_list()
    if country and country not in dict(countries):
        country = ""  # unknown country name: show all instead of an empty page

    searching = bool(country or q)
    rows, total, pages, page = uni.search_universities(country, q, page) if searching else ([], 0, 1, 1)
    counts = uni.opportunity_counts()

    items = [
        {"u": r, "programmes": uni.opportunities_for_provider(r["name"])}
        for r in rows
    ]
    return render_template(
        "universities/directory.html",
        items=items, total=total, pages=pages, page=page,
        country=country, q=q, searching=searching,
        countries=countries, counts=counts,
        total_universities=sum(n for _, n in countries),
        country_programmes=counts.get(uni.canonical_country(country), 0) if country else 0,
        country_terms=uni.country_search_terms(country) if country else [],
    )
