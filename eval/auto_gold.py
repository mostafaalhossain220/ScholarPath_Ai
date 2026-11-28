import csv, re, webbrowser
from pathlib import Path
import requests
from bs4 import BeautifulSoup

path = Path(__file__).resolve().parent / "gold_requirements.csv"
with open(path, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
cols = list(rows[0].keys())

PATTERNS = {
    "gold_min_ielts": (r"IELTS[^0-9]{0,80}?(\d(?:\.\d)?)", 4.0, 9.0),
    "gold_min_cgpa": (r"(?:CGPA|GPA|grade point average)[^0-9]{0,80}?(\d(?:\.\d{1,2})?)", 1.5, 10.0),
}

SKIP_FILE = Path(__file__).resolve().parent / "gold_skipped.txt"
skipped = set(SKIP_FILE.read_text().split()) if SKIP_FILE.exists() else set()

def save():
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

def page_text(url):
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    for t in soup(["script", "style", "nav", "footer"]):
        t.decompose()
    return " ".join(soup.get_text(" ").split())

def suggest(text, col):
    pat, lo, hi = PATTERNS[col]
    for m in re.finditer(pat, text, re.I):
        v = float(m.group(1))
        if lo <= v <= hi:
            return m.group(1), text[max(0, m.start() - 90): m.end() + 90]
    return None, None

print("Enter = সাজেশন accept | সংখ্যা লিখে নিজের মান | NONE = শর্ত নেই | s = skip | o = পেজ খুলুন | q = বের হন")
for r in rows:
    need = [c for c in PATTERNS if not r[c].strip()]
    if not need or r['opportunity_id'] in skipped:
        continue
    print(f"\n[{r['opportunity_id']}] {r['title']}\n{r['source_url']}")
    try:
        text = page_text(r["source_url"])
        ok = True
    except Exception as e:
        text, ok = "", False
        print(f"  ⚠ পেজ আনা যায়নি ({type(e).__name__}), হাতে দেখুন")
    if not ok:
        continue
    if not ok:
        skipped.add(r['opportunity_id']); SKIP_FILE.write_text(' '.join(sorted(skipped)))
        continue
    for col in need:
        val, snip = suggest(text, col) if ok else (None, None)
        label = col.replace("gold_min_", "").upper()
        if val:
            print(f"  {label} সাজেশন: {val}\n    ...{snip}...")
        elif ok:
            print(f"  {label}: পেজে কিছু পাওয়া যায়নি (JS পেজ হলে ভুল হতে পারে)")
        while True:
            a = input(f"  {label} [{val or '-'}]: ").strip()
            if a.lower() == "q":
                save(); raise SystemExit
            if a.lower() == "o":
                webbrowser.open(r["source_url"]); continue
            if a.lower() == "s":
                skipped.add(r["opportunity_id"]); SKIP_FILE.write_text(" ".join(sorted(skipped)))
                break
            if a == "":
                if val:
                    r[col] = val
                break
            r[col] = a
            break
    save()
save()
print("শেষ")
