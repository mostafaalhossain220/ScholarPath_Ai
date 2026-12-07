import json

from app.services import generation


def sample_evidence():
    return [
        {
            "opportunity_id": 1,
            "opportunity_title": "PhD in Computer Science",
            "source_url": "https://example.edu/phd",
            "snapshot_id": 10,
            "fetched_at": "2026-12-04",
            "similarity_score": 0.85,
            "chunk_text": (
                "Applicants must have a master's degree. "
                "The minimum IELTS score is 7.0."
            ),
        }
    ]


def test_empty_question_returns_invalid_question():
    result = generation.generate_grounded_answer("", sample_evidence())

    assert result["status"] == "invalid_question"
    assert result["sources"] == []


def test_empty_evidence_returns_insufficient_evidence():
    result = generation.generate_grounded_answer(
        "What is the IELTS requirement?",
        [],
    )

    assert result["status"] == "insufficient_evidence"
    assert result["sources"] == []


def test_zero_similarity_returns_insufficient_evidence():
    evidence = sample_evidence()
    evidence[0]["similarity_score"] = 0

    result = generation.generate_grounded_answer(
        "What is the IELTS requirement?",
        evidence,
    )

    assert result["status"] == "insufficient_evidence"


def test_prompt_includes_source_labels_and_grounding_rules():
    sources = generation._prepare_sources(sample_evidence())
    prompt = generation._build_prompt(
        "What is the IELTS requirement?",
        sources,
    )

    assert "[S1]" in prompt
    assert "Answer using ONLY the supplied source passages." in prompt
    assert "Never invent a source label or URL." in prompt


def test_successful_answer_returns_source_metadata(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "response": "The minimum IELTS score is 7.0 [S1]."
            }).encode("utf-8")

    monkeypatch.setattr(
        generation,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(),
    )

    result = generation.generate_grounded_answer(
        "What is the IELTS requirement?",
        sample_evidence(),
    )

    assert result["status"] == "ok"
    assert "[S1]" in result["answer"]
    assert len(result["sources"]) == 1
    assert result["sources"][0]["source_url"] == "https://example.edu/phd"
    assert result["sources"][0]["snapshot_id"] == 10
    assert "passage" not in result["sources"][0]


def test_invalid_source_labels_are_removed(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "response": "The program is available [S9]. IELTS is 7.0 [S1]."
            }).encode("utf-8")

    monkeypatch.setattr(
        generation,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(),
    )

    result = generation.generate_grounded_answer(
        "What are the requirements?",
        sample_evidence(),
    )

    assert result["status"] == "ok"
    assert "[S1]" in result["answer"]
    assert "[S9]" not in result["answer"]


def test_answer_without_valid_citation_is_not_grounded(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "response": "The minimum IELTS score is 7.0."
            }).encode("utf-8")

    monkeypatch.setattr(
        generation,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(),
    )

    result = generation.generate_grounded_answer(
        "What is the IELTS requirement?",
        sample_evidence(),
    )

    assert result["status"] == "uncited_answer"
    assert "[S1]" not in result["answer"]
    assert len(result["sources"]) == 1

def test_unsupported_ielts_score_is_not_marked_grounded(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "response": "The minimum IELTS score is 8.0 [S1]."
            }).encode("utf-8")

    monkeypatch.setattr(
        generation,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(),
    )

    result = generation.generate_grounded_answer(
        "What is the IELTS requirement?",
        sample_evidence(),
    )

    assert result["status"] == "needs_review"
    assert len(result["sources"]) == 1

def _generate_with_fake_answer(monkeypatch, answer, evidence=None):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"response": answer}).encode("utf-8")

    monkeypatch.setattr(
        generation,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(),
    )

    return generation.generate_grounded_answer(
        "Check the opportunity requirements.",
        evidence if evidence is not None else sample_evidence(),
    )


def test_correct_ielts_score_remains_grounded(monkeypatch):
    result = _generate_with_fake_answer(
        monkeypatch,
        "The minimum IELTS score is 7.0 [S1].",
    )

    assert result["status"] == "ok"


def test_unsupported_cgpa_is_marked_for_review(monkeypatch):
    evidence = sample_evidence()
    evidence[0]["chunk_text"] = "The minimum CGPA requirement is 3.5."

    result = _generate_with_fake_answer(
        monkeypatch,
        "The minimum CGPA requirement is 3.8 [S1].",
        evidence,
    )

    assert result["status"] == "needs_review"


def test_unsupported_funding_amount_is_marked_for_review(monkeypatch):
    evidence = sample_evidence()
    evidence[0]["chunk_text"] = (
        "The scholarship provides a stipend of USD 1,000 per month."
    )

    result = _generate_with_fake_answer(
        monkeypatch,
        "The scholarship provides USD 2,000 per month [S1].",
        evidence,
    )

    assert result["status"] == "needs_review"


def test_uncited_critical_numeric_claim_is_marked_for_review(monkeypatch):
    result = _generate_with_fake_answer(
        monkeypatch,
        (
            "The minimum IELTS score is 8.0. "
            "Applicants must have a master's degree [S1]."
        ),
    )

    assert result["status"] == "needs_review"


def test_ielts_value_cannot_be_borrowed_from_cgpa_requirement(monkeypatch):
    evidence = sample_evidence()
    evidence[0]["chunk_text"] = (
        "The minimum IELTS score is 7.0. "
        "The minimum CGPA requirement is 3.5."
    )

    result = _generate_with_fake_answer(
        monkeypatch,
        "The minimum IELTS score is 3.5 [S1].",
        evidence,
    )

    assert result["status"] == "needs_review"


def test_toefl_value_cannot_be_borrowed_from_ielts_requirement(monkeypatch):
    evidence = sample_evidence()
    evidence[0]["chunk_text"] = (
        "The minimum TOEFL score is 100. "
        "The minimum IELTS score is 7.0."
    )

    result = _generate_with_fake_answer(
        monkeypatch,
        "The minimum TOEFL score is 7.0 [S1].",
        evidence,
    )

    assert result["status"] == "needs_review"


def test_cgpa_value_cannot_be_borrowed_from_gpa_requirement(monkeypatch):
    evidence = sample_evidence()
    evidence[0]["chunk_text"] = (
        "The minimum CGPA requirement is 3.5. "
        "The minimum GPA requirement is 3.0."
    )

    result = _generate_with_fake_answer(
        monkeypatch,
        "The minimum CGPA requirement is 3.0 [S1].",
        evidence,
    )

    assert result["status"] == "needs_review"


def test_deadline_cannot_borrow_another_date_from_source(monkeypatch):
    evidence = sample_evidence()
    evidence[0]["chunk_text"] = (
        "Application deadline: 15 January 2027. "
        "Orientation begins on 20 January 2027."
    )

    result = _generate_with_fake_answer(
        monkeypatch,
        "The application deadline is 20 January 2027 [S1].",
        evidence,
    )

    assert result["status"] == "needs_review"


def test_funding_currency_must_match_source(monkeypatch):
    evidence = sample_evidence()
    evidence[0]["chunk_text"] = (
        "The scholarship provides USD 1,000 per month."
    )

    result = _generate_with_fake_answer(
        monkeypatch,
        "The scholarship provides EUR 1,000 per month [S1].",
        evidence,
    )

    assert result["status"] == "needs_review"


def test_funding_period_must_match_source(monkeypatch):
    evidence = sample_evidence()
    evidence[0]["chunk_text"] = (
        "The scholarship provides USD 1,000 per month."
    )

    result = _generate_with_fake_answer(
        monkeypatch,
        "The scholarship provides USD 1,000 per year [S1].",
        evidence,
    )

    assert result["status"] == "needs_review"
