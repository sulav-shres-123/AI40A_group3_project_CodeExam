"""Teacher homework form script wiring (US-31)."""


def test_homework_form_js_posts_to_existing_api_with_csrf_and_utc_due_at(client):
    js = client.get("/static/js/homework_form.js").get_data(as_text=True)
    assert "/api/teacher/homework" in js
    assert "/api/teacher/homework/create" not in js
    assert "X-CSRFToken" in js
    assert "dueDate.toISOString()" in js
    assert "question_ids" in js
    assert "class_id" in js
    assert "due_at" in js
    assert '"/teacher/homework/"' in js
    assert "JSON.stringify" in js


def test_homework_form_js_also_converts_local_due_time_for_server_form(client):
    js = client.get("/static/js/homework_form.js").get_data(as_text=True)
    assert 'getElementById("homeworkDue")' in js
    assert 'getElementById("homeworkDueUtc")' in js
    assert "when.toISOString()" in js
