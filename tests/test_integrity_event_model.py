"""US-17 (1/7): the integrity_events table and its append-only model."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.integrity_event import IntegrityEvent, MAX_DETAIL_LENGTH
from tests.conftest import STUDENT, TEACHER

STARTED = datetime(2026, 12, 10, 9, 0)
DEADLINE = STARTED + timedelta(minutes=60)
NOW = STARTED + timedelta(minutes=5)


@pytest.fixture
def world(app, user_id, make_user):
    """A published exam with one session for STUDENT and one for another student."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_student = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Integrity exam", 60, status="published")
        db = get_db()
        with db.transaction():
            session_id = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam.id, student, STARTED, DEADLINE))
            other_session_id = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam.id, other_student, STARTED, DEADLINE))
    return {"session": session_id, "other_session": other_session_id, "student": student}


def rows_for(app, session_id):
    with app.app_context():
        return list(get_db().fetch_all(
            "SELECT * FROM integrity_events WHERE session_id = %s ORDER BY id",
            (session_id,)))


def test_create_stamps_occurred_at_from_the_server_clock(app, world, monkeypatch):
    monkeypatch.setattr("app.services.clock.now", lambda: NOW)
    with app.app_context():
        event = IntegrityEvent.create(world["session"], "tab_blur",
                                      detail="window lost focus")
        stored = IntegrityEvent.find_by_id(event.id)

    assert stored.session_id == world["session"]
    assert stored.event_type == "tab_blur"
    assert stored.occurred_at == NOW
    assert stored.to_dict() == {
        "id": event.id,
        "session_id": world["session"],
        "event_type": "tab_blur",
        "occurred_at": NOW.isoformat(),
        "detail": "window lost focus",
    }


@pytest.mark.parametrize("event_type", IntegrityEvent.EVENT_TYPES)
def test_each_event_type_is_accepted(app, world, event_type, monkeypatch):
    monkeypatch.setattr("app.services.clock.now", lambda: NOW)
    with app.app_context():
        event = IntegrityEvent.create(world["session"], event_type)
        assert event.event_type == event_type
        assert event.detail is None

    rows = rows_for(app, world["session"])
    assert [(row["event_type"], row["occurred_at"], row["detail"]) for row in rows] == [
        (event_type, NOW, None)]


def test_the_four_event_types_are_exactly_the_supported_ones():
    assert IntegrityEvent.EVENT_TYPES == (
        "tab_blur", "fullscreen_exit", "paste_attempt", "reconnect")


def test_unknown_event_type_is_refused_and_inserts_nothing(app, world, monkeypatch):
    monkeypatch.setattr("app.services.clock.now", lambda: NOW)
    with app.app_context():
        with pytest.raises(ValueError):
            IntegrityEvent.create(world["session"], "copy_paste")
        with pytest.raises(ValueError):
            IntegrityEvent.create(world["session"], "")
    assert rows_for(app, world["session"]) == []


def test_list_for_session_returns_only_that_session_in_insertion_order(app, world,
                                                                       monkeypatch):
    monkeypatch.setattr("app.services.clock.now", lambda: NOW)
    with app.app_context():
        first = IntegrityEvent.create(world["session"], "tab_blur")
        other = IntegrityEvent.create(world["other_session"], "paste_attempt")
        second = IntegrityEvent.create(world["session"], "reconnect", detail="back online")
        third = IntegrityEvent.create(world["session"], "fullscreen_exit")

        listed = IntegrityEvent.list_for_session(world["session"])

    assert [event.id for event in listed] == [first.id, second.id, third.id]
    assert other.id not in [event.id for event in listed]
    assert [event.event_type for event in listed] == [
        "tab_blur", "reconnect", "fullscreen_exit"]


def test_detail_longer_than_255_is_refused_by_the_model(app, world, monkeypatch):
    monkeypatch.setattr("app.services.clock.now", lambda: NOW)
    with app.app_context():
        longest = IntegrityEvent.create(world["session"], "paste_attempt",
                                        detail="x" * MAX_DETAIL_LENGTH)
        assert len(longest.detail) == MAX_DETAIL_LENGTH
        with pytest.raises(ValueError):
            IntegrityEvent.create(world["session"], "paste_attempt",
                                  detail="x" * (MAX_DETAIL_LENGTH + 1))
        with pytest.raises(ValueError):
            IntegrityEvent.create(world["session"], "paste_attempt", detail=123)

    rows = rows_for(app, world["session"])
    assert [row["detail"] for row in rows] == ["x" * MAX_DETAIL_LENGTH]
