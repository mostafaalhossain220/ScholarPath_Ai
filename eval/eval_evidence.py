import csv
from collections import Counter, defaultdict
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "data" / "evidence_review.csv"

with open(PATH, newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

verdicts = sorted({r["verdict"] for r in rows})
print(f"Rows: {len(rows)}")
print(f"Verdict values found: {verdicts}\n")


def summarize(title, groups):
    print(title)
    header = f"{'group':<18}{'n':>5}{'ok':>7}{'weak':>7}{'other':>7}{'strict':>9}{'lenient':>9}"
    print(header)
    for name, items in sorted(groups.items()):
        c = Counter(r["verdict"] for r in items)
        n = len(items)
        ok, weak = c.get("ok", 0), c.get("weak", 0)
        other = n - ok - weak
        print(f"{name:<18}{n:>5}{ok:>7}{weak:>7}{other:>7}{ok / n:>9.3f}{(ok + weak) / n:>9.3f}")
    print()


by_method = defaultdict(list)
by_req = defaultdict(list)
for r in rows:
    by_method[r["method"]].append(r)
    by_req[r["requirement"]].append(r)

summarize("By method", by_method)
summarize("By requirement", by_req)
summarize("Overall", {"all": rows})

print("strict  = ok / total            (evidence correctness)")
print("lenient = (ok + weak) / total")
print("unsupported-evidence rate (strict) = 1 - strict")

# ---- unsupported-claim rate with 95% Wilson interval ----
from math import sqrt

def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / d, (c + m) / d)

def rates(title, groups):
    print(title)
    print(f"{'group':<18}{'n':>5}{'unsupported':>13}{'rate':>8}{'95% CI':>18}{'weak rate':>11}")
    for name, items in sorted(groups.items()):
        n = len(items)
        c = Counter(r["verdict"] for r in items)
        weak = c.get("weak", 0)
        bad = n - c.get("ok", 0) - weak
        lo, hi = wilson(bad, n)
        print(f"{name:<18}{n:>5}{bad:>13}{bad / n:>8.3f}{f'[{lo:.3f}, {hi:.3f}]':>18}{weak / n:>11.3f}")
    print()

print("\n=== Unsupported-claim rate (verdict not ok and not weak) ===")
rates("By method", by_method)
rates("By requirement", by_req)
rates("Overall", {"all": rows})
