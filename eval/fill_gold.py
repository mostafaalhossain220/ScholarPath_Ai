import csv, webbrowser
from pathlib import Path

path = Path(__file__).resolve().parent / "gold_requirements.csv"
with open(path, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
cols = list(rows[0].keys())

def save():
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

print("মান লিখুন: সংখ্যা (যেমন 3.0 / 6.5), NONE (শর্ত নেই), ? (পরে), q (সেভ করে বের)")
for r in rows:
    for col, label in (("gold_min_cgpa", "Min CGPA"), ("gold_min_ielts", "Min IELTS")):
        if r[col].strip():
            continue
        if col == "gold_min_cgpa":
            print(f"\n[{r['opportunity_id']}] {r['title']}\n{r['source_url']}")
            webbrowser.open(r["source_url"])
        v = input(f"  {label}: ").strip()
        if v.lower() == "q":
            save(); raise SystemExit
        if v and v != "?":
            r[col] = v
    save()
save()
print("শেষ")
