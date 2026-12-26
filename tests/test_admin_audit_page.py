"""The admin's Audit log page: read only, admins only, newest change first, in plain words."""
import pytest

from tests.conftest import ADMIN, STUDENT, TEACHER


def test_admin_opens_the_audit_log_from_the_sidebar(client, login):
    login(ADMIN)
    html = client.get("/admin/dashboard").get_data(as_text=True)
    assert 'href="/admin/audit"' in html
    page = client.get("/admin/audit")
    assert page.status_code == 200
    assert "<h1>Audit log</h1>" in page.get_data(as_text=True)


@pytest.mark.parametrize("person", [TEACHER, STUDENT])
def test_only_admins_can_open_the_audit_log(client, login, person):
    login(person)
    assert client.get("/admin/audit").status_code == 403


def test_a_change_shows_up_in_plain_words(client, login):
    login(ADMIN)
    created = client.post("/api/admin/users", json={"name": "Audit Person",
                                                    "email": "audit.person@codeexam.edu",
                                                    "role": "teacher"})
    assert created.status_code == 201
    html = client.get("/admin/audit").get_data(as_text=True)
    assert "Created a user" in html
    # The target is named, not shown as "User 12".
    assert '<td data-label="Target">Audit Person</td>' in html
    # The temporary password is never written to the audit log, so it can't appear here.
    assert created.get_json()["temporary_password"] not in html


def test_the_audit_log_page_offers_no_way_to_change_entries(client, login):
    login(ADMIN)
    html = client.get("/admin/audit").get_data(as_text=True)
    # the only form on the page is the account menu's log out
    assert html.count("<form") == html.count('action="/logout"') == 1
