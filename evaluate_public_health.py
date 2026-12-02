import csv
import math

from app import create_app
from app.db import get_db
from app.services.keyword_matcher import keyword_score
from app.services.ranking import rank_opportunities, student_text
from app.services.semantic_matcher import opportunity_text, semantic_scores

PROFILES = "data/public_health_eval_profiles.csv"
LABELS = "data/public_health_relevance_labels.csv"
KS = (3, 5)

MIN_ID = 68
MAX_ID = 87


def to_number(value):
    value = (value or "").strip()
    return float(value) if value else None


def load_profiles():
    profiles = {}

    with open(PROFILES, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row["cgpa"] = to_number(row["cgpa"])
            row["ielts"] = to_number(row["ielts"])
            profiles[row["profile_id"]] = row

    return profiles


def load_labels():
    labels = {}

    with open(LABELS, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            value = row["relevant"].strip()

            if value in ("0", "1"):
                labels[
                    (row["profile_id"], int(row["opportunity_id"]))
                ] = int(value)

    return labels


def precision_at_k(rels, k):
    return sum(rels[:k]) / k


def recall_at_k(rels, k):
    total = sum(rels)
    return sum(rels[:k]) / total if total else 0.0


def ndcg_at_k(rels, k):
    dcg = sum(
        r / math.log2(i + 2)
        for i, r in enumerate(rels[:k])
    )

    ideal = sorted(rels, reverse=True)

    idcg = sum(
        r / math.log2(i + 2)
        for i, r in enumerate(ideal[:k])
    )

    return dcg / idcg if idcg else 0.0


def main():
    profiles = load_profiles()
    labels = load_labels()

    app = create_app()

    methods = ("keyword", "semantic", "combined")

    scores = {
        name: {
            k: {"P": [], "R": [], "N": []}
            for k in KS
        }
        for name in methods
    }

    with app.app_context():
        rows = get_db().execute(
            """
            SELECT *
            FROM opportunities
            WHERE id BETWEEN ? AND ?
            ORDER BY id
            """,
            (MIN_ID, MAX_ID)
        ).fetchall()

        if len(rows) != 20:
            raise ValueError(
                f"Expected 20 opportunities, found {len(rows)}"
            )

        opportunity_ids = [r["id"] for r in rows]

        print("Public Health opportunities:", len(rows))
        print("Evaluation profiles:", len(profiles))
        print()

        for pid, profile in profiles.items():

            missing = [
                oid for oid in opportunity_ids
                if (pid, oid) not in labels
            ]

            if missing:
                raise ValueError(
                    f"{pid} is missing labels for IDs: {missing}"
                )

            if not any(
                labels[(pid, oid)]
                for oid in opportunity_ids
            ):
                raise ValueError(
                    f"{pid} has no relevant opportunities"
                )

            text = student_text(profile)

            keyword = [
                keyword_score(text, opportunity_text(row))[0]
                for row in rows
            ]

            semantic = semantic_scores(text, rows)

            combined = rank_opportunities(profile, rows)

            orders = {
                "keyword": [
                    row["id"]
                    for _, row in sorted(
                        zip(keyword, rows),
                        key=lambda x: -x[0]
                    )
                ],

                "semantic": [
                    row["id"]
                    for _, row in sorted(
                        zip(semantic, rows),
                        key=lambda x: -x[0]
                    )
                ],

                "combined": [
                    result["opportunity"]["id"]
                    for result in combined
                ],
            }

            for method, order in orders.items():

                rels = [
                    labels[(pid, oid)]
                    for oid in order
                ]

                for k in KS:
                    scores[method][k]["P"].append(
                        precision_at_k(rels, k)
                    )

                    scores[method][k]["R"].append(
                        recall_at_k(rels, k)
                    )

                    scores[method][k]["N"].append(
                        ndcg_at_k(rels, k)
                    )

            print(
                f"{pid}: Relevant labels = "
                f"{sum(labels[(pid, oid)] for oid in opportunity_ids)}"
            )

    print()
    print("Profiles evaluated:", len(profiles))
    print()

    header = "Method".ljust(12)

    for k in KS:
        header += f"P@{k}  R@{k}  nDCG@{k}   "

    print(header)

    for method in methods:
        line = method.ljust(12)

        for k in KS:
            metrics = scores[method][k]

            for metric in ("P", "R", "N"):
                values = metrics[metric]
                average = sum(values) / len(values) if values else 0.0
                line += f"{average:.2f}  "

            line += " "

        print(line)


if __name__ == "__main__":
    main()
