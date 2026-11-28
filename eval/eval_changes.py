import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.monitoring import classify_changes, extract_lines


def page(*lines, footer="© 2026 Example University. All rights reserved.", nav="Home | Study | Apply"):
    body = "".join(f"<p>{l}</p>" for l in lines)
    return f"<html><head><title>x</title></head><body><nav>{nav}</nav><main>{body}</main><footer>{footer}</footer></body></html>"


BASE = ["MSc Artificial Intelligence",
        "Applicants should hold a bachelor's degree in computer science or a related field.",
        "Application deadline: 15 January 2027.",
        "The scholarship covers full tuition fees and a monthly stipend.",
        "Applications are now open."]


def variant(**repl):
    """Copy BASE, replacing lines by index: variant(**{"2": "new line"})."""
    out = list(BASE)
    for k, v in repl.items():
        out[int(k[1:])] = v
    return out

# (name, old_html, new_html, gold_categories)  -- empty set = no meaningful change
CASES = [
    ("deadline date changed", page(*BASE), page(*variant(l2="Application deadline: 1 February 2027.")), {"deadline"}),
    ("deadline wording 'close on'", page("Applications close on 30 November 2026.", "Fees apply."), page("Applications close on 15 December 2026.", "Fees apply."), {"deadline"}),
    ("IELTS raised", page("Applicants need an IELTS score of at least 6.5.", "Contact us."), page("Applicants need an IELTS score of at least 7.0.", "Contact us."), {"eligibility"}),
    ("GPA raised", page("A minimum GPA of 3.0 is required.", "Contact us."), page("A minimum GPA of 3.3 is required.", "Contact us."), {"eligibility"}),
    ("funding reduced", page(*BASE), page(*variant(l3="The scholarship covers 50% of tuition fees.")), {"funding"}),
    ("stipend amount changed", page("Stipend: £19,000 per year.", "Contact us."), page("Stipend: £20,500 per year.", "Contact us."), {"funding"}),
    ("status open -> closed", page(*BASE), page(*variant(l4="Applications are now closed.")), {"status"}),
    ("status label", page("Status: Open", "Contact us."), page("Status: Closed", "Contact us."), {"status"}),
    ("new eligibility line", page(*BASE), page(*BASE, "Applicants must have at least two years of work experience."), {"eligibility"}),
    ("deadline + funding together", page(*BASE), page(*variant(l2="Application deadline: 1 March 2027.", l3="The scholarship covers 25% of tuition fees.")), {"deadline", "funding"}),
    ("no change", page(*BASE), page(*BASE), set()),
    ("footer year changed", page(*BASE), page(*BASE, footer="© 2027 Example University. All rights reserved."), set()),
    ("'Last updated' line changed", page(*BASE, "Last updated: 3 March 2026"), page(*BASE, "Last updated: 20 November 2026"), set()),
    ("nav menu changed", page(*BASE), page(*BASE, nav="Home | Study | Apply | News | Alumni"), set()),
    ("cookie line changed", page("Cookie settings", *BASE), page("Manage cookie preferences", *BASE), set()),
    ("unrelated blog blurb added", page(*BASE), page(*BASE, "Read our latest blog post about campus life."), set()),
    ("typo fixed", page("Our programe covers machine learning.", "Contact us."), page("Our programme covers machine learning.", "Contact us."), set()),
    ("reworded, same meaning", page(*BASE), page(*variant(l1="A bachelor's degree in computer science or a related field is expected of applicants.")), set()),
    ("description rewritten (no policy info)",
     page("The campus has modern labs.", "Students enjoy a vibrant community.", "Our city is a great place to live.", "Contact us."),
     page("Our labs are state of the art.", "The student community is lively.", "The city offers a high quality of life.", "Contact us."), set()),
    ("extra whitespace only", page(*BASE), page(*variant(l2="Application   deadline:  15 January 2027.")), set()),
]


def run(old_html, new_html):
    ch = classify_changes(extract_lines(old_html), extract_lines(new_html))
    meaningful = {c["change_type"] for c in ch if c["change_type"] != "other"}
    review = any(c["change_type"] == "other" for c in ch)
    return meaningful, review


tp = fp = fn = tn = 0
ctp = cfp = cfn = 0
review_on_noise = 0
fails = []
for name, old, new, gold in CASES:
    pred, review = run(old, new)
    g, p = bool(gold), bool(pred)
    if g and p: tp += 1
    elif g and not p: fn += 1
    elif not g and p: fp += 1
    else: tn += 1
    if not g and review:
        review_on_noise += 1
    ctp += len(gold & pred); cfp += len(pred - gold); cfn += len(gold - pred)
    if pred != gold:
        fails.append((name, sorted(gold), sorted(pred), review))


def prf(a, b, c):
    p = a / (a + b) if a + b else 0.0
    r = a / (a + c) if a + c else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f

print(f"Cases: {len(CASES)}  (meaningful: {tp + fn}, noise: {tn + fp})")
print(f"Case level   TP={tp} FP={fp} FN={fn} TN={tn}")
p, r, f = prf(tp, fp, fn)
print(f"  precision={p:.3f}  recall={r:.3f}  F1={f:.3f}")
p, r, f = prf(ctp, cfp, cfn)
print(f"Category level (case x category)  TP={ctp} FP={cfp} FN={cfn}")
print(f"  precision={p:.3f}  recall={r:.3f}  F1={f:.3f}")
print(f"Noise cases routed to manual review ('other'): {review_on_noise}")
print()
if fails:
    print("Mismatches:")
    for name, g, p, rv in fails:
        print(f"  - {name}: gold={g} system={p} review_flag={rv}")
else:
    print("No mismatches.")
