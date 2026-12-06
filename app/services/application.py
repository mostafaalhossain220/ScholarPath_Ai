"""Application checklist for one opportunity.

ScholarPath does not submit applications for the student. This builds a short
"what to prepare" list from the opportunity's own data and requirement text, so
the student can work through it and then apply on the official page.
"""


def _mentions(text, *words):
    text = (text or "").lower()
    return any(word in text for word in words)


def build_checklist(opportunity):
    """Return a list of {"key", "label", "note"} items for an opportunity row/dict."""
    text = " ".join(str(opportunity[k] or "") for k in ("requirements_text", "description", "title"))
    is_phd = opportunity["degree_level"] and "phd" in opportunity["degree_level"]
    items = [
        {"key": "read", "label": "Read the official page and requirements",
         "note": "Details may have changed since they were collected."},
        {"key": "transcripts", "label": "Academic transcripts and degree certificates",
         "note": "Official or attested copies are often required."},
        {"key": "cv", "label": "Updated CV", "note": ""},
    ]
    if opportunity["min_cgpa"] is not None:
        items.append({"key": "cgpa", "label": f"Check your CGPA against the minimum ({opportunity['min_cgpa']})",
                      "note": "Confirm the scale the provider uses."})
    if opportunity["min_ielts"] is not None or _mentions(text, "ielts", "toefl", "english"):
        note = f"Minimum IELTS stated: {opportunity['min_ielts']}." if opportunity["min_ielts"] is not None else ""
        items.append({"key": "english", "label": "English test result (IELTS/TOEFL) or exemption",
                      "note": note})
    items.append({"key": "sop", "label": "Statement of purpose / motivation letter",
                  "note": ""})
    if is_phd or _mentions(text, "research proposal", "research statement"):
        items.append({"key": "proposal", "label": "Research proposal or research statement",
                      "note": "Match your interests to the project or supervisor."})
    if is_phd or _mentions(text, "recommendation", "reference", "referee"):
        items.append({"key": "refs", "label": "Recommendation letters / referees",
                      "note": "Ask referees early."})
    items.append({"key": "passport", "label": "Passport copy", "note": ""})
    if _mentions(text, "work experience", "professional experience"):
        items.append({"key": "work", "label": "Proof of work experience", "note": ""})
    items.append({"key": "submit", "label": "Submit on the official site before the deadline",
                  "note": f"Deadline: {opportunity['deadline']}." if opportunity["deadline"] else
                          "No deadline is listed; check the official page."})
    return items
