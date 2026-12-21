"""Long exams: the page still saves and submits after an hour, and warns before time is up."""
import re
import time

from itsdangerous.timed import TimestampSigner

import config
from tests.conftest import STUDENT

TWO_HOURS = 2 * 60 * 60


def _page_token(client):
    """The CSRF token the page gives its JavaScript, as the exam workspace reads it."""
    html = client.get("/student/dashboard").get_data(as_text=True)
    match = re.search(r'<meta name="csrf-token" content="([^"]+)"', html)
    assert match, "the page must carry a csrf-token meta tag"
    return match.group(1)


def _post_logout_later(app, client, login, monkeypatch, seconds_later):
    login(STUDENT)
    app.config["WTF_CSRF_ENABLED"] = True
    token = _page_token(client)
    issued = int(time.time())
    # Move the clock the token check uses, as if the student kept the page open.
    monkeypatch.setattr(TimestampSigner, "get_timestamp", lambda self: issued + seconds_later)
    return client.post("/logout", headers={"X-CSRFToken": token})


def test_the_token_has_no_one_hour_limit():
    assert config.WTF_CSRF_TIME_LIMIT is None


def test_a_token_from_two_hours_ago_is_still_accepted(app, client, login, monkeypatch):
    response = _post_logout_later(app, client, login, monkeypatch, TWO_HOURS)
    assert response.status_code == 302


def test_with_the_old_one_hour_limit_the_same_request_is_refused(app, client, login,
                                                                  monkeypatch):
    # Shows the test above really checks the expiry: the old default refuses it.
    app.config["WTF_CSRF_TIME_LIMIT"] = 3600
    response = _post_logout_later(app, client, login, monkeypatch, TWO_HOURS)
    assert response.status_code == 400


def test_a_request_without_a_token_is_still_refused(app, client, login):
    login(STUDENT)
    app.config["WTF_CSRF_ENABLED"] = True
    assert client.post("/logout").status_code == 400


def test_the_exam_page_warns_at_ten_minutes_and_one_minute(client):
    js = client.get("/static/js/exam_workspace.js").get_data(as_text=True)
    assert "seconds: 600" in js and "10 minutes left." in js
    assert "seconds: 60," in js and "1 minute left." in js
    # The timer box turns amber, then red, using the styles the page already has.
    assert '"is-low"' in js and '"is-critical"' in js
    css = client.get("/static/css/exam_workspace.css").get_data(as_text=True)
    assert ".toast.is-warning" in css
