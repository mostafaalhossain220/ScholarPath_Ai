from app.services.eligibility import check_eligibility


def make_profile(**overrides):
    profile = {
        "target_degree": "phd",
        "cgpa": "3.6",
        "ielts": "7.0",
    }
    profile.update(overrides)
    return profile


def make_opportunity(**overrides):
    opportunity = {
        "degree_level": "phd",
        "min_cgpa": 3.5,
        "min_ielts": 6.5,
    }
    opportunity.update(overrides)
    return opportunity


def test_all_requirements_satisfied():
    result = check_eligibility(make_profile(), make_opportunity())

    assert result["overall"] == "satisfied"
    assert all(r["status"] == "satisfied" for r in result["requirements"])


def test_low_cgpa_means_not_satisfied():
    result = check_eligibility(
        make_profile(cgpa="3.0"),
        make_opportunity()
    )

    assert result["overall"] == "not_satisfied"
    assert result["requirements"][1]["status"] == "not_satisfied"


def test_missing_ielts_means_needs_verification():
    result = check_eligibility(
        make_profile(ielts=""),
        make_opportunity()
    )

    assert result["overall"] == "needs_verification"
    assert result["requirements"][2]["status"] == "unclear"


def test_missing_opportunity_requirement_means_not_provided():
    result = check_eligibility(
        make_profile(),
        make_opportunity(min_cgpa=None)
    )

    assert result["overall"] == "needs_verification"
    assert result["requirements"][1]["status"] == "not_provided"


def test_degree_mismatch_means_not_satisfied():
    result = check_eligibility(
        make_profile(target_degree="masters"),
        make_opportunity()
    )

    assert result["overall"] == "not_satisfied"
    assert result["requirements"][0]["status"] == "not_satisfied"


def test_missing_target_degree_means_needs_verification():
    result = check_eligibility(
        make_profile(target_degree=""),
        make_opportunity()
    )

    assert result["overall"] == "needs_verification"
    assert result["requirements"][0]["status"] == "unclear"


def test_missing_profile_keys_do_not_crash():
    result = check_eligibility(
        {"target_degree": "phd"},
        make_opportunity()
    )

    assert result["overall"] == "needs_verification"
    assert result["requirements"][1]["status"] == "unclear"
    assert result["requirements"][2]["status"] == "unclear"


def test_missing_opportunity_keys_do_not_crash():
    result = check_eligibility(
        make_profile(),
        {"degree_level": "phd"}
    )

    assert result["overall"] == "needs_verification"
    assert result["requirements"][1]["status"] == "not_provided"
    assert result["requirements"][2]["status"] == "not_provided"
