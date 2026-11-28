import csv
import random
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.research_fit import HAS_MODEL, get_research_fit, project_sentences

EVAL = Path(__file__).resolve().parent
DB = EVAL.parent / "instance" / "scholarpath.db"
REVIEW = EVAL / "research_fit_review.csv"   # human fills human_fit
SYSTEM = EVAL / "research_fit_system.csv"   # system output, do not open before labelling
LABELS = ["weak", "moderate", "strong"]


def make():
    if REVIEW.exists() or SYSTEM.exists():
        sys.exit("Files already exist. Delete them first if you really want to regenerate.")
    if not HAS_MODEL:
        print("WARNING: sentence-transformers not available; scores will be empty (TF-IDF mode).")
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    opps = con.execute(
        "select * from opportunities where degree_level='phd' "
        "and length(trim(coalesce(description,'')))>80 order by id").fetchall()
    with open(EVAL / "profiles.csv", encoding="utf-8-sig", newline="") as f:
        profiles = [r for r in csv.DictReader(f) if (r["research_interests"] or "").strip()]
    rng = random.Random(7)
    review, system, n = [], [], 0
    for o in opps:
        sents = project_sentences(o)
        for p in rng.sample(profiles, min(4, len(profiles))):
            n += 1
            pid = f"R{n:03d}"
            fit = get_research_fit(p, o)
            review.append({"pair_id": pid, "profile_id": p["profile_id"],
                           "research_interests": p["research_interests"], "skills": p["skills"],
                           "opportunity_id": o["id"], "title": o["title"],
                           "project_text": " ".join(sents), "human_fit": ""})
            matches = (fit or {}).get("matches", [])
            system.append({"pair_id": pid,
                           "system_label": fit["label"] if fit else "none",
                           "score": f"{fit['score']:.3f}" if fit else "",
                           "top_sentence": matches[0]["sentence"] if matches else "",
                           "shared_terms": "; ".join((fit or {}).get("shared_terms", [])),
                           "traceable_auto": int(bool(matches) and all(m["sentence"] in sents for m in matches)),
                           "evidence_useful": ""})
    for path, rows in ((REVIEW, review), (SYSTEM, system)):
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print(f"{len(review)} pairs from {len(opps)} PhD opportunities. Mode: {'sentence-transformers' if HAS_MODEL else 'TF-IDF'}")


def kappa(pairs):
    n = len(pairs)
    po = sum(h == s for h, s in pairs) / n
    hc, sc = Counter(h for h, _ in pairs), Counter(s for _, s in pairs)
    pe = sum(hc[l] * sc[l] for l in LABELS) / (n * n)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def prf(a, b, c):
    p = a / (a + b) if a + b else 0.0
    r = a / (a + c) if a + c else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def score():
    with open(REVIEW, encoding="utf-8-sig", newline="") as f:
        human = {r["pair_id"]: r["human_fit"].strip().lower() for r in csv.DictReader(f)}
    with open(SYSTEM, encoding="utf-8-sig", newline="") as f:
        system = {r["pair_id"]: r for r in csv.DictReader(f)}
    rows = [(human[k], system[k]) for k in human if human[k] in LABELS]
    print(f"Labelled pairs: {len(rows)} / {len(human)}")
    if not rows:
        sys.exit("No human_fit labels yet.")
    pairs = [(h, s["system_label"]) for h, s in rows if s["system_label"] in LABELS]
    print(f"System returned a result for {len(pairs)} of them")
    exact = sum(h == s for h, s in pairs) / len(pairs)
    idx = {l: i for i, l in enumerate(LABELS)}
    near = sum(abs(idx[h] - idx[s]) <= 1 for h, s in pairs) / len(pairs)
    print(f"Exact agreement {exact:.3f} | within one level {near:.3f} | Cohen's kappa {kappa(pairs):.3f}")
    print("\nConfusion (rows = human, cols = system)")
    print(f"{'':<10}" + "".join(f"{l:>10}" for l in LABELS))
    for h in LABELS:
        print(f"{h:<10}" + "".join(f"{sum(1 for a, b in pairs if a == h and b == s):>10}" for s in LABELS))
    tp = sum(1 for h, s in pairs if h != "weak" and s != "weak")
    fp = sum(1 for h, s in pairs if h == "weak" and s != "weak")
    fn = sum(1 for h, s in pairs if h != "weak" and s == "weak")
    p, r, f = prf(tp, fp, fn)
    print(f"\nRelevant (moderate or strong) vs weak: P={p:.3f} R={r:.3f} F1={f:.3f}  (TP={tp} FP={fp} FN={fn})")
    trace = [int(s["traceable_auto"]) for _, s in rows if s["system_label"] in LABELS]
    print(f"Traceability (shown sentence found in project text): {sum(trace)}/{len(trace)}")
    useful = [s["evidence_useful"].strip().lower() for _, s in rows if s["evidence_useful"].strip()]
    if useful:
        print(f"Evidence useful (human): {useful.count('y')}/{len(useful)}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"make": make, "score": score}.get(cmd, lambda: sys.exit("usage: eval_research_fit.py make|score"))()
