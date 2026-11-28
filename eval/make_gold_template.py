import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app
from app.db import get_db

EVAL_DIR = Path(__file__).resolve().parent
OUT = EVAL_DIR / "gold_requirements.csv"


def main():
    if OUT.exists():
        print(f"{OUT.name} already exists; not overwriting your manual work.")
        return
    app = create_app()
    with app.app_context():
        rows = get_db().execute("SELECT * FROM opportunities ORDER BY id").fetchall()

    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["opportunity_id", "title", "source_url",
                    "gold_degree_level", "gold_min_cgpa", "gold_min_ielts"])
        for r in rows:
            keys = r.keys()
            url = next((r[k] for k in ("source_url", "url", "link", "source") if k in keys), "")
            w.writerow([r["id"], r["title"], url, "", "", ""])
    print(f"Wrote {OUT.name} with {len(rows)} rows")

    print("\nDegree level values used in the database:")
    for v in sorted({(r["degree_level"] or "").strip() for r in rows}):
        print("  ", repr(v))
    with open(EVAL_DIR / "profiles.csv", newline="", encoding="utf-8") as f:
        prof = {(row["target_degree"] or "").strip() for row in csv.DictReader(f)}
    print("Target degree values used in profiles.csv:")
    for v in sorted(prof):
        print("  ", repr(v))


if __name__ == "__main__":
    main()