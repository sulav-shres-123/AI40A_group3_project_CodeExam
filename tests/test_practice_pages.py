"""Practice pages are student-only and load their data through the practice API (US-30)."""
from tests.conftest import STUDENT, TEACHER


def test_practice_bank_page_renders_for_students(client, login):
    login(STUDENT)
    response = client.get("/practice")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Practice bank" in page
    assert 'id="topicFilter"' in page
    assert 'id="difficultyFilter"' in page
    assert 'id="clearFilters"' in page
    assert 'id="practiceList"' in page
    assert "practice_bank.js" in page
    assert 'href="/practice"' in page


def test_practice_bank_page_is_students_only(client, login):
    response = client.get("/practice")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    login(TEACHER)
    assert client.get("/practice").status_code == 403


def test_practice_bank_js_uses_filters_and_clear(client):
    js = client.get("/static/js/practice_bank.js").get_data(as_text=True)
    assert "/api/practice/questions" in js
    assert "topicFilter" in js
    assert "difficultyFilter" in js
    assert "clearFilters" in js
    assert "No practice questions match these filters." in js
    assert "textContent" in js
