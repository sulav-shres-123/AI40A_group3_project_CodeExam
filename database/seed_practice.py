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
        "starter_code": "a, b = map(int, input().split())\n# print the sum\n",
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
        "starter_code": "text = input()\n# print the text reversed\n",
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
        "starter_code": "text = input()\n# print how many vowels the text has\n",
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
    {
        "title": "Palindrome Check",
        "topic": "Strings",
        "difficulty": "Easy",
        "statement": "Read one line of text and print YES if it is a palindrome, otherwise NO.",
        "starter_code": "text = input()\n# print YES or NO\n",
        "tests": [
            {"stdin": "racecar\n", "expected_stdout": "YES\n", "is_hidden": False},
            {"stdin": "hello\n", "expected_stdout": "NO\n", "is_hidden": True},
        ],
    },
    {
        "title": "FizzBuzz",
        "topic": "General",
        "difficulty": "Easy",
        "statement": "Read n and print 1 to n, one per line. Use Fizz for multiples of 3, Buzz for multiples of 5, and FizzBuzz for multiples of both.",
        "starter_code": "n = int(input())\n# print FizzBuzz from 1 to n\n",
        "tests": [
            {"stdin": "5\n", "expected_stdout": "1\n2\nFizz\n4\nBuzz\n", "is_hidden": False},
            {"stdin": "15\n", "expected_stdout": "1\n2\nFizz\n4\nBuzz\nFizz\n7\n8\nFizz\nBuzz\n11\nFizz\n13\n14\nFizzBuzz\n", "is_hidden": True},
        ],
    },
    {
        "title": "Two Sum",
        "topic": "Arrays",
        "difficulty": "Medium",
        "statement": "Read n, n integers, and a target. Print the two 0-based indices that add up to the target, separated by a space. Exactly one answer exists.",
        "starter_code": "n = int(input())\nnums = list(map(int, input().split()))\ntarget = int(input())\n# print the two indices\n",
        "tests": [
            {"stdin": "4\n2 7 11 15\n9\n", "expected_stdout": "0 1\n", "is_hidden": False},
            {"stdin": "3\n3 2 4\n6\n", "expected_stdout": "1 2\n", "is_hidden": True},
        ],
    },
    {
        "title": "Factorial",
        "topic": "General",
        "difficulty": "Easy",
        "statement": "Read an integer n (0 <= n <= 12) and print n factorial.",
        "starter_code": "n = int(input())\n# print n!\n",
        "tests": [
            {"stdin": "5\n", "expected_stdout": "120\n", "is_hidden": False},
            {"stdin": "0\n", "expected_stdout": "1\n", "is_hidden": True},
        ],
    },
]


# Early versions of this seed shipped the full answer as the starter code for the first three
# questions. Local databases seeded back then still show the answer, so the seed replaces
# those exact starters. A teacher's own edits never match these strings and are left alone.
OLD_ANSWER_STARTERS = {
    "Add Two Numbers": "a, b = map(int, input().split())\nprint(a + b)\n",
    "Reverse a String": "text = input()\nprint(text[::-1])\n",
    "Count Vowels": "text = input().lower()\nprint(sum(ch in 'aeiou' for ch in text))\n",
}


def replace_answer_starters():
    """Swap the old answer-as-starter code for the hint starters; return rows changed."""
    db = Question.db()
    starters = {item["title"]: item["starter_code"] for item in PRACTICE_QUESTIONS}
    changed = 0
    with db.transaction():
        for title, old_code in OLD_ANSWER_STARTERS.items():
            where = "WHERE exam_id IS NULL AND title = %s AND starter_code = %s"
            row = db.fetch_one("SELECT COUNT(*) AS n FROM questions " + where,
                               (title, old_code))
            if row["n"]:
                db.execute("UPDATE questions SET starter_code = %s " + where,
                           (starters[title], title, old_code))
                changed += row["n"]
    return changed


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
        fixed = replace_answer_starters()
        if fixed:
            print(f"Replaced the answer starter code on {fixed} older practice question(s).")
        print(f"Created {count} practice question(s); "
              f"{Question.count_practice()} now in the bank.")
