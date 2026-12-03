from app.services.eligibility import check_eligibility
from app.services.evidence import get_evidence
from app.services.keyword_matcher import keyword_score
from app.services.research_fit import get_research_fit
from app.services.semantic_matcher import HAS_MODEL, semantic_scores
from app.services.rag import retrieve_evidence

SEMANTIC_WEIGHT = 0.8
COUNTRY_WEIGHT = 0.2


def split_list(text):
    """'UK; USA' -> ['uk', 'usa']"""
    return [
        p.strip().lower()
        for p in (text or "").replace(",", ";").split(";")
        if p.strip()
    ]


def strength_label(score):
    """Return a rough similarity label."""
    strong, moderate = (0.45, 0.30) if HAS_MODEL else (0.20, 0.10)

    if score >= strong:
        return "strong"
    if score >= moderate:
        return "moderate"
    return "weak"


def student_text(profile):
    parts = [
        profile.get("research_interests"),
        profile.get("field"),
        profile.get("skills"),
    ]
    return ". ".join(
        p.strip() for p in parts if p and p.strip()
    )


def build_rag_query(profile, opportunity):
    """Build a focused query for official opportunity evidence."""
    parts = [
        student_text(profile),
        opportunity["title"],
        opportunity["field"],
        opportunity["description"],
        opportunity["requirements_text"],
        "eligibility admission requirements academic criteria "
        "funding scholarship deadline application",
    ]

    return " ".join(
        str(part).strip()
        for part in parts
        if part and str(part).strip()
    )


def rank_opportunities(
    profile,
    opportunities,
    with_evidence=False,
    evidence_top=10,
    db=None,
    rag_top=3,
):
    """Rank opportunities and optionally attach supporting evidence.

    RAG evidence comes from stored official website snapshots.
    It is displayed separately and does not change eligibility or ranking.
    """
    profile = dict(profile)
    opportunities = list(opportunities)

    text = student_text(profile)
    semantic = semantic_scores(text, opportunities)
    preferred = split_list(profile.get("preferred_countries"))

    results = []

    for opp, sem in zip(opportunities, semantic):
        opp_text = " ".join(
            p for p in [
                opp["title"],
                opp["field"],
                opp["description"],
            ]
            if p
        )

        kw, matched = keyword_score(text, opp_text)

        opp_country = (opp["country"] or "").lower()
        country_hit = [
            country for country in preferred
            if country in opp_country
        ]

        eligibility = check_eligibility(profile, opp)

        final = (
            SEMANTIC_WEIGHT * sem
            + COUNTRY_WEIGHT * (1.0 if country_hit else 0.0)
        )

        reasons = []

        if text:
            reasons.append(
                f"Research interest similarity is "
                f"{strength_label(sem)} ({sem:.2f})."
            )
        else:
            reasons.append(
                "Add research interests or a field to your profile "
                "to get similarity scores."
            )

        if matched:
            reasons.append(
                "Shared keywords: " + ", ".join(matched) + "."
            )

        if country_hit:
            reasons.append(
                "Located in a country you prefer: "
                + ", ".join(country_hit) + "."
            )

        results.append({
            "opportunity": opp,
            "semantic": sem,
            "keyword": kw,
            "final_score": final,
            "country_hit": country_hit,
            "eligibility": eligibility,
            "reasons": reasons,
            "evidence": None,
            "rag_evidence": [],
            "research_fit": None,
        })

    results.sort(
        key=lambda r: (
            r["eligibility"]["overall"] != "not_satisfied",
            r["final_score"],
        ),
        reverse=True,
    )

    if with_evidence:
        for result in results[:evidence_top]:
            opportunity = result["opportunity"]

            # Existing evidence from stored opportunity descriptions.
            evidence = get_evidence(opportunity)
            result["evidence"] = evidence

            for requirement in result["eligibility"]["requirements"]:
                requirement["evidence"] = evidence.get(
                    requirement["requirement"]
                )

            # Official website evidence from RAG snapshots.
            if db is not None:
                query = build_rag_query(profile, opportunity)

                try:
                    result["rag_evidence"] = retrieve_evidence(
                        db,
                        query,
                        top_k=rag_top,
                        opportunity_id=opportunity["id"],
                    )
                except Exception:
                    # RAG failure must not break the matching page.
                    result["rag_evidence"] = []

            if opportunity["degree_level"] == "phd":
                result["research_fit"] = get_research_fit(
                    profile,
                    opportunity,
                )

    return results
