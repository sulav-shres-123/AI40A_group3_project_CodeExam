"""The admin roster page can create a class, so a roster has somewhere to go."""
from tests.conftest import ADMIN


def test_roster_page_has_a_create_class_form(client, login):
    login(ADMIN)
    page = client.get("/admin/roster").get_data(as_text=True)
    assert 'id="newClass"' in page
    assert 'id="ncName"' in page
    assert 'id="ncSection"' in page
    assert 'id="ncTeacher"' in page


def test_roster_js_posts_new_classes_to_the_api(client):
    js = client.get("/static/js/admin_roster.js").get_data(as_text=True)
    assert 'api("/api/classes", {' in js
    assert 'method: "POST"' in js
    assert "teacher_id" in js
