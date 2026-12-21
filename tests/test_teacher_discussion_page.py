"""US-34: the teacher opens a class's discussion board from Classes & Roster."""
import pytest

from app.models.school_class import SchoolClass
from tests.conftest import STUDENT, TEACHER


@pytest.fixture
def class_id(app, user_id):
    with app.app_context():
        school_class = SchoolClass.create("CS200", "A", user_id(TEACHER))
        school_class.add_student(user_id(STUDENT))
        return school_class.id


def test_classes_page_links_to_each_class_discussion(client, login, class_id):
    login(TEACHER)
    html = client.get("/teacher/classes").get_data(as_text=True)
    assert f'href="/teacher/classes?class_id={class_id}"' in html
    assert "Open discussion" in html


def test_teacher_opens_the_class_discussion_board(client, login, class_id):
    login(TEACHER)
    response = client.get(f"/teacher/classes?class_id={class_id}")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "<h1>Class discussion</h1>" in html
    assert "CS200 – A" in html
    assert 'aria-current="page"' in html
    assert "discussion.css" in html
    assert "discussion.js" in html
    assert 'id="discussionBoard"' in html
    assert 'id="discussionClassSelect"' in html
    assert 'id="discussionForm"' in html
    assert 'id="discussionQuestion"' in html
    assert 'id="discussionPosts"' in html
    assert f'<option value="{class_id}">CS200 – A</option>' in html
    assert "Back to classes" in html


def test_missing_or_foreign_class_discussion_is_refused(app, client, login, class_id,
                                                        make_user):
    login(TEACHER)
    assert client.get("/teacher/classes?class_id=99999").status_code == 404
    assert client.get("/teacher/classes?class_id=not-a-number").status_code == 404
    other_teacher = make_user("teacher")
    client.post("/logout")
    with app.app_context():
        from app.database import get_db
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (other_teacher,))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})
    assert client.get(f"/teacher/classes?class_id={class_id}").status_code == 403


def test_students_cannot_open_the_teacher_discussion_view(client, login, class_id):
    login(STUDENT)
    assert client.get(f"/teacher/classes?class_id={class_id}").status_code == 403
