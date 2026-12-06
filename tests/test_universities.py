import csv

import pytest

from app import create_app
from app.db import get_db, init_db
import import_universities
from app.services import universities as uni


@pytest.fixture
def uclient(tmp_path, monkeypatch):
    """Client with a few universities and two opportunities (spelled UK / Germany)."""
    monkeypatch.setenv("SECRET_KEY", "test-secret")
    app = create_app()
    app.config.update(TESTING=True, DATABASE=str(tmp_path / "t.db"))
    with app.app_context():
        init_db()
        db = get_db()
        rows = [("University of Oxford", "United Kingdom", None, "https://www.ox.ac.uk/", "ox.ac.uk", "GB"),
                ("Imperial College London", "United Kingdom", None, "https://www.imperial.ac.uk/", "imperial.ac.uk", "GB"),
                ("Technical University of Munich", "Germany", "Bavaria", "https://www.tum.de/", "tum.de", "DE"),
                ("No Website Institute", "Germany", None, None, None, "DE")]
        # enough extra Canadian rows to need a second page
        rows += [(f"Test College {i:02d}", "Canada", None, f"https://c{i}.example.ca/", f"c{i}.example.ca", "CA")
                 for i in range(uni.PER_PAGE + 3)]
        db.executemany("INSERT INTO universities (name, country, state_province, website, domain, country_code)"
                       " VALUES (?, ?, ?, ?, ?, ?)", rows)
        for title, provider, country in (("MSc AI", "University of Oxford", "UK"),
                                         ("Munich Scholarship", "Technical University of Munich", "Germany")):
            db.execute("INSERT INTO opportunities (title, provider, type, degree_level, country, source_url)"
                       " VALUES (?, ?, 'scholarship', 'masters', ?, 'https://example.com')", (title, provider, country))
        db.commit()
    return app.test_client()


def test_directory_is_public_and_lists_countries(uclient):
    html = uclient.get("/universities/").get_data(as_text=True)
    assert "Universities worldwide" in html
    assert "Browse by country" in html
    assert "Germany" in html and "Canada" in html


def test_country_page_lists_universities_with_official_links(uclient):
    html = uclient.get("/universities/?country=Germany").get_data(as_text=True)
    assert "Technical University of Munich" in html
    assert "https://www.tum.de/" in html
    assert "Website not listed" in html
    assert "University of Oxford" not in html


def test_search_by_name_across_countries(uclient):
    html = uclient.get("/universities/?q=imperial").get_data(as_text=True)
    assert "Imperial College London" in html
    assert "Technical University of Munich" not in html


def test_pagination(uclient):
    first = uclient.get("/universities/?country=Canada").get_data(as_text=True)
    assert "Page 1 of 2" in first and "Test College 00" in first and "Test College 26" not in first
    second = uclient.get("/universities/?country=Canada&page=2").get_data(as_text=True)
    assert "Test College 26" in second and "Test College 00" not in second


def test_bad_page_and_unknown_country_do_not_crash(uclient):
    assert uclient.get("/universities/?country=Canada&page=abc").status_code == 200
    assert uclient.get("/universities/?country=Atlantis").status_code == 200
    assert uclient.get("/universities/?country=Canada&page=999").status_code == 200


def test_links_to_verified_opportunities(uclient):
    html = uclient.get("/universities/?country=United+Kingdom").get_data(as_text=True)
    # the opportunity is stored as "UK" but is counted for United Kingdom
    assert "1 verified opportunity in United Kingdom" in html
    assert "1 programme in ScholarPath" in html  # Oxford


def test_opportunity_filter_accepts_both_uk_spellings(uclient):
    html = uclient.get("/opportunities/?country=United+Kingdom").get_data(as_text=True)
    assert "MSc AI" in html
    assert "Munich Scholarship" not in html


def test_country_aliases():
    assert uni.canonical_country("UK") == "United Kingdom"
    assert uni.canonical_country("usa") == "United States"
    assert uni.canonical_country("Germany") == "Germany"


def test_import_reads_rows_and_reports_problems(tmp_path):
    path = tmp_path / "u.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(import_universities.REQUIRED_COLUMNS)
        w.writerow(["Good Uni", "Chile", "", "https://good.cl", "good.cl", "CL"])
        w.writerow(["", "Chile", "", "", "", "CL"])
        w.writerow(["Bad Site Uni", "Chile", "", "ftp://bad", "bad", "CL"])
    rows, problems = import_universities.read_rows(str(path))
    assert [r[0] for r in rows] == ["Good Uni", "Bad Site Uni"]
    assert rows[1][3] is None
    assert len(problems) == 2


def test_shipped_csv_is_valid():
    rows, problems = import_universities.read_rows()
    assert len(rows) > 5000
    assert len({r[1] for r in rows}) > 100
    assert not problems
