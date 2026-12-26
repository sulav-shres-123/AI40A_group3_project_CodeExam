"""SimilarityPair model: one locally-scored submission pair for a question.

A row is advisory evidence for a teacher, never a verdict. Review decisions record the
deciding teacher and timestamp; they never change a grade or lock a student out.
"""
import json

from app.models.base_model import BaseModel
from app.services import clock

REVIEW_DECISIONS = ("dismissed", "follow_up")
MAX_REVIEW_NOTE_CHARS = 2000


class SimilarityPair(BaseModel):
    TABLE = "similarity_pairs"
    COLUMNS = ("id", "exam_id", "question_id", "submission_a_id", "submission_b_id",
               "local_score", "shared_features", "flagged", "snapshot_hash",
               "review_decision", "reviewed_by", "reviewed_at", "review_note", "created_at")
    DEFAULT_ORDER = "id DESC"

    def __init__(self, id, exam_id, question_id, submission_a_id, submission_b_id,
                 local_score, shared_features, flagged, snapshot_hash, review_decision,
                 reviewed_by, reviewed_at, review_note, created_at):
        self.id = id
        self.exam_id = exam_id
        self.question_id = question_id
        self.submission_a_id = submission_a_id
        self.submission_b_id = submission_b_id
        self.local_score = local_score
        self.shared_features = list(shared_features or [])
        self.flagged = bool(flagged)
        self.snapshot_hash = snapshot_hash
        self.review_decision = review_decision
        self.reviewed_by = reviewed_by
        self.reviewed_at = reviewed_at
        self.review_note = review_note
        self.created_at = created_at

    @classmethod
    def _build(cls, row):
        """Decode the JSON shared-features column before the parent builds the object."""
        raw = row.get("shared_features")
        if isinstance(raw, (str, bytes)):
            row = dict(row, shared_features=json.loads(raw))
        elif raw is None:
            row = dict(row, shared_features=[])
        return super()._build(row)

    @classmethod
    def list_for_question(cls, question_id):
        return cls.find_all_where(order_by="local_score DESC, id", question_id=question_id)

    @classmethod
    def flagged_for_snapshot(cls, question_id, snapshot_hash):
        return cls.find_all_where(order_by="local_score DESC, id DESC",
                                  question_id=question_id, snapshot_hash=snapshot_hash,
                                  flagged=1)

    @classmethod
    def all_for_snapshot(cls, question_id, snapshot_hash):
        return cls.find_all_where(order_by="id DESC", question_id=question_id,
                                  snapshot_hash=snapshot_hash)

    def record_review(self, decision, reviewer_id, note=None, when=None):
        if decision not in REVIEW_DECISIONS:
            raise ValueError(f"Unknown review decision: {decision}")
        if note is not None:
            if not isinstance(note, str):
                raise ValueError("Review note must be text.")
            note = note.strip()
            if len(note) > MAX_REVIEW_NOTE_CHARS:
                raise ValueError("Review note is too long.")
            if not note:
                note = None
        return self.save(review_decision=decision, reviewed_by=reviewer_id,
                         reviewed_at=clock.now() if when is None else when,
                         review_note=note)

    @classmethod
    def create(cls, exam_id, question_id, submission_a_id, submission_b_id, local_score,
               shared_features, flagged, snapshot_hash, created_at=None):
        """Insert one canonical pair row (submission_a_id must be the smaller id)."""
        if submission_a_id >= submission_b_id:
            raise ValueError("submission_a_id must be smaller than submission_b_id")
        score = float(local_score)
        if not 0 <= score <= 1:
            raise ValueError("local_score must be between 0 and 1")
        return cls.insert(
            exam_id=exam_id, question_id=question_id,
            submission_a_id=submission_a_id, submission_b_id=submission_b_id,
            local_score=score, shared_features=json.dumps(list(shared_features or [])),
            flagged=int(bool(flagged)), snapshot_hash=snapshot_hash,
            review_decision=None, reviewed_by=None, reviewed_at=None, review_note=None,
            created_at=clock.now() if created_at is None else created_at)

    def to_dict(self):
        return {
            "id": self.id,
            "exam_id": self.exam_id,
            "question_id": self.question_id,
            "submission_a_id": self.submission_a_id,
            "submission_b_id": self.submission_b_id,
            "local_score": float(self.local_score),
            "shared_features": list(self.shared_features),
            "flagged": self.flagged,
            "snapshot_hash": self.snapshot_hash,
            "review_decision": self.review_decision,
            "reviewed_by": self.reviewed_by,
            "reviewed_at": self.iso(self.reviewed_at),
            "review_note": self.review_note,
            "created_at": self.iso(self.created_at),
        }
