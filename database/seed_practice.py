"""Seed a small practice bank for LOCAL development (US-30).

Run from the project root, with the venv on:   python -m database.seed_practice

The seed is idempotent: a question whose title already exists in the bank is skipped, so
running it twice does not duplicate questions or test cases.
"""
from app.models.question import Question
from app.models.test_case import TestCase

PRACTICE_QUESTIONS = [
    {
        "title": "Add Two Numbers",
        "topic": "Arrays",
        "difficulty": "Easy",
        "statement": "Read two integers from one line and print their sum.",
        "starter_code": "a, b = map(int, input().split())\nprint(a + b)\n",
        "tests": [
            {"stdin": "2 3\n", "expected_stdout": "5\n", "is_hidden": False},
            {"stdin": "-4 10\n", "expected_stdout": "6\n", "is_hidden": True},
        ],
    },
    {
        "title": "Reverse a String",
        "topic": "Strings",
        "difficulty": "Easy",
        "statement": "Read one line of text and print it reversed.",
        "starter_code": "text = input()\nprint(text[::-1])\n",
        "tests": [
            {"stdin": "hello\n", "expected_stdout": "olleh\n", "is_hidden": False},
            {"stdin": "CodeExam\n", "expected_stdout": "maxEedoC\n", "is_hidden": True},
        ],
    },
    {
        "title": "Count Vowels",
        "topic": "Strings",
        "difficulty": "Medium",
        "statement": "Count the vowels in one line of text, ignoring case.",
        "starter_code": "text = input().lower()\nprint(sum(ch in 'aeiou' for ch in text))\n",
        "tests": [
            {"stdin": "CodeExam\n", "expected_stdout": "4\n", "is_hidden": False},
            {"stdin": "rhythm\n", "expected_stdout": "0\n", "is_hidden": True},
        ],
    },
    {
        "title": "Maximum Subarray",
        "topic": "Dynamic Programming",
        "difficulty": "Medium",
        "statement": "Read n, then n integers. Print the largest sum of a contiguous subarray.",
        "starter_code": "n = int(input())\nnums = list(map(int, input().split()))\n# print the maximum subarray sum\n",
        "tests": [
            {"stdin": "5\n-2 1 -3 4 -1\n", "expected_stdout": "4\n", "is_hidden": False},
            {"stdin": "3\n-5 -2 -9\n", "expected_stdout": "-2\n", "is_hidden": True},
        ],
    },
    {
        "title": "Climbing Stairs",
        "topic": "Dynamic Programming",
        "difficulty": "Easy",
        "statement": "Read n and print the number of ways to climb n stairs, taking 1 or 2 steps.",
        "starter_code": "n = int(input())\n# print the number of ways\n",
        "tests": [
            {"stdin": "5\n", "expected_stdout": "8\n", "is_hidden": False},
            {"stdin": "1\n", "expected_stdout": "1\n", "is_hidden": True},
        ],
    },
    {
        "title": "Binary Search",
        "topic": "Arrays",
        "difficulty": "Medium",
        "statement": "Read n, a sorted list of n integers, and a target. Print the target index, or -1.",
        "starter_code": "n = int(input())\nnums = list(map(int, input().split()))\ntarget = int(input())\n# print the index or -1\n",
        "tests": [
            {"stdin": "5\n1 3 5 7 9\n7\n", "expected_stdout": "3\n", "is_hidden": False},
            {"stdin": "4\n1 2 4 8\n3\n", "expected_stdout": "-1\n", "is_hidden": True},
        ],
    },
]


def _already_seeded(title):
    return Question.db().fetch_one(
        "SELECT id FROM questions WHERE exam_id IS NULL AND title = %s LIMIT 1", (title,)
    ) is not None


def seed_practice():
    """Insert the missing practice questions and return how many were created."""
    created = 0
    for position, item in enumerate(PRACTICE_QUESTIONS, start=1):
        if _already_seeded(item["title"]):
            continue
        question = Question.create(
            exam_id=None,
            author_id=None,
            title=item["title"],
            statement=item["statement"],
            starter_code=item["starter_code"],
            position=position,
            topic=item["topic"],
            difficulty=item["difficulty"],
        )
        for test in item["tests"]:
            TestCase.create(question.id, test["stdin"], test["expected_stdout"],
                            is_hidden=test["is_hidden"])
        created += 1
    return created


if __name__ == "__main__":
    from app import create_app

    app = create_app()
    with app.app_context():
        count = seed_practice()
        print(f"Created {count} practice question(s); "
              f"{Question.count_practice()} now in the bank.")
