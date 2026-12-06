"""Load data/universities.csv into the `universities` table.

Run once after `flask --app run init-db`:
    python import_universities.py

Safe to run again: existing universities (same name + country) are updated.
The list comes from the open-source Hipo "university-domains-list" (MIT license).
"""
import csv

from app import create_app
from app.db import get_db, init_db

CSV_PATH = "data/universities.csv"
REQUIRED_COLUMNS = ["name", "country", "state_province", "website", "domain", "country_code"]

UPSERT_SQL = """
    INSERT INTO universities (name, country, state_province, website, domain, country_code)
    VALUES (?, ?, ?, ?, ?, ?)
    ON CONFLICT (name, country) DO UPDATE SET
        state_province = excluded.state_province,
        website = excluded.website,
        domain = excluded.domain,
        country_code = excluded.country_code
"""


def clean(value):
    value = (value or "").strip()
    return value or None


def read_rows(path=CSV_PATH):
    """Return (rows, problems). A row needs a name and a country."""
    rows, problems = [], []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("Missing columns in CSV: " + ", ".join(missing))
        for line_no, raw in enumerate(reader, start=2):
            name, country = clean(raw["name"]), clean(raw["country"])
            if not name or not country:
                problems.append(f"line {line_no}: name or country is empty")
                continue
            website = clean(raw["website"])
            if website and not website.startswith(("http://", "https://")):
                problems.append(f"line {line_no}: website must start with http(s)://")
                website = None
            rows.append((name, country, clean(raw["state_province"]), website,
                         clean(raw["domain"]), clean(raw["country_code"])))
    return rows, problems


def import_csv(path=CSV_PATH):
    rows, problems = read_rows(path)
    app = create_app()
    with app.app_context():
        init_db()  # creates the universities table if an older database lacks it
        db = get_db()
        before = db.execute("SELECT COUNT(*) FROM universities").fetchone()[0]
        db.executemany(UPSERT_SQL, rows)
        db.commit()
        after = db.execute("SELECT COUNT(*) FROM universities").fetchone()[0]
        countries = db.execute("SELECT COUNT(DISTINCT country) FROM universities").fetchone()[0]

    print(f"Universities in file: {len(rows)}")
    print(f"New: {after - before}, updated: {len(rows) - (after - before)}")
    print(f"Total in database: {after} universities in {countries} countries")
    if problems:
        print(f"Skipped rows: {len(problems)}")
        for p in problems[:10]:
            print("  ", p)


if __name__ == "__main__":
    import_csv()
