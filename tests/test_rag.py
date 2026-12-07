import json

import pytest

from app.db import get_db
from app.services import rag
from app.services.monitoring import process_page


@pytest.fixture
def db(client, monkeypatch):
    """Use the temporary test database and avoid downloading ML models."""
    monkeypatch.setattr(rag.semantic_matcher, "HAS_MODEL", False)
    monkeypatch.setattr(rag, "_create_embeddings", lambda texts: None)

    with client.application.app_context():
        yield get_db()


def add_snapshot(db, opportunity_id, content, fetched_at="2026-12-03"):
    cursor = db.execute(
        """
        INSERT INTO source_snapshots
            (opportunity_id, content_hash, content_text, fetched_at)
        VALUES (?, ?, ?, ?)
        """,
        (opportunity_id, "test-hash", content, fetched_at),
    )
    db.commit()
    return cursor.lastrowid


# ---------------------------------------------------------------------
# Text chunking
# ---------------------------------------------------------------------

def test_chunk_text_returns_empty_for_empty_input():
    assert rag.chunk_text("") == []
    assert rag.chunk_text(None) == []
    assert rag.chunk_text("   \n\t  ") == []


def test_chunk_text_keeps_short_text_as_one_chunk():
    text = "Official scholarship eligibility requirements."

    assert rag.chunk_text(text) == [text]


def test_chunk_text_normalizes_whitespace():
    text = "Official   scholarship\n\neligibility\t requirements."

    assert rag.chunk_text(text) == [
        "Official scholarship eligibility requirements."
    ]


def test_chunk_text_creates_overlapping_chunks():
    text = " ".join(f"word{i}" for i in range(100))

    chunks = rag.chunk_text(text, chunk_size=100, overlap=20)

    assert len(chunks) > 1
    assert all(chunks)
    assert all(len(chunk) <= 100 for chunk in chunks)

    # Adjacent chunks should share some text.
    assert any(
        word in chunks[0] and word in chunks[1]
        for word in chunks[0].split()
    )


# ---------------------------------------------------------------------
# Snapshot indexing
# ---------------------------------------------------------------------

def test_index_snapshot_returns_zero_for_missing_snapshot(db):
    assert rag.index_snapshot(db, 99999) == 0


def test_index_snapshot_stores_chunks(db):
    content = (
        "The PhD scholarship provides full tuition funding. "
        "Applicants must have a master's degree. "
        "A minimum IELTS score of 6.5 is required. "
    ) * 20

    snapshot_id = add_snapshot(db, 1, content)

    count = rag.index_snapshot(db, snapshot_id)
    db.commit()

    rows = db.execute(
        """
        SELECT opportunity_id, snapshot_id, chunk_index, chunk_text, embedding
        FROM source_chunks
        WHERE snapshot_id = ?
        ORDER BY chunk_index
        """,
        (snapshot_id,),
    ).fetchall()

    assert count > 1
    assert len(rows) == count
    assert all(row["opportunity_id"] == 1 for row in rows)
    assert all(row["snapshot_id"] == snapshot_id for row in rows)
    assert [row["chunk_index"] for row in rows] == list(range(count))
    assert all(row["chunk_text"].strip() for row in rows)
    assert all(row["embedding"] is None for row in rows)


def test_index_snapshot_replaces_existing_chunks_without_duplicates(db):
    snapshot_id = add_snapshot(
        db,
        1,
        "Fully funded PhD scholarship. " * 100,
    )

    first_count = rag.index_snapshot(db, snapshot_id)
    db.commit()

    second_count = rag.index_snapshot(db, snapshot_id)
    db.commit()

    stored_count = db.execute(
        "SELECT COUNT(*) FROM source_chunks WHERE snapshot_id = ?",
        (snapshot_id,),
    ).fetchone()[0]

    assert first_count == second_count
    assert stored_count == second_count


def test_index_all_snapshots_indexes_all_or_one_opportunity(db):
    first = add_snapshot(db, 1, "PhD scholarship funding. " * 60)
    second = add_snapshot(db, 2, "Masters scholarship eligibility. " * 60)

    total = rag.index_all_snapshots(db)

    count_all = db.execute(
        "SELECT COUNT(*) FROM source_chunks"
    ).fetchone()[0]

    assert total == count_all
    assert count_all > 0

    only_first = rag.index_all_snapshots(db, opportunity_id=1)

    first_count = db.execute(
        "SELECT COUNT(*) FROM source_chunks WHERE snapshot_id = ?",
        (first,),
    ).fetchone()[0]

    second_count = db.execute(
        "SELECT COUNT(*) FROM source_chunks WHERE snapshot_id = ?",
        (second,),
    ).fetchone()[0]

    assert only_first == first_count
    assert second_count > 0


# ---------------------------------------------------------------------
# Evidence retrieval
# ---------------------------------------------------------------------

def test_retrieve_evidence_returns_empty_for_blank_query(db):
    assert rag.retrieve_evidence(db, "") == []
    assert rag.retrieve_evidence(db, "   ") == []


def test_retrieve_evidence_returns_empty_without_indexed_chunks(db):
    assert rag.retrieve_evidence(db, "PhD scholarship") == []


def test_retrieve_evidence_returns_source_attribution(db):
    content = (
        "Applicants must have a master's degree and IELTS score of 6.5. "
        "The university provides fully funded PhD scholarships. "
    ) * 15

    snapshot_id = add_snapshot(
        db,
        1,
        content,
        fetched_at="2026-12-03",
    )

    rag.index_snapshot(db, snapshot_id)
    db.commit()

    results = rag.retrieve_evidence(
        db,
        "IELTS score and master's degree requirements",
        opportunity_id=1,
    )

    assert results
    result = results[0]

    assert result["opportunity_id"] == 1
    assert result["opportunity_title"] == "Sample PhD A"
    assert result["source_url"] == "https://example.com"
    assert result["snapshot_id"] == snapshot_id
    assert result["fetched_at"] == "2026-12-03"
    assert result["chunk_text"]
    assert isinstance(result["similarity_score"], float)


def test_retrieve_evidence_respects_top_k(db):
    snapshot_id = add_snapshot(
        db,
        1,
        "PhD scholarship funding eligibility research. " * 100,
    )

    rag.index_snapshot(db, snapshot_id)
    db.commit()

    results = rag.retrieve_evidence(
        db,
        "PhD scholarship funding",
        top_k=2,
    )

    assert len(results) <= 2


def test_retrieve_evidence_filters_by_opportunity(db):
    first_snapshot = add_snapshot(
        db,
        1,
        "PhD scholarship in artificial intelligence. " * 50,
    )
    second_snapshot = add_snapshot(
        db,
        2,
        "Masters scholarship in public health. " * 50,
    )

    rag.index_snapshot(db, first_snapshot)
    rag.index_snapshot(db, second_snapshot)
    db.commit()

    results = rag.retrieve_evidence(
        db,
        "scholarship",
        opportunity_id=2,
    )

    assert results
    assert all(item["opportunity_id"] == 2 for item in results)
    assert all(
        item["opportunity_title"] == "Sample Masters B"
        for item in results
    )


def test_retrieve_evidence_results_are_sorted_by_score(db):
    snapshot_id = add_snapshot(
        db,
        1,
        (
            "The PhD programme requires machine learning and artificial intelligence research. "
            "Applicants need a master's degree. "
            "The university offers a scholarship. "
        ) * 30,
    )

    rag.index_snapshot(db, snapshot_id)
    db.commit()

    results = rag.retrieve_evidence(
        db,
        "machine learning artificial intelligence research",
        top_k=10,
    )

    scores = [item["similarity_score"] for item in results]

    assert scores == sorted(scores, reverse=True)


# ---------------------------------------------------------------------
# Automatic indexing from monitoring
# ---------------------------------------------------------------------

def test_monitoring_automatically_indexes_new_snapshot(db):
    page_lines = [
        "PhD in Data Science",
        "The university offers fully funded doctoral positions.",
        "Applicants must hold a master's degree.",
        "A minimum IELTS score of 6.5 is required.",
        "Application deadline: 15 January 2027.",
        "Successful candidates receive a monthly stipend.",
    ]

    outcome, changes = process_page(db, 1, page_lines)

    snapshot = db.execute(
        """
        SELECT id
        FROM source_snapshots
        WHERE opportunity_id = 1
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()

    assert outcome == "baseline"
    assert changes == 0
    assert snapshot is not None

    chunk_count = db.execute(
        "SELECT COUNT(*) FROM source_chunks WHERE snapshot_id = ?",
        (snapshot["id"],),
    ).fetchone()[0]

    assert chunk_count > 0

    evidence = rag.retrieve_evidence(
        db,
        "IELTS score and master's degree",
        opportunity_id=1,
    )

    assert evidence
    assert evidence[0]["snapshot_id"] == snapshot["id"]


def test_monitoring_reindexes_changed_snapshot(db):
    original_page = [
        "PhD in Computer Science",
        "The university offers doctoral scholarships.",
        "Applicants must hold a master's degree.",
        "A minimum IELTS score of 6.5 is required.",
        "Application deadline: 15 January 2027.",
        "Successful candidates receive a monthly stipend.",
    ]

    changed_page = [
        "PhD in Computer Science",
        "The university offers doctoral scholarships.",
        "Applicants must hold a master's degree.",
        "A minimum IELTS score of 7.0 is required.",
        "Application deadline: 15 January 2027.",
        "Successful candidates receive a monthly stipend.",
    ]

    first_outcome, _ = process_page(db, 1, original_page)
    second_outcome, _ = process_page(db, 1, changed_page)

    snapshots = db.execute(
        """
        SELECT id
        FROM source_snapshots
        WHERE opportunity_id = 1
        ORDER BY id
        """
    ).fetchall()

    assert first_outcome == "baseline"
    assert second_outcome == "changed"
    assert len(snapshots) == 2

    for snapshot in snapshots:
        count = db.execute(
            "SELECT COUNT(*) FROM source_chunks WHERE snapshot_id = ?",
            (snapshot["id"],),
        ).fetchone()[0]
        assert count > 0


def test_retrieve_evidence_uses_only_latest_snapshot(db):
    old_snapshot_id = add_snapshot(
        db,
        1,
        "Old requirement: IELTS score must be 6.5.",
        fetched_at="2026-12-03",
    )
    latest_snapshot_id = add_snapshot(
        db,
        1,
        "Updated requirement: IELTS score must be 7.0.",
        fetched_at="2026-12-04",
    )

    rag.index_snapshot(db, old_snapshot_id)
    rag.index_snapshot(db, latest_snapshot_id)

    evidence = rag.retrieve_evidence(
        db,
        "IELTS score requirement",
        top_k=5,
        opportunity_id=1,
    )

    assert evidence
    assert all(
        item["snapshot_id"] == latest_snapshot_id
        for item in evidence
    )

    old_chunks = db.execute(
        "SELECT COUNT(*) FROM source_chunks WHERE snapshot_id = ?",
        (old_snapshot_id,),
    ).fetchone()[0]

    assert old_chunks > 0
