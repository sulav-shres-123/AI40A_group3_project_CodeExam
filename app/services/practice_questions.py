"""Form validation for student-authored practice questions and teacher moderation (US-60/61)."""
MAX_TITLE = 255
MAX_TOPIC = 120
MAX_TEST_CASES = 100
MAX_REJECTION_REASON = 500
DEFAULT_TOPIC = "General"
DEFAULT_DIFFICULTY = "Medium"
DIFFICULTIES = ("Easy", "Medium", "Hard")


def _hidden_flags(raw_flags):
    """Each HTML row posts a hidden '0' followed by the checkbox '1' when ticked."""
    if "0" not in raw_flags:
        return [value not in ("", "0", "false", "False") for value in raw_flags]
    flags = []
    for value in raw_flags:
        if value == "0":
            flags.append(False)
        elif value == "1" and flags:
            flags[-1] = True
    return flags


def read_tests(form):
    """Return (tests, errors) from test_stdin/test_expected/test_is_hidden form lists."""
    stdins = form.getlist("test_stdin")
    expecteds = form.getlist("test_expected")
    count = max(len(stdins), len(expecteds))
    if count == 0:
        return [], ["Add at least one test case."]
    if count > MAX_TEST_CASES:
        return [], [f"Add no more than {MAX_TEST_CASES} test cases."]

    flags = _hidden_flags(form.getlist("test_is_hidden"))
    tests, errors = [], []
    for index in range(count):
        stdin = stdins[index] if index < len(stdins) else ""
        expected = expecteds[index] if index < len(expecteds) else ""
        if not stdin.strip() and not expected.strip():
            errors.append(f"Test case {index + 1} needs an input or an expected output.")
        tests.append({
            "stdin": stdin,
            "expected_stdout": expected,
            "is_hidden": flags[index] if index < len(flags) else False,
        })
    return tests, errors


def read_question_form(form):
    """Return (values, errors) for the editable text fields of a practice question."""
    values = {
        "title": (form.get("title") or "").strip(),
        "statement": (form.get("statement") or "").strip(),
        "starter_code": form.get("starter_code") or "",
        "topic": (form.get("topic") or DEFAULT_TOPIC).strip() or DEFAULT_TOPIC,
        "difficulty": (form.get("difficulty") or DEFAULT_DIFFICULTY).strip(),
    }
    errors = []
    if not values["title"]:
        errors.append("Title is required.")
    elif len(values["title"]) > MAX_TITLE:
        errors.append(f"Title must be {MAX_TITLE} characters or fewer.")
    if not values["statement"]:
        errors.append("Statement is required.")
    if len(values["topic"]) > MAX_TOPIC:
        errors.append(f"Topic must be {MAX_TOPIC} characters or fewer.")
    if values["difficulty"] not in DIFFICULTIES:
        errors.append("Difficulty must be one of: Easy, Medium, Hard.")
    return values, errors


def read_rejection_reason(form):
    """Return (reason, errors); a rejection needs a short non-empty reason (US-61)."""
    raw = form.get("rejection_reason") or ""
    reason = raw.strip()
    errors = []
    if not reason:
        errors.append("Give a short reason for rejecting this question.")
    elif len(reason) > MAX_REJECTION_REASON:
        errors.append(f"Reason must be {MAX_REJECTION_REASON} characters or fewer.")
    return reason, errors
