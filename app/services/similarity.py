"""Local token-based code similarity detection for teacher review.

Comparison is deterministic and uses only Python's standard library. A high score is
advisory evidence for a teacher, never a verdict, and nothing here changes a grade.
"""
import ast
from dataclasses import dataclass
import difflib
import hashlib
import io
import keyword
import re
import tokenize

from flask import current_app

from app.database import get_db
from app.models.similarity_pair import SimilarityPair
from app.services import clock

SHINGLE_SIZE = 5
MIN_LOCAL_SCORE = 0.25
FLAG_THRESHOLD = 0.75
MAX_CANDIDATES = 20
MIN_MEANINGFUL_TOKENS = 30
MIN_SHARED_FEATURE_CHARS = 12
MAX_SHARED_FEATURES = 8
MAX_SHARED_FEATURE_CHARS = 200


@dataclass(frozen=True)
class CodeSubmission:
    """The only submission data local comparison is allowed to see."""

    submission_id: int
    student_id: int
    code: str


@dataclass(frozen=True)
class PreparedSubmission:
    tokens: tuple
    shingles: frozenset
    rare_features: frozenset
    low_confidence: bool


@dataclass(frozen=True)
class LocalSimilarity:
    jaccard: float
    containment: float
    score: float


@dataclass(frozen=True)
class CandidatePair:
    submission_a_id: int
    submission_b_id: int
    local_score: float
    jaccard: float
    containment: float
    shared_features: tuple = ()
    low_confidence: bool = False


@dataclass(frozen=True)
class ComparisonResult:
    exam_id: int
    question_id: int
    snapshot_hash: str
    eligible_count: int
    pairs: tuple
    recomputed: bool

    @property
    def flagged_pairs(self):
        return tuple(pair for pair in self.pairs if pair.flagged)


_FALLBACK_TOKEN_RE = re.compile(
    r"[A-Za-z_]\w*|\d+(?:\.\d+)?|==|!=|<=|>=|//|\*\*|<<|>>|:=|->|[-+*/%=<>!&|^~(){}\[\],.:;@]+|\S"
)
_IDENTIFIER_TOKEN_RE = re.compile(r"^[A-Za-z_]\w*$")
_ID_PLACEHOLDER_RE = re.compile(r"^ID\d+$")


def _fallback_token_pairs(code):
    pairs = []
    for match in _FALLBACK_TOKEN_RE.finditer(code):
        value = match.group(0)
        if _IDENTIFIER_TOKEN_RE.match(value):
            if keyword.iskeyword(value) or keyword.issoftkeyword(value):
                pairs.append(("keep", value))
            else:
                pairs.append(("ident", value))
        elif re.fullmatch(r"\d+(?:\.\d+)?", value):
            pairs.append(("keep", "NUM"))
        else:
            pairs.append(("keep", value))
    return pairs


def _python_token_pairs(code):
    """Return (kind, value) pairs from Python's tokenizer, or None on invalid syntax."""
    pairs = []
    try:
        stream = tokenize.generate_tokens(io.StringIO(code).readline)
        for token in stream:
            if token.type in (tokenize.ENDMARKER, tokenize.NEWLINE, tokenize.NL,
                              tokenize.COMMENT, tokenize.ENCODING):
                continue
            if token.type == tokenize.INDENT:
                pairs.append(("keep", "INDENT"))
            elif token.type == tokenize.DEDENT:
                pairs.append(("keep", "DEDENT"))
            elif token.type == tokenize.NAME:
                if keyword.iskeyword(token.string) or keyword.issoftkeyword(token.string):
                    pairs.append(("keep", token.string))
                else:
                    pairs.append(("ident", token.string))
            elif token.type == tokenize.NUMBER:
                pairs.append(("keep", "NUM"))
            elif token.type == tokenize.STRING:
                pairs.append(("keep", "STR"))
            elif token.type == tokenize.OP:
                pairs.append(("keep", token.string))
            elif token.type == tokenize.FSTRING_START:
                pairs.append(("keep", "STR"))
            elif token.type in (tokenize.FSTRING_MIDDLE, tokenize.FSTRING_END):
                continue
            elif token.type == tokenize.ERRORTOKEN:
                if token.string.strip():
                    pairs.append(("keep", token.string.strip()))
            else:
                if token.string.strip():
                    pairs.append(("keep", token.string.strip()))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    return pairs


def _canonicalise_pairs(pairs):
    id_map = {}
    tokens = []
    for kind, value in pairs:
        if kind == "ident":
            if value not in id_map:
                id_map[value] = f"ID{len(id_map) + 1}"
            tokens.append(id_map[value])
        else:
            tokens.append(value)
    return tokens


def _canonical_tokens(code):
    pairs = _python_token_pairs(code)
    if pairs is None:
        pairs = _fallback_token_pairs(code)
    return _canonicalise_pairs(pairs)


def _remove_starter_tokens(tokens, starter_tokens):
    """Keep only the tokens a student added or replaced relative to the starter scaffold.

    A plain subsequence match fails when the student fills a starter `pass` inside the
    scaffold, so align the two token streams and drop the blocks identical to the starter.
    """
    if not starter_tokens:
        return list(tokens)
    matcher = difflib.SequenceMatcher(None, starter_tokens, tokens, autojunk=False)
    result = []
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag in ("insert", "replace"):
            result.extend(tokens[j1:j2])
    return result


def _renumber_identifiers(tokens):
    mapping = {}
    result = []
    for token in tokens:
        if _ID_PLACEHOLDER_RE.match(token):
            if token not in mapping:
                mapping[token] = f"ID{len(mapping) + 1}"
            result.append(mapping[token])
        else:
            result.append(token)
    return result


def normalise_code(code, starter_code=""):
    """Turn Python code into a canonical structural token list.

    Identifiers are consistently renamed, literals collapsed by type, comments and
    layout dropped, and occurrences of the starter-code token sequence removed.
    """
    if not isinstance(code, str):
        raise TypeError("code must be a string")
    tokens = _canonical_tokens(code)
    if starter_code:
        starter_tokens = _canonical_tokens(starter_code)
        tokens = _remove_starter_tokens(tokens, starter_tokens)
    return _renumber_identifiers(tokens)


def shingles(tokens, size=SHINGLE_SIZE):
    if size < 1:
        raise ValueError("shingle size must be at least 1")
    if len(tokens) < size:
        return frozenset()
    return frozenset(tuple(tokens[index:index + size])
                     for index in range(len(tokens) - size + 1))


def _literal_text(token_string):
    """The value of a string literal without its quote style or prefix."""
    try:
        value = ast.literal_eval(token_string)
    except (SyntaxError, ValueError):
        value = token_string
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    return value if isinstance(value, str) else token_string


def _rare_features(code, starter_code=""):
    """Comments and string literals long enough to be interesting shared artefacts."""
    features = set()
    for is_starter, source in ((False, code), (True, starter_code)):
        if not source:
            continue
        found = set()
        try:
            stream = tokenize.generate_tokens(io.StringIO(source).readline)
            for token in stream:
                if token.type == tokenize.COMMENT:
                    value = token.string.lstrip("#").strip()
                elif token.type in (tokenize.STRING, tokenize.FSTRING_MIDDLE):
                    value = _literal_text(token.string).strip()
                else:
                    continue
                value = " ".join(value.split())
                if len(value) >= MIN_SHARED_FEATURE_CHARS:
                    found.add(value)
        except (tokenize.TokenError, IndentationError, SyntaxError):
            pass
        if is_starter:
            features -= found
        else:
            features |= found
    return frozenset(features)


def prepare_submission(code, starter_code="", shingle_size=SHINGLE_SIZE):
    tokens = tuple(normalise_code(code, starter_code))
    return PreparedSubmission(
        tokens=tokens,
        shingles=shingles(tokens, shingle_size),
        rare_features=_rare_features(code, starter_code),
        low_confidence=len(tokens) < MIN_MEANINGFUL_TOKENS,
    )


def local_similarity(tokens_a, tokens_b, shingle_size=SHINGLE_SIZE):
    """Jaccard + containment over token shingles; score is the stronger signal."""
    set_a = shingles(tokens_a, shingle_size)
    set_b = shingles(tokens_b, shingle_size)
    if not set_a or not set_b:
        return LocalSimilarity(0.0, 0.0, 0.0)
    shared = len(set_a & set_b)
    union = len(set_a | set_b)
    jaccard = shared / union
    containment = shared / min(len(set_a), len(set_b))
    return LocalSimilarity(jaccard, containment, max(jaccard, containment))


def canonical_pair(first_id, second_id):
    """Return (smaller_id, larger_id), refusing to compare a submission with itself."""
    if first_id == second_id:
        raise ValueError("a submission cannot be compared with itself")
    return (first_id, second_id) if first_id < second_id else (second_id, first_id)


def snapshot_hash(submissions):
    """Hash of the ordered final-submission snapshot; changes when any answer changes."""
    parts = []
    for submission in sorted(submissions, key=lambda item: int(item.submission_id)):
        code_hash = hashlib.sha256(submission.code.encode("utf-8")).hexdigest()
        parts.append(f"{submission.submission_id}:{submission.student_id}:{code_hash}\n")
    return hashlib.sha256("".join(parts).encode("utf-8")).hexdigest()


def is_flagged(score, threshold=FLAG_THRESHOLD):
    """A pair is flagged when its score is at or above the teacher-facing threshold."""
    return float(score) >= float(threshold)


def _shared_features(first, second):
    """Bounded deterministic evidence: rare shared literals first, then shared shingles."""
    features = []
    seen = set()
    for feature in sorted(first.rare_features & second.rare_features):
        value = feature[:MAX_SHARED_FEATURE_CHARS]
        if value not in seen:
            seen.add(value)
            features.append(value)
            if len(features) >= MAX_SHARED_FEATURES:
                return tuple(features)
    for shingle in sorted(first.shingles & second.shingles):
        value = " ".join(shingle)
        if value not in seen:
            seen.add(value)
            features.append(value)
            if len(features) >= MAX_SHARED_FEATURES:
                break
    return tuple(features)


def select_candidate_pairs(submissions, *, starter_code="", shingle_size=SHINGLE_SIZE,
                           min_local_score=MIN_LOCAL_SCORE,
                           max_candidates=MAX_CANDIDATES):
    """Score every pair locally and return selected CandidatePair objects.

    Candidates include pairs above the floor, pairs sharing a rare literal/comment,
    and each student's strongest match. The cap keeps the teacher's review list short.
    """
    if max_candidates <= 0:
        return []
    submissions = sorted(submissions, key=lambda item: int(item.submission_id))
    ids = [item.submission_id for item in submissions]
    if len(ids) != len(set(ids)):
        raise ValueError("submission ids must be unique")

    prepared = {
        item.submission_id: prepare_submission(item.code, starter_code, shingle_size)
        for item in submissions
    }
    by_id = {item.submission_id: item for item in submissions}
    comparisons = []
    comparison_by_key = {}
    rare_pair_keys = set()

    for left in range(len(submissions)):
        for right in range(left + 1, len(submissions)):
            first = submissions[left]
            second = submissions[right]
            a_id, b_id = canonical_pair(first.submission_id, second.submission_id)
            a_data = prepared[a_id]
            b_data = prepared[b_id]
            similarity = local_similarity(a_data.tokens, b_data.tokens, shingle_size)
            if a_data.rare_features & b_data.rare_features:
                rare_pair_keys.add((a_id, b_id))
            pair = CandidatePair(
                submission_a_id=a_id,
                submission_b_id=b_id,
                local_score=similarity.score,
                jaccard=similarity.jaccard,
                containment=similarity.containment,
                shared_features=_shared_features(a_data, b_data),
                low_confidence=a_data.low_confidence or b_data.low_confidence,
            )
            comparisons.append(pair)
            comparison_by_key[(a_id, b_id)] = pair

    reasons = {}

    def add_reason(pair, reason):
        key = (pair.submission_a_id, pair.submission_b_id)
        reasons.setdefault(key, set()).add(reason)

    for pair in comparisons:
        key = (pair.submission_a_id, pair.submission_b_id)
        if pair.local_score >= min_local_score:
            add_reason(pair, "local_floor")
        if key in rare_pair_keys:
            add_reason(pair, "rare_feature")

    best_by_student = {}
    for pair in comparisons:
        key = (pair.submission_a_id, pair.submission_b_id)
        if not (pair.local_score > 0 or key in rare_pair_keys):
            continue
        for student_id in (by_id[pair.submission_a_id].student_id,
                           by_id[pair.submission_b_id].student_id):
            current = best_by_student.get(student_id)
            rank = (pair.local_score, key in rare_pair_keys, -pair.submission_a_id,
                    -pair.submission_b_id)
            if current is None or rank > current[0]:
                best_by_student[student_id] = (rank, pair)

    for _, pair in best_by_student.values():
        add_reason(pair, "student_best")

    def priority(pair):
        pair_key = (pair.submission_a_id, pair.submission_b_id)
        pair_reasons = reasons[pair_key]
        boost = (0.10 if "rare_feature" in pair_reasons else 0.0)
        boost += (0.05 if "student_best" in pair_reasons else 0.0)
        return (pair.local_score + boost, pair.local_score,
                "rare_feature" in pair_reasons, "student_best" in pair_reasons,
                -pair.submission_a_id, -pair.submission_b_id)

    selected = [comparison_by_key[key] for key in reasons]
    selected.sort(key=priority, reverse=True)
    selected = selected[:max_candidates]
    selected.sort(key=lambda pair: (-pair.local_score, pair.submission_a_id,
                                    pair.submission_b_id))
    return selected


def list_eligible_submissions(question_id):
    """Latest final submission per student, only for submitted or expired sessions."""
    rows = get_db().fetch_all(
        """
        SELECT s.id AS submission_id, es.student_id, s.code
        FROM submissions s
        JOIN exam_sessions es ON es.id = s.session_id
        WHERE s.question_id = %s
          AND s.is_final = 1
          AND es.status IN ('submitted', 'expired')
          AND s.id = (
              SELECT MAX(s2.id)
              FROM submissions s2
              JOIN exam_sessions es2 ON es2.id = s2.session_id
              WHERE s2.question_id = s.question_id
                AND es2.student_id = es.student_id
                AND s2.is_final = 1
          )
        ORDER BY es.student_id, s.id
        """, (question_id,))
    return [CodeSubmission(row["submission_id"], row["student_id"], row["code"])
            for row in rows]


def analyse_question(question, *, now=None):
    """Compare an opted-in question's eligible submissions and store current pair rows.

    If the stored snapshot still matches the eligible submissions, stored rows (including
    teacher review decisions) are reused. Otherwise all rows for the question are replaced
    atomically so stale flags cannot appear as current.
    """
    if not question.similarity_enabled:
        raise ValueError("Similarity is not enabled for this question.")

    config = current_app.config
    shingle_size = int(config.get("SIMILARITY_SHINGLE_SIZE", SHINGLE_SIZE))
    min_score = float(config.get("SIMILARITY_MIN_SCORE", MIN_LOCAL_SCORE))
    flag_threshold = float(config.get("SIMILARITY_FLAG_THRESHOLD", FLAG_THRESHOLD))
    max_candidates = int(config.get("SIMILARITY_MAX_CANDIDATES", MAX_CANDIDATES))

    submissions = list_eligible_submissions(question.id)
    snapshot = snapshot_hash(submissions)
    existing = SimilarityPair.list_for_question(question.id)
    if existing and {pair.snapshot_hash for pair in existing} == {snapshot}:
        return ComparisonResult(question.exam_id, question.id, snapshot,
                                len(submissions), tuple(existing), False)

    db = get_db()
    if len(submissions) < 2:
        with db.transaction():
            db.execute("DELETE FROM similarity_pairs WHERE question_id = %s", (question.id,))
        return ComparisonResult(question.exam_id, question.id, snapshot,
                                len(submissions), (), False)

    candidates = select_candidate_pairs(
        submissions, starter_code=question.starter_code or "",
        shingle_size=shingle_size, min_local_score=min_score, max_candidates=max_candidates)
    created_at = clock.now() if now is None else now
    with db.transaction():
        db.execute("DELETE FROM similarity_pairs WHERE question_id = %s", (question.id,))
        for candidate in candidates:
            SimilarityPair.create(
                exam_id=question.exam_id, question_id=question.id,
                submission_a_id=candidate.submission_a_id,
                submission_b_id=candidate.submission_b_id,
                local_score=candidate.local_score,
                shared_features=candidate.shared_features,
                flagged=is_flagged(candidate.local_score, flag_threshold),
                snapshot_hash=snapshot, created_at=created_at)
    stored = SimilarityPair.list_for_question(question.id)
    return ComparisonResult(question.exam_id, question.id, snapshot,
                            len(submissions), tuple(stored), True)
