"""
ScholarPath AI - Retrieval Augmented Generation (RAG).

Indexes official source snapshots into searchable text chunks.
Uses SentenceTransformer embeddings when available and TF-IDF fallback.
"""

import json
import re
import math

from app.services import semantic_matcher


# Chunk settings
CHUNK_SIZE = 900
CHUNK_OVERLAP = 120


def chunk_text(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """Split source text into overlapping, readable chunks."""
    if not text:
        return []

    text = re.sub(r"\s+", " ", text).strip()

    if not text:
        return []

    chunks = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))

        if end < len(text):
            boundary = text.rfind(" ", start, end)
            if boundary > start:
                end = boundary

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        start = max(end - overlap, start + 1)

    return chunks


def _create_embeddings(texts):
    """Create normalized MiniLM embeddings. Return None if unavailable."""
    if not semantic_matcher.HAS_MODEL:
        return None

    try:
        model = semantic_matcher.get_model()

        vectors = model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True
        )

        return vectors.tolist()

    except Exception:
        return None


def index_snapshot(db, snapshot_id):
    """
    Create searchable chunks for one official source snapshot.
    Existing chunks for this snapshot are replaced.
    """
    snapshot = db.execute(
        """
        SELECT id, opportunity_id, content_text
        FROM source_snapshots
        WHERE id = ?
        """,
        (snapshot_id,)
    ).fetchone()

    if snapshot is None:
        return 0

    chunks = chunk_text(snapshot["content_text"])

    db.execute(
        "DELETE FROM source_chunks WHERE snapshot_id = ?",
        (snapshot_id,)
    )

    embeddings = _create_embeddings(chunks)

    for index, chunk in enumerate(chunks):
        embedding = None

        if embeddings is not None:
            embedding = json.dumps(embeddings[index])

        db.execute(
            """
            INSERT INTO source_chunks
                (opportunity_id, snapshot_id, chunk_index,
                 chunk_text, embedding)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                snapshot["opportunity_id"],
                snapshot_id,
                index,
                chunk,
                embedding
            )
        )

    return len(chunks)


def index_all_snapshots(db, opportunity_id=None):
    """Index all existing official snapshots."""
    if opportunity_id is None:
        rows = db.execute(
            "SELECT id FROM source_snapshots ORDER BY id"
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT id FROM source_snapshots
            WHERE opportunity_id = ?
            ORDER BY id
            """,
            (opportunity_id,)
        ).fetchall()

    total = 0

    for row in rows:
        total += index_snapshot(db, row["id"])

    db.commit()
    return total


def _cosine_similarity(a, b):
    """Calculate cosine similarity between two vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0

    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))

    if not norm_a or not norm_b:
        return 0.0

    return dot / (norm_a * norm_b)


def _tfidf_scores(query, documents):
    """Lightweight fallback retrieval when embeddings are unavailable."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            sublinear_tf=True
        )

        matrix = vectorizer.fit_transform([query] + documents)

        scores = cosine_similarity(
            matrix[0:1],
            matrix[1:]
        )[0]

        return [float(score) for score in scores]

    except ValueError:
        return [0.0] * len(documents)


def retrieve_evidence(db, query, top_k=5, opportunity_id=None):
    """
    Retrieve relevant evidence from official source snapshots.

    Each result includes:
    - chunk_text
    - opportunity_id
    - opportunity_title
    - source_url
    - snapshot_id
    - fetched_at
    - similarity_score
    """
    if not query or not query.strip():
        return []

    if opportunity_id is None:
        rows = db.execute(
            """
            SELECT
                c.id,
                c.opportunity_id,
                c.snapshot_id,
                c.chunk_text,
                c.embedding,
                o.title AS opportunity_title,
                o.source_url,
                s.fetched_at
            FROM source_chunks c
            JOIN opportunities o ON o.id = c.opportunity_id
            JOIN source_snapshots s ON s.id = c.snapshot_id
            ORDER BY c.id
            """
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT
                c.id,
                c.opportunity_id,
                c.snapshot_id,
                c.chunk_text,
                c.embedding,
                o.title AS opportunity_title,
                o.source_url,
                s.fetched_at
            FROM source_chunks c
            JOIN opportunities o ON o.id = c.opportunity_id
            JOIN source_snapshots s ON s.id = c.snapshot_id
            WHERE c.opportunity_id = ?
            ORDER BY c.id
            """,
            (opportunity_id,)
        ).fetchall()

    if not rows:
        return []

    documents = [row["chunk_text"] for row in rows]
    scores = None

    # Prefer MiniLM embeddings when stored vectors are available.
    if semantic_matcher.HAS_MODEL:
        try:
            stored_vectors = [
                json.loads(row["embedding"]) if row["embedding"] else None
                for row in rows
            ]

            if all(vector is not None for vector in stored_vectors):
                model = semantic_matcher.get_model()

                query_vector = model.encode(
                    query,
                    convert_to_numpy=True,
                    normalize_embeddings=True
                ).tolist()

                scores = [
                    _cosine_similarity(query_vector, vector)
                    for vector in stored_vectors
                ]

        except Exception:
            scores = None

    # Fallback: calculate TF-IDF similarity.
    if scores is None:
        scores = _tfidf_scores(query, documents)

    results = []

    for row, score in zip(rows, scores):
        results.append({
            "chunk_text": row["chunk_text"],
            "opportunity_id": row["opportunity_id"],
            "opportunity_title": row["opportunity_title"],
            "source_url": row["source_url"],
            "snapshot_id": row["snapshot_id"],
            "fetched_at": row["fetched_at"],
            "similarity_score": round(float(score), 4)
        })

    results.sort(
        key=lambda item: item["similarity_score"],
        reverse=True
    )

    return results[:max(1, int(top_k))]
