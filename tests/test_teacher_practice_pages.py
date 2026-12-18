"""Teacher practice authoring page (US-30)."""
from tests.conftest import STUDENT, TEACHER


def test_teacher_practice_page_renders_for_teachers(client, login):
    login(TEACHER)
    response = client.get("/teacher/practice")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Practice questions" in page
    assert 'id="practiceQuestionForm"' in page
    assert 'id="practiceTestRows"' in page
    assert 'id="practiceQuestionList"' in page
    assert "teacher_practice.js" in page
    assert 'href="/teacher/practice"' in page


def test_teacher_practice_page_is_teachers_only(client, login):
    response = client.get("/teacher/practice")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    login(STUDENT)
    assert client.get("/teacher/practice").status_code == 403


def test_teacher_practice_js_uses_the_authoring_api_and_escapes_with_text_content(client):
    js = client.get("/static/js/teacher_practice.js").get_data(as_text=True)
    assert "/api/teacher/practice/questions" in js
    assert "X-CSRFToken" in js
    assert "textContent" in js
    assert "/api/practice/" not in js
