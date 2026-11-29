import csv
from pathlib import Path

path = Path(__file__).resolve().parent / "research_fit_review.csv"
with open(path, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
cols = list(rows[0].keys())
KEY = {"s": "strong", "m": "moderate", "w": "weak"}

def save():
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

todo = [r for r in rows if not r["human_fit"].strip()]
print(f"বাকি: {len(todo)}  |  s=strong  m=moderate  w=weak  k=skip  q=save & quit")
for n, r in enumerate(todo, 1):
    print(f"\n[{n}/{len(todo)}] {r['pair_id']}")
    print("  Interest:", r["research_interests"], "| Skills:", r["skills"])
    print("  Project :", r["title"])
    print("  Text    :", r["project_text"][:600])
    while True:
        a = input("  fit (s/m/w/k/q): ").strip().lower()
        if a == "q":
            save(); raise SystemExit
        if a == "k":
            break
        if a in KEY:
            r["human_fit"] = KEY[a]
            save()
            break
save()
print("শেষ")
