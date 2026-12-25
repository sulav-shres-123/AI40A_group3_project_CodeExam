"""US-17 (5/7): the workspace reports a reconnect when it reopens and retries failed
integrity events when the browser comes back online."""
from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "app" / "static" / "js" / "exam_workspace.js"


def source():
    return JS.read_text(encoding="utf-8")


def test_workspace_reports_a_reconnect_after_the_session_boots():
    text = source()
    boot = text.index("await bootSession();")
    reconnect = text.index('recordIntegrityEvent("reconnect"', boot)
    assert reconnect - boot < 800
    # #10: the first load straight after Start is not a reconnect
    block = text[boot:reconnect + 80]
    assert '"ce-fresh-start-"' in block
    assert "if (!freshStart) recordIntegrityEvent(" in block


def test_failed_events_are_queued_and_retried_when_online():
    text = source()
    assert "const pendingEvents = []" in text
    assert "pendingEvents.push(event)" in text
    assert 'window.addEventListener("online"' in text
    assert "pendingEvents.splice(0)" in text
    assert "/events" in text
    assert "tab_blur" in text


def test_event_failures_stay_silent():
    text = source()
    start = text.index("function recordIntegrityEvent")
    end = text.index("function startIntegrityMonitor")
    block = text[start:end]
    assert "showToast" not in block
    assert "alert(" not in block
    assert ".catch(" in block