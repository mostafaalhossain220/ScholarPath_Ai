# ScholarPath AI

**Intelligent Scholarship and Funded PhD Matching**: a decision-support web app that helps students find fully funded Master's scholarships and funded PhD positions, check their eligibility requirement by requirement, and track applications.

> SE 331 Software Engineering Design Capstone · Section D1 · Batch 41 · Daffodil International University
> Team: Mostafa Al Hossain (232-35-220) · Farjana Boby Rea (232-35-360) · Ayesha Siddika (232-35-653)
> Supervisor: Md. Mahedi Hasan, Senior Lecturer, Department of Software Engineering

ScholarPath AI is advisory only. It does **not** predict admission or funding, and it does not submit applications. Users must always confirm details on the official provider page.

---

## Features (current prototype)

| Area | What it does |
|---|---|
| **Accounts** | Register, log in, log out. Passwords are hashed, forms are CSRF-protected, sessions are hardened. |
| **Academic profile** | Target degree, field, CGPA (4.0 scale), IELTS, preferred countries, funding need, skills, research interests. |
| **Student dashboard** | Profile-completeness ring, count of possible matches, saved/tracked count, deadlines in the next 60 days, top 3 picks for the profile, tracker summary. |
| **Find opportunities** | Keyword search and filters for degree, country, field, funding (any / fully funded / funding details listed) and deadline. Cards show provider, funding, deadline, source website and last-checked date, with a reminder to confirm on the official page. |
| **Opportunity & evidence screen** | Full details, a requirement-by-requirement **eligibility check** (Satisfied / Not satisfied / Unclear / Not provided), the official requirement text as evidence, the source URL, last-checked date and a verification warning. |
| **AI matching** | Ranks opportunities with Sentence Transformers semantic similarity plus a keyword baseline. If `sentence-transformers` is not installed, a light TF-IDF (scikit-learn) fallback is used. Each result shows supporting evidence sentences and the source link. |
| **PhD research fit** | For PhD opportunities, compares the student's research interests and skills with the advertised project text: shared terms, matching skills, the most related project sentences and a strong / moderate / weak label. Shown on the match list and on each PhD detail page. |
| **CV upload** | Upload a PDF/DOCX/TXT CV; the app extracts profile fields for the student to review, then shows matches based on the CV. |
| **Source monitoring** | `flask --app run check-sources` re-downloads the official pages (respecting robots.txt), compares them with the stored copy and records deadline / eligibility / funding / status changes. Changes on saved opportunities are listed on the **Updates** page and on each detail page. |
| **Saved & tracking** | Save opportunities, set status (saved / preparing / applied / dropped) and keep notes. Each tracked item shows when its official page was last checked and how many changes were detected, linking to the details. |
| **Email alerts** | `/alerts/` page (also in the navbar) to switch on email digests for changes on saved opportunities and new matching opportunities, plus a test email. See *Email alerts and scheduled monitoring* below. |
| **University directory** | `/universities/` lists 10,000+ universities in 200 countries with their official websites. Choose a country or search by name; cards link to verified opportunities when ScholarPath has them. It is a directory, not a scholarship list. Data: `data/universities.csv` (from the MIT-licensed Hipo university-domains-list), loaded with `python import_universities.py`. |
| **UI** | Light and night mode, soft animated sakura background, scroll-reveal and count-up animations. Respects the system "reduce motion" setting. |
| **Smooth navigation** | Main pages are preloaded in the background; clicking a link or applying filters swaps only the content area with a fade (`app/static/js/nav.js`), with no full page reload. Forms that change data still do a normal load. |

### Not built yet
- Full RAG with a vector index (FAISS/Chroma) and an LLM. Evidence is currently retrieved by keyword/semantic sentence ranking over the stored official text, without an LLM.
- Admin / source management page (source configuration, parser failures, review of uncertain changes).
- Hosted deployment with PostgreSQL.

---

## Tech stack

- **Backend:** Python 3, Flask 3, SQLite (`instance/scholarpath.db`)
- **Frontend:** Jinja2 templates, Bootstrap 5.3, Bootstrap Icons, Flatpickr, custom CSS/JS
- **AI:** `sentence-transformers` (model `all-MiniLM-L6-v2`, optional, see `requirements-full.txt`), scikit-learn TF-IDF fallback, `pypdf` for CV parsing
- **Email:** SMTP (settings in `.env`)
- **Testing:** pytest

---

## Run it locally

```bash
# 1. Get the code
git clone https://github.com/mostafaalhossain220/ScholarPath_Ai.git
cd ScholarPath_Ai

# 2. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements-dev.txt
#   For the full semantic model also run: pip install -r requirements-full.txt
#   (sentence-transformers pulls in PyTorch and is large). Without it the app
#   uses a lighter TF-IDF matcher.

# 4. Create a .env file with a secret key (required)
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))" > .env

# 5. Create the database tables and load the opportunity data
flask --app run init-db
python import_data.py

# 6. Start the development server
python run.py
```

Then open **http://127.0.0.1:5000**, create an account, fill in **My profile**, and open the dashboard.

`.env`, `instance/` and `*.db` are git-ignored, so each developer has their own local database and secret.

For a step-by-step guide for students, see [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md).

---

## Run the tests

```bash
python -m pytest -q
```

Tests use a temporary database, so they never touch your local data. `tests/test_matching_optional.py` checks that the app still starts when `sentence-transformers` is missing.

The root scripts `compare_test.py`, `ranking_test.py`, `embedding_test.py` and `semantic_db_test.py` are manual experiments for the matching model. They are not part of the pytest suite and need `sentence-transformers`.

---

## Project structure

```
ScholarPath_Ai/
├── run.py                    # Entry point: python run.py
├── import_data.py            # Load / update data/opportunities.csv into SQLite
├── data/opportunities.csv    # Curated, manually verified opportunities
├── app/
│   ├── __init__.py           # App factory, security headers, error pages, dashboard route
│   ├── db.py                 # SQLite connection + `flask init-db`
│   ├── schema.sql            # users, profiles, opportunities, saved items, source snapshots/checks/changes, alert prefs/log
│   ├── routes/               # auth, profile, opportunities, saved, matching, cv, changes, alerts
│   ├── services/
│   │   ├── dashboard.py      # Dashboard stats, deadlines, top picks
│   │   ├── eligibility.py    # Rule-based requirement checks (degree, CGPA, IELTS)
│   │   ├── evidence.py       # Supporting evidence sentences for each requirement
│   │   ├── keyword_matcher.py / semantic_matcher.py / ranking.py
│   │   ├── research_fit.py   # PhD research-fit comparison
│   │   ├── cv_parser.py / cv_matching.py
│   │   ├── monitoring.py     # Source re-checks and change detection
│   │   ├── alerts.py         # Email alert digests
│   │   └── countries.py
│   ├── templates/            # Jinja pages (base, dashboard, auth, profile, opportunities, matching, cv, changes, alerts, saved)
│   └── static/               # css/style.css, js/main.js, js/nav.js, js/sakura.js, img/
├── eval/                     # Evaluation scripts, gold labels and saved results
├── docs/                     # User guide and usability test plan
└── tests/                    # pytest suite
```

---

## How the eligibility check works

For each opportunity, `app/services/eligibility.py` compares the student's profile with the values stored for that opportunity:

| Requirement | Satisfied | Not satisfied | Unclear | Not provided |
|---|---|---|---|---|
| Degree level | Profile target degree matches | Different degree | Profile has no target degree | Opportunity has no degree level |
| CGPA | Profile ≥ minimum | Profile < minimum | Profile has no CGPA | Opportunity states no minimum |
| IELTS | Profile ≥ minimum | Profile < minimum | Profile has no IELTS | Opportunity states no minimum |

The overall result is **Not satisfied** if any check fails, **Needs verification** if any check is unclear or not provided, and otherwise **Meets the listed checks**. Missing information is never guessed. The official requirement text and the source link are shown next to the result so the student can verify it.

---

## Adding opportunities

Edit `data/opportunities.csv` (columns: `title, provider, type, degree_level, field, country, funding, min_cgpa, min_ielts, deadline, description, requirements_text, source_url, last_checked`) and run `python import_data.py` again. Existing rows (same title + provider + degree level) are updated, and new rows are inserted. Dates are accepted as `YYYY-MM-DD` or `M/D/YYYY`.

Only collect data from official sources, and respect each site's terms, robots rules and rate limits.

---

## Limitations

- Eligibility currently checks only degree level, CGPA and IELTS. Other conditions (nationality, work experience, documents) appear only as the official text.
- The opportunity collection is a small, manually verified set. Information can change after the last-checked date.
- Match scores show relevance, not admission probability.
- Research-fit labels use thresholds that are assumptions, not tuned values; in light (TF-IDF) mode only shared terms and skills are shown.

---

## Source monitoring (change detection)

```bash
# one-time: add the new tables to an existing database (safe, keeps your data)
flask --app run init-db

# check every opportunity (waits 2 s between different websites)
flask --app run check-sources

# only opportunities that some user has saved / one opportunity by id
flask --app run check-sources --saved-only
flask --app run check-sources --id 5
```

* The first run only stores a **baseline** copy of each page. Changes can be detected from the second run on.
* Pages that cannot be read (blocked by robots.txt, network error, JavaScript-only page) are logged in `source_checks` and shown as "could not read the page".
* Uncategorised changes are marked **Needs manual review**. Detections are advisory, so always confirm on the official page.
* To run it automatically, schedule the same command (cron, or a PythonAnywhere *Scheduled task*), e.g. once a day.


---

## Email alerts and scheduled monitoring

Students switch alerts on at **/alerts/** (off by default). They can receive (a) changes found on the official pages of opportunities they saved and (b) new opportunities, added after they switched it on, that match their profile. One digest email per student; an item is never emailed twice; failed sends are retried on the next run.

```bash
flask --app run init-db                 # one-time: adds alert_preferences and alert_log (and the universities table)
python import_universities.py           # one-time: loads the university directory
flask --app run send-alerts --dry-run   # show the emails without sending
flask --app run send-alerts             # send waiting alerts
flask --app run monitor-cycle           # check pages, then send alerts (use in a scheduler)
flask --app run monitor-loop --every-minutes 1440   # repeat by itself until Ctrl+C
```

Email settings go in `.env` (see `.env.example`): `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY` (`starttls`, `ssl` or `none`), `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`, `APP_BASE_URL`. For Gmail use an *app password*, never your real password. Never commit `.env`.

Schedule `monitor-cycle` once a day (Windows Task Scheduler, cron, or a PythonAnywhere scheduled task). PythonAnywhere free accounts block most outside connections, so use a paid plan or demo the email locally.
