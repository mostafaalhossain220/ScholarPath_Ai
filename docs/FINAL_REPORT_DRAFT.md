# ScholarPath AI: Final Report (DRAFT)

SE 331 Software Engineering Design Capstone · Section D1 · Batch 41 · Daffodil International University
Mostafa Al Hossain (232-35-220) · Farjana Boby Rea (232-35-360) · Ayesha Siddika (232-35-653)
Supervisor: Md. Mahedi Hasan

> Draft for the team to review. Items marked **[TEAM]** still need to be confirmed or filled in.

## 1. Introduction

Students looking for fully funded Master's scholarships and funded PhD positions must search many official websites, compare requirements by hand and revisit pages to notice changes. ScholarPath AI is a web decision-support tool that brings search, matching, evidence-based eligibility checks, application tracking and change alerts together. It does not predict admission or funding and does not submit applications.

## 2. Requirements and what was built

| ID | Requirement (short) | Status |
|---|---|---|
| FR-01, 02 | Accounts and academic profile | Built, with password reset |
| FR-03 | Opportunity records with source and last-checked date | Built (256 records after `import_data.py`) |
| FR-04 | Search and filters | Built |
| FR-05, 06 | Ranked matches with reasons | Built |
| FR-07, 08 | Official passages, requirement statuses, source links | Built (checks cover degree level, CGPA, IELTS) |
| FR-09 | Mark missing or unclear information | Built |
| FR-10 | PhD research fit | Built |
| FR-11 | Save, track, update status | Built, with per-item tracking switch |
| FR-12 | Recheck sources and detect changes | Built; run by command or external scheduler |
| FR-13 | Email alerts | Built, after each check or weekly; needs SMTP settings |
| FR-14, 15 | Source, timestamp and verification warnings | Built |

## 3. Architecture

Browser → Flask application (routes and services) → SQLite database. Services: matching (keyword and Sentence Transformers, with a TF-IDF fallback), eligibility rules, RAG retrieval over stored page snapshots, answer generation with a local Qwen 2.5 model through Ollama, source monitoring, and SMTP alerts.

### Changes from the proposal

| Proposed | Built | Reason |
|---|---|---|
| React and Tailwind | Jinja templates and Bootstrap | **[TEAM]** |
| FastAPI or Flask | Flask | **[TEAM]** |
| FAISS or Chroma | Embeddings stored in SQLite | **[TEAM]** |
| PostgreSQL, hosted deployment | SQLite, local | **[TEAM]** |
| APScheduler or Celery | Command-line tasks run by a scheduler | **[TEAM]** |
| Admin / source management page (architecture sketch) | Not built | **[TEAM]** |

## 4. Evaluation

All figures below are from the files in `eval/`. **[TEAM]** Rerun them on the final code and data before submitting; the evaluation used 50 opportunities and the collection is now larger.

### 4.1 Ranking (19 of 20 profiles, 50 opportunities)

| K | Method | Precision@K | Recall@K | nDCG@K |
|---|---|---|---|---|
| 3 | Keyword baseline | 0.491 | 0.168 | 0.502 |
| 3 | Semantic | 0.667 | 0.195 | 0.669 |
| 5 | Keyword baseline | 0.463 | 0.232 | 0.495 |
| 5 | Semantic | 0.621 | 0.279 | 0.645 |
| 10 | Keyword baseline | 0.389 | 0.355 | 0.469 |
| 10 | Semantic | 0.605 | 0.641 | 0.704 |

**[TEAM]** `results_full.txt` and `results_light.txt` are identical. Check which matcher produced these numbers before calling them Sentence Transformers results.

### 4.2 Extraction accuracy (stored value against official page, verified labels)

Degree level 50/50 (1.000) · minimum CGPA 49/50 (0.980) · minimum IELTS 34/50 (0.680)

### 4.3 Requirement status

An earlier run (`results_before_fix.txt`, 3000 checks) reported requirement-level accuracy 0.913 and overall status accuracy 0.946 (1000 pairs). **[TEAM]** This run used labels from before verification. Rerun `eval/eval_status.py` and replace these figures.

### 4.4 Evidence correctness (76 reviewed rows)

Strict (correct) 0.447 · lenient (correct or weak) 0.789

### 4.5 Change detection (20 controlled cases)

After the fix: precision 0.909, recall 1.000, F1 0.952.

### 4.6 Research fit

Not evaluated yet: 0 of 40 pairs are labelled. **[TEAM]**

### 4.7 Usability

**[TEAM]** Run the sessions in `docs/USABILITY_TEST_PLAN.md` and report task success and SUS scores. No results are recorded yet.

### 4.8 Automated tests

216 pytest tests passed. **[TEAM]** Update if the code changes.

## 5. Limitations

- Eligibility rules check only degree level, CGPA and IELTS.
- Current degree, graduation status and language-test status are stored but not yet used in matching or eligibility.
- Minimum IELTS extraction is the weakest field, and evidence sentences are often only partly relevant.
- Monitoring cannot read pages that block automated access or need JavaScript.
- The AI assistant uses a small local model and can be wrong; answers must be checked on the official page.
- Source coverage is limited and information can become out of date.

## 6. Ethics and privacy

Only fields needed for the features are collected, profiles are private, passwords are hashed, alerts are opt-in, robots rules are respected, and results link to the official source.

## 7. Future work

Admin page for sources, more eligibility rules, a vector index for a larger collection, hosted deployment with PostgreSQL, and a larger evaluation set.

## 8. Individual contributions

**[TEAM]** Each member confirms their own part.

## References

Sentence Transformers (https://www.sbert.net/), Flask (https://flask.palletsprojects.com/), Ollama (https://ollama.com). **[TEAM]** List the official opportunity sources.
