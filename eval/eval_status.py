import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app
from app.db import get_db
from app.services.eligibility import check_eligibility

EVAL_DIR = Path(__file__).resolve().parent
REQ_STATUSES = ["satisfied", "not_satisfied", "unclear", "not_provided"]
OVERALL_STATUSES = ["satisfied", "not_satisfied", "needs_verification"]
REQ_NAMES = ["degree level", "CGPA", "IELTS"]
UNFILLED = object()


def to_profile(row):
    return {
        "target_degree": row["target_degree"] or None,
        "cgpa": float(row["cgpa"]) if row["cgpa"] else None,
        "ielts": float(row["ielts"]) if row["ielts"] else None,
    }


def load_profiles():
    with open(EVAL_DIR / "profiles.csv", newline="", encoding="utf-8") as f:
        return {r["profile_id"]: to_profile(r) for r in csv.DictReader(f)}


def parse_gold(value, numeric):
    v = (value or "").strip()
    if v == "":
        return UNFILLED
    if v.upper() == "NONE":
        return None
    return float(v) if numeric else v


def load_gold():
    gold = {}
    with open(EVAL_DIR / "gold_requirements.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = parse_gold(r["gold_degree_level"], False)
            c = parse_gold(r["gold_min_cgpa"], True)
            i = parse_gold(r["gold_min_ielts"], True)
            if UNFILLED in (d, c, i):
                continue
            gold[int(r["opportunity_id"])] = {
                "degree_level": d, "min_cgpa": c, "min_ielts": i}
    return gold


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def same_num(a, b):
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) < 1e-9)


def same_text(a, b):
    a = (a or "").strip().lower() or None
    b = (b or "").strip().lower() or None
    return a == b


def prf_table(title, pairs, classes):
    print(title)
    print(f"{'status':<20}{'support':>8}{'P':>8}{'R':>8}{'F1':>8}")
    for c in classes:
        tp = sum(1 for g, s in pairs if g == c and s == c)
        fp = sum(1 for g, s in pairs if g != c and s == c)
        fn = sum(1 for g, s in pairs if g == c and s != c)
        support = tp + fn
        p = tp / (tp + fp) if tp + fp else None
        r = tp / (tp + fn) if tp + fn else None
        f1 = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
        fmt = lambda x: f"{x:>8.3f}" if x is not None else f"{'-':>8}"
        print(f"{c:<20}{support:>8}{fmt(p)}{fmt(r)}{fmt(f1)}")
    acc = sum(1 for g, s in pairs if g == s) / len(pairs)
    print(f"accuracy = {acc:.3f}  (n = {len(pairs)})\n")


def main():
    profiles = load_profiles()
    gold = load_gold()
    app = create_app()
    with app.app_context():
        rows = {r["id"]: r for r in get_db().execute("SELECT * FROM opportunities").fetchall()}

    ids = [i for i in gold if i in rows]
    if not ids:
        print("No filled rows found in gold_requirements.csv yet.")
        return
    print(f"Profiles: {len(profiles)}, opportunities verified: {len(ids)}\n")

    # 1) Extraction accuracy: stored values vs official page
    print("Extraction accuracy (stored value vs official page)")
    checks = {
        "degree level": lambda o, g: same_text(o["degree_level"], g["degree_level"]),
        "min CGPA": lambda o, g: same_num(num(o["min_cgpa"]), g["min_cgpa"]),
        "min IELTS": lambda o, g: same_num(num(o["min_ielts"]), g["min_ielts"]),
    }
    for name, fn in checks.items():
        ok = sum(1 for i in ids if fn(rows[i], gold[i]))
        print(f"  {name:<14}{ok}/{len(ids)} = {ok / len(ids):.3f}")
    print()

    # 2) Status-level metrics
    req_pairs, overall_pairs = [], []
    per_req = {n: [] for n in REQ_NAMES}
    for prof in profiles.values():
        for i in ids:
            sys_res = check_eligibility(prof, rows[i])
            gold_res = check_eligibility(prof, gold[i])
            overall_pairs.append((gold_res["overall"], sys_res["overall"]))
            for name, g, s in zip(REQ_NAMES, gold_res["requirements"], sys_res["requirements"]):
                req_pairs.append((g["status"], s["status"]))
                per_req[name].append((g["status"], s["status"]))

    prf_table("Requirement-level status (all requirements pooled)", req_pairs, REQ_STATUSES)
    for name in REQ_NAMES:
        acc = sum(1 for g, s in per_req[name] if g == s) / len(per_req[name])
        print(f"  accuracy for {name:<13}{acc:.3f}")
    print()
    prf_table("Overall status", overall_pairs, OVERALL_STATUSES)

    print("Confusion (gold -> system), requirement-level:")
    for (g, s), n in sorted(Counter(req_pairs).items()):
        if g != s:
            print(f"  gold={g:<14} system={s:<14} count={n}")


if __name__ == "__main__":
    main()