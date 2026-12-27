"""Persistent acknowledgement of the public privacy notice."""
import pytest

from app.auth import PRIVACY_NOTICE_VERSION
from app.models.audit_log import AuditLog
from app.models.user import User
from tests.conftest import STUDENT


@pytest.fixture(autouse=True)
def enforce_privacy_gate(app):
    app.config["PRIVACY_ACKNOWLEDGEMENT_REQUIRED"] = True


def test_login_redirects_to_privacy_acknowledgement(client, login):
    login(STUDENT)
    response = client.get("/", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/account/privacy")


def test_acknowledgement_page_requires_explicit_checkbox(client, login):
    login(STUDENT)

    page = client.get("/account/privacy")
    assert page.status_code == 200
    assert b"I have read the privacy notice" in page.data

    response = client.post("/account/privacy", data={}, follow_redirects=False)
    assert response.status_code == 400
    assert b"Tick the acknowledgement" in response.data


def test_acknowledgement_is_persisted_and_audited(app, client, login, audit_rows):
    login(STUDENT)

    response = client.post(
        "/account/privacy",
        data={"acknowledge_privacy": "yes"},
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")

    with app.app_context():
        user = User.find_by_email(STUDENT["email"])
        assert user.privacy_notice_version == PRIVACY_NOTICE_VERSION
        assert user.privacy_acknowledged_at is not None

    rows = audit_rows()
    row = next(row for row in rows if row["action"] == "user.privacy_acknowledged")
    assert row["details"]["privacy_notice_version"] == PRIVACY_NOTICE_VERSION


def test_acknowledged_user_can_continue(app, client, login):
    login(STUDENT)
    client.post("/account/privacy", data={"acknowledge_privacy": "yes"})

    response = client.get("/", follow_redirects=True)
    assert response.status_code == 200
    assert b"Your exams" in response.data
