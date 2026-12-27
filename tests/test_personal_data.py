"""Personal-data export and deletion/deactivation requests."""
import json

import pytest

from tests.conftest import STUDENT


@pytest.fixture(autouse=True)
def enforce_privacy_gate(app):
    app.config["PRIVACY_ACKNOWLEDGEMENT_REQUIRED"] = True


def acknowledge(client):
    client.post("/account/privacy", data={"acknowledge_privacy": "yes"})


def test_personal_data_page_requires_login(client):
    response = client.get("/account/data", follow_redirects=False)
    assert response.status_code == 302


def test_personal_data_page_is_account_scoped(client, login):
    login(STUDENT)
    acknowledge(client)
    response = client.get("/account/data")
    assert response.status_code == 200
    assert b"Download personal data" in response.data
    assert b"DELETE MY ACCOUNT" in response.data


def test_export_is_json_without_password_hash_and_is_audited(client, login, audit_rows):
    login(STUDENT)
    acknowledge(client)
    response = client.get("/account/data/export.json")

    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "attachment" in response.headers["Content-Disposition"]
    data = json.loads(response.data)
    assert data["account"]["email"] == STUDENT["email"]
    assert "password_hash" not in response.get_data(as_text=True)

    export_row = next(row for row in audit_rows()
                      if row["action"] == "user.data_exported")
    assert export_row["details"]["format"] == "application/json"


def test_deletion_request_requires_exact_confirmation(client, login):
    login(STUDENT)
    acknowledge(client)
    response = client.post("/account/data", data={
        "action": "request_deletion",
        "confirm_deletion": "delete my account",
    })
    assert response.status_code == 400
    assert b"Type DELETE MY ACCOUNT" in response.data


def test_confirmed_deletion_request_deactivates_and_audits(app, client, login, audit_rows):
    login(STUDENT)
    acknowledge(client)
    response = client.post("/account/data", data={
        "action": "request_deletion",
        "confirm_deletion": "DELETE MY ACCOUNT",
    }, follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")

    with app.app_context():
        from app.models.user import User
        user = User.find_by_email(STUDENT["email"])
        assert user.active is False

    row = next(row for row in audit_rows()
               if row["action"] == "user.deletion_requested")
    assert row["details"]["effect"] == "account_deactivated_pending_review"
