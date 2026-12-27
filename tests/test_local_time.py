"""Server times in pages are labelled UTC and marked up for local display."""
from datetime import datetime

from app.services.timefmt import local_time
from tests.conftest import STUDENT


def test_datetime_becomes_a_labelled_time_tag():
    html = str(local_time(datetime(2026, 12, 22, 3, 46, 12, 500)))
    assert html == ('<time class="local-time" datetime="2026-12-22T03:46:12Z">'
                    '2026-12-22 03:46 UTC</time>')


def test_empty_and_text_values_are_safe():
    assert local_time(None) == ""
    assert local_time("") == ""
    assert str(local_time("<b>x</b>")) == "&lt;b&gt;x&lt;/b&gt;"


def test_pages_with_times_load_the_local_time_script(client, login):
    login(STUDENT)
    page = client.get("/student/submissions").get_data(as_text=True)
    assert "js/local_time.js" in page
    script = client.get("/static/js/local_time.js").get_data(as_text=True)
    assert "time.local-time[datetime]" in script
