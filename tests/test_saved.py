
from conftest import register_and_login, token


def post(client, url, page="/saved/", **data):
    data["csrf_token"] = token(client, page)
    return client.post(url, data=data)


def test_tracker_requires_login(client):
    response = client.get("/saved/")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_detail_page_prompts_login_when_logged_out(client):
    assert "Log in to save" in client.get(
        "/opportunities/1"
    ).get_data(as_text=True)


def test_save_shows_in_tracker_and_marks_detail(client):
    register_and_login(client)

    assert post(
        client, "/saved/add/1", page="/opportunities/1"
    ).status_code == 302

    assert "Sample PhD A" in client.get("/saved/").get_data(as_text=True)
    assert "Saved" in client.get("/opportunities/1").get_data(as_text=True)


def test_saving_twice_does_not_duplicate(client):
    register_and_login(client)

    post(client, "/saved/add/1", page="/opportunities/1")
    response = post(client, "/saved/add/1", page="/opportunities/1")

    assert response.status_code == 302
    assert client.get("/saved/").get_data(as_text=True).count(
        "Sample PhD A"
    ) == 1


def test_save_unknown_opportunity_is_404(client):
    register_and_login(client)

    assert post(
        client, "/saved/add/999", page="/opportunities/1"
    ).status_code == 404


def test_update_status_and_note(client):
    register_and_login(client)

    post(client, "/saved/add/1", page="/opportunities/1")
    post(client, "/saved/1/update", status="applied", note="Letters ready")

    page = client.get("/saved/").get_data(as_text=True)

    assert "Letters ready" in page
    assert 'value="applied" selected' in page


def test_status_filter(client):
    register_and_login(client)

    post(client, "/saved/add/1", page="/opportunities/1")
    post(client, "/saved/add/2", page="/opportunities/1")
    post(client, "/saved/1/update", status="applied", note="")

    page = client.get("/saved/?status=applied").get_data(as_text=True)

    assert "Sample PhD A" in page
    assert "Sample Masters B" not in page


def test_invalid_status_and_long_note_rejected(client):
    register_and_login(client)

    post(client, "/saved/add/1", page="/opportunities/1")
    post(client, "/saved/1/update", status="hacked", note="")
    post(client, "/saved/1/update", status="applied", note="x" * 501)

    page = client.get("/saved/").get_data(as_text=True)

    assert 'value="saved" selected' in page


def test_remove(client):
    register_and_login(client)

    post(client, "/saved/add/1", page="/opportunities/1")
    post(client, "/saved/1/remove")

    assert "Nothing here yet" in client.get("/saved/").get_data(as_text=True)


def test_user_cannot_touch_another_users_saved_item(client):
    register_and_login(client)

    post(client, "/saved/add/1", page="/opportunities/1")

    client.post(
        "/auth/logout",
        data={"csrf_token": token(client, "/")},
    )

    register_and_login(
        client,
        email="other@example.com",
        name="Other",
    )

    assert post(
        client, "/saved/1/update", status="dropped", note=""
    ).status_code == 404

    assert post(client, "/saved/1/remove").status_code == 404

    assert "Sample PhD A" not in client.get(
        "/saved/"
    ).get_data(as_text=True)


def test_post_without_csrf_rejected(client):
    register_and_login(client)

    assert client.post("/saved/add/1", data={}).status_code == 400


# ---- Apply option: start application, mark applied, checklist ----

from app.services.application import build_checklist  # noqa: E402


def _opp(**kw):
    base = {
        "requirements_text": "",
        "description": "",
        "title": "X",
        "degree_level": "masters",
        "min_cgpa": None,
        "min_ielts": None,
        "deadline": None,
    }
    base.update(kw)
    return base


def test_checklist_reflects_requirements():
    keys = [
        i["key"]
        for i in build_checklist(
            _opp(
                degree_level="phd",
                min_ielts=6.5,
                min_cgpa=3.0,
                deadline="2027-01-05",
            )
        )
    ]

    assert {"cgpa", "english", "proposal", "refs", "submit"} <= set(keys)

    plain = [i["key"] for i in build_checklist(_opp())]

    assert "english" not in plain
    assert "proposal" not in plain


def test_apply_panel_and_status_flow(client):
    html = client.get("/opportunities/1").get_data(as_text=True)

    assert "Apply on official site" in html
    assert "Application checklist" in html

    register_and_login(client)

    page = client.get("/opportunities/1").get_data(as_text=True)
    assert "Start my application" in page

    response = client.post(
        "/saved/start/1",
        data={"csrf_token": token(client, "/opportunities/1")},
    )

    assert response.status_code == 302

    page = client.get("/opportunities/1").get_data(as_text=True)
    assert "I have applied" in page

    client.post(
        "/saved/applied/1",
        data={"csrf_token": token(client, "/opportunities/1")},
    )

    page = client.get("/opportunities/1").get_data(as_text=True)

    assert "Applied" in page
    assert "I have applied" not in page


def test_start_application_requires_login_and_csrf(client):
    assert client.post("/saved/start/1").status_code in (302, 400, 403)

    register_and_login(client)

    assert client.post(
        "/saved/start/1", data={}
    ).status_code in (400, 403)


# ---- Persistent application checklist progress ----

def _get_checklist_key(client, opportunity_id=1):
    from app.db import get_db

    with client.application.app_context():
        opportunity = get_db().execute(
            "SELECT * FROM opportunities WHERE id = ?",
            (opportunity_id,),
        ).fetchone()

        return build_checklist(opportunity)[0]["key"]


def test_checklist_progress_requires_login(client):
    response = client.post(
        "/saved/checklist/1",
        data={
            "item_key": "submit",
            "completed": "true",
        },
    )

    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_checklist_progress_requires_csrf(client):
    register_and_login(client)

    response = client.post(
        "/saved/checklist/1",
        data={
            "item_key": _get_checklist_key(client),
            "completed": "true",
        },
    )

    assert response.status_code == 400


def test_checklist_progress_is_saved_to_database(client):
    from app.db import get_db

    register_and_login(client)
    item_key = _get_checklist_key(client)

    response = post(
        client,
        "/saved/checklist/1",
        page="/opportunities/1",
        item_key=item_key,
        completed="true",
    )

    assert response.status_code == 200
    assert response.json["ok"] is True
    assert response.json["completed"] is True
    assert response.json["completed_count"] == 1

    with client.application.app_context():
        row = get_db().execute(
            """
            SELECT item_key
            FROM application_checklist_progress
            WHERE opportunity_id = 1
            """,
        ).fetchone()

    assert row["item_key"] == item_key


def test_unchecking_checklist_item_removes_database_record(client):
    from app.db import get_db

    register_and_login(client)
    item_key = _get_checklist_key(client)

    post(
        client,
        "/saved/checklist/1",
        page="/opportunities/1",
        item_key=item_key,
        completed="true",
    )

    response = post(
        client,
        "/saved/checklist/1",
        page="/opportunities/1",
        item_key=item_key,
        completed="false",
    )

    assert response.status_code == 200
    assert response.json["completed"] is False
    assert response.json["completed_count"] == 0

    with client.application.app_context():
        count = get_db().execute(
            """
            SELECT COUNT(*)
            FROM application_checklist_progress
            WHERE opportunity_id = 1
            """,
        ).fetchone()[0]

    assert count == 0


def test_invalid_checklist_item_is_rejected(client):
    register_and_login(client)

    response = post(
        client,
        "/saved/checklist/1",
        page="/opportunities/1",
        item_key="invalid-item",
        completed="true",
    )

    assert response.status_code == 400


def test_checklist_progress_is_isolated_between_users(client):
    from app.db import get_db

    register_and_login(client)
    item_key = _get_checklist_key(client)

    first_response = post(
        client,
        "/saved/checklist/1",
        page="/opportunities/1",
        item_key=item_key,
        completed="true",
    )

    assert first_response.status_code == 200

    client.post(
        "/auth/logout",
        data={"csrf_token": token(client, "/")},
    )

    register_and_login(
        client,
        email="other@example.com",
        name="Other",
    )

    second_page = client.get("/opportunities/1").get_data(as_text=True)

    assert (
        f'data-checklist-item="{item_key}" checked'
        not in second_page
    )

    second_response = post(
        client,
        "/saved/checklist/1",
        page="/opportunities/1",
        item_key=item_key,
        completed="false",
    )

    assert second_response.status_code == 200

    with client.application.app_context():
        count = get_db().execute(
            """
            SELECT COUNT(*)
            FROM application_checklist_progress
            WHERE opportunity_id = 1
              AND item_key = ?
            """,
            (item_key,),
        ).fetchone()[0]

    assert count == 1
