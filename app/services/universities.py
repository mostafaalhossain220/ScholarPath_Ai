"""University directory helpers.

The directory (table `universities`) lists universities by country with their
official website. It is separate from the verified scholarship records in the
`opportunities` table, which keep their own country spelling ("UK", "USA"...).
These helpers connect the two so a country page can say how many verified
opportunities ScholarPath has for it.
"""
from app.db import get_db
from app.services.countries import split_countries

# directory country name -> other spellings used in opportunities.country
COUNTRY_ALIASES = {
    "United Kingdom": ["UK", "United Kingdom"],
    "United States": ["USA", "US", "United States"],
    "Türkiye": ["Turkey", "Türkiye", "Turkiye"],
    "South Korea": ["Korea", "South Korea"],
    "Czech Republic": ["Czechia", "Czech Republic"],
}

_TO_CANONICAL = {
    alias.lower(): canonical
    for canonical, aliases in COUNTRY_ALIASES.items()
    for alias in aliases
}

PER_PAGE = 24


def canonical_country(name):
    """'UK' -> 'United Kingdom'; unknown names are returned unchanged."""
    return _TO_CANONICAL.get((name or "").strip().lower(), (name or "").strip())


def country_search_terms(name):
    """Spellings to look for in opportunities.country for one country name."""
    canonical = canonical_country(name)
    return COUNTRY_ALIASES.get(canonical, [name])


def opportunity_counts():
    """{canonical country name: number of opportunities} from the opportunities table."""
    counts = {}
    rows = get_db().execute(
        "SELECT country FROM opportunities WHERE country IS NOT NULL AND country != ''"
    ).fetchall()
    for row in rows:
        for part in split_countries(row["country"]):
            name = canonical_country(part)
            counts[name] = counts.get(name, 0) + 1
    return counts


def country_list():
    """[(country, university_count)] sorted A-Z."""
    rows = get_db().execute(
        "SELECT country, COUNT(*) AS n FROM universities GROUP BY country ORDER BY country COLLATE NOCASE"
    ).fetchall()
    return [(r["country"], r["n"]) for r in rows]


def search_universities(country="", q="", page=1):
    """One page of universities. Returns (rows, total, pages, page)."""
    conditions, params = [], []
    if country:
        conditions.append("country = ?")
        params.append(country)
    for word in q.split():
        conditions.append("(name LIKE ? OR domain LIKE ?)")
        params.extend([f"%{word}%", f"%{word}%"])
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    db = get_db()
    total = db.execute(f"SELECT COUNT(*) FROM universities {where}", params).fetchone()[0]
    pages = max(1, -(-total // PER_PAGE))
    page = min(max(page, 1), pages)
    rows = db.execute(
        f"""SELECT id, name, country, state_province, website, domain
            FROM universities {where}
            ORDER BY country COLLATE NOCASE, name COLLATE NOCASE
            LIMIT ? OFFSET ?""",
        params + [PER_PAGE, (page - 1) * PER_PAGE],
    ).fetchall()
    return rows, total, pages, page


def opportunities_for_provider(name):
    """How many verified opportunities list this university as provider."""
    if len(name) < 6:
        return 0
    return get_db().execute(
        "SELECT COUNT(*) FROM opportunities WHERE provider LIKE ?", (f"%{name}%",)
    ).fetchone()[0]
