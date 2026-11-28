import csv
from pathlib import Path

P = Path(__file__).resolve().parent / "gold_requirements.csv"

masters = {1, 7, 11, 13, 14, 15, 16, 18} | set(range(31, 50))
phd = {2, 3, 4, 5, 6, 8, 9, 10, 12, 17, 19, 50} | set(range(20, 31))

with open(P, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = list(reader)

for r in rows:
    i = int(r["opportunity_id"])
    if not r["gold_degree_level"]:
        if i in masters:
            r["gold_degree_level"] = "masters"
        elif i in phd:
            r["gold_degree_level"] = "phd"

with open(P, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)
print("done")