import csv
import sqlite3
import shutil
from pathlib import Path
from datetime import datetime

DATA = Path("data")
OPP = DATA / "opportunities.csv"
LABELS = DATA / "public_health_relevance_labels.csv"
DB = Path("instance/scholarpath.db")

for p in (OPP, LABELS, DB):
    if not p.exists():
        raise FileNotFoundError(f"Missing file: {p}")

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
shutil.copy2(OPP, DATA / f"opportunities_before_audit_{stamp}.csv")
shutil.copy2(LABELS, DATA / f"public_health_labels_before_audit_{stamp}.csv")

conn = sqlite3.connect(DB)
db_rows = conn.execute("""
    SELECT id, title, provider
    FROM opportunities
    WHERE id BETWEEN 68 AND 87
""").fetchall()
conn.close()

if len(db_rows) != 20:
    raise RuntimeError(f"Expected 20 DB records, found {len(db_rows)}")

with OPP.open(encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = list(reader)

by_key = {
    (r["title"].strip(), r["provider"].strip()): r
    for r in rows
}

by_id = {}
for oid, title, provider in db_rows:
    key = (title.strip(), provider.strip())
    if key not in by_key:
        raise RuntimeError(f"CSV row not found for DB ID {oid}: {title}")
    by_id[oid] = by_key[key]

updates = {
    76: {
        "requirements_text": "Commonwealth Shared Scholarship eligibility and financial criteria apply. UCL admission application, including references, must be submitted by 1 February 2027. Scholarship deadline: 8 December 2026. Check official CSC and course criteria."
    },
    77: {
        "requirements_text": "Commonwealth Shared Scholarship eligibility and financial criteria apply. UCL admission application, including references, must be submitted by 1 February 2027. Scholarship deadline: 8 December 2026. Check official CSC and course criteria."
    },
    78: {
        "requirements_text": "The Commonwealth Shared Scholarship for Public Health for Eye Care expects at least three years of relevant post-graduation clinical experience. Relevant work may include community eye health interventions, blindness-prevention research, or eye-care programme planning and management. Scholarship deadline: 8 December 2026. This is a scholarship-specific expectation, not a general course entry rule."
    },
    83: {
        "funding": "Four-year funding: UKRI-rate annual stipend, tuition fees at the Home or International rate, £5,000 per year research training support, and £1,000 travel contribution. Relocation, visa and health surcharge costs are excluded.",
        "requirements_text": "Applicants should normally have at least an Upper Second Class (2:1) degree or equivalent in a relevant subject. International applicants are eligible. Deadline: 11 December 2026. Check the official project page and application instructions."
    },
    84: {
        "funding": "3.5-year EPSRC Doctoral Landscape Award. Published 2026/27 stipend: £21,805 per year, with £5,000 Research Training Support Grant over the award. Home tuition fees are covered; for eligible international award holders, the international fee difference is covered by the university.",
        "requirements_text": "Applicants normally need a First or Upper Second Class UK honours degree or equivalent in an appropriate science or technology subject. A Lower Second may be considered with a Master's degree or significant relevant non-academic experience. Check official residency and eligibility guidance. Deadline: 8 December 2026 at midday."
    },
    85: {
        "min_cgpa": "3.0",
        "requirements_text": "Minimum GPA: 3.0. International applicants must provide accepted English-language proficiency evidence where required. Check the official programme page for accepted tests and country-specific requirements. GRE is not required. Application deadline: 16 December 2026."
    },
    86: {
        "requirements_text": "Most PhD students receive teaching or research assistantship support, but funding is not guaranteed. An MPH or another relevant graduate degree and/or approximately two years of professional experience is generally expected, but is not an absolute requirement. Check the official programme page for individual admission and funding conditions. Application deadline: 15 December 2026."
    },
    87: {
        "min_cgpa": "3.0",
        "requirements_text": "Minimum GPA: 3.0. Application materials include academic transcripts, English proficiency evidence, CV, three recommendation letters and a research statement. GRE is not required. Many admitted students receive funding, but funding depends on availability and eligibility and is not guaranteed. Application deadline: 15 December 2026."
    }
}

for oid, changes in updates.items():
    for field, value in changes.items():
        by_id[oid][field] = value

with OPP.open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

with LABELS.open(encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    label_fields = reader.fieldnames
    labels = list(reader)

profile_col = next(c for c in label_fields if c.lower() in ("profile_id", "profile", "profileid"))
opp_col = next(c for c in label_fields if c.lower() in ("opportunity_id", "opportunityid"))
relevance_col = next(c for c in label_fields if c.lower() in ("relevance", "relevant", "label", "is_relevant"))

changed = 0
for label in labels:
    if label[profile_col].strip() == "P11" and int(label[opp_col]) in (73, 77):
        label[relevance_col] = "0"
        changed += 1

with LABELS.open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=label_fields)
    writer.writeheader()
    writer.writerows(labels)

print("Backup files created.")
print("Updated opportunity IDs:", ", ".join(map(str, updates)))
print("P11 labels changed:", changed)
print("Audit update completed.")
