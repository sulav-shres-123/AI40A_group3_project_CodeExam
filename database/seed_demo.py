"""Fill LOCAL development with demo classes, exams and Nepali-named students.

Run from the project root, with the venv on:   python -m database.seed_demo
Local `python run.py` calls this automatically when the dataset is missing (opt out with
AUTO_SEED_DEMO=false in .env).

Creates (idempotently, so running it again adds nothing twice):
  * 8 classes: SE, Ethical and AI each with Section A and Section B, plus CS200 A
    and SE301A A (demo classes)
  * 215 accounts: 1 admin, 1 teacher and 213 students (password: student-pass-123)
  * 8 exams: 6 section midterms, Demo Midterm (workspace test) and demo1
  * 15 questions across those exams, including sample and hidden test cases

For your own laptop only. Never run this on the real server.
"""
import random
from datetime import timedelta

from werkzeug.security import generate_password_hash

from app import create_app
from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.test_case import TestCase
from app.models.user import User
from app.services import clock

STUDENT_PASSWORD = "student-pass-123"
SEED = "codeexam-demo-2026"

FIRST_NAMES = [
    "Aarav", "Aayush", "Abhishek", "Anish", "Anjali", "Anusha", "Arjun", "Asmita",
    "Balram", "Barsha", "Bhavana", "Bibek", "Bikash", "Bimala", "Binita", "Bipana",
    "Deepak", "Deepika", "Dipesh", "Ganesh", "Gita", "Hari", "Hemant", "Janaki",
    "Kabita", "Kamala", "Kiran", "Krishna", "Laxmi", "Manisha", "Manoj", "Nabin",
    "Nirmala", "Pooja", "Prakash", "Pratik", "Rabina", "Rajesh", "Ram", "Ramesh",
    "Rojina", "Roshan", "Sabina", "Sagar", "Samjhana", "Sandesh", "Sanjay", "Sarita",
    "Shristi", "Sijan", "Suman", "Sunita", "Suraj", "Sujata", "Umesh", "Usha",
    "Yubraj", "Aakriti", "Ashok", "Diksha", "Krishna", "Muna", "Narayan", "Puspa",
]
SURNAMES = [
    "Adhikari", "Bhattarai", "Chaudhary", "Dahal", "Devkota", "Dhakal", "Ghimire",
    "Gurung", "Karki", "Khadka", "Khatiwada", "Lama", "Limbu", "Magar", "Maharjan",
    "Maskey", "Pandey", "Pangeni", "Poudel", "Rai", "Rana", "Regmi", "Sapkota",
    "Shah", "Sharma", "Shrestha", "Singh", "Subedi", "Tamang", "Thapa", "Tiwari",
    "Yadav",
]

CLASSES = [
    ("SE", "A"), ("SE", "B"),
    ("Ethical", "A"), ("Ethical", "B"),
    ("AI", "A"), ("AI", "B"),
]

# Demo classes from older local data; members are linked explicitly below.
EXTRA_CLASSES = [
    ("CS200", "A"),
    ("SE301A", "A"),
]

EXTRA_STUDENTS = [
    ("Rohan Sharma", "rohan@student.local"),
    ("Susmit Pokhrel", "sasmit@gmail.com"),
]

# exam title, class, status, opens relative to now, closes relative to now
EXAMS = [
    ("SE Section A Midterm Exam", ("SE", "A"), "published", -1, 5),
    ("SE Section B Midterm Exam", ("SE", "B"), "published", -1, 5),
    ("Ethical Section A Midterm Exam", ("Ethical", "A"), "published", -1, 5),
    ("Ethical Section B Midterm Exam", ("Ethical", "B"), "published", 1, 6),
    ("AI Section A Midterm Exam", ("AI", "A"), "published", -1, 5),
    ("AI Section B Midterm Exam", ("AI", "B"), "draft", 2, 7),
]

EXTRA_EXAMS = [
    {
        "title": "Demo Midterm (workspace test)",
        "class": ("CS200", "A"),
        "status": "published",
        "duration_minutes": 60,
        "opens_days": -1,
        "closes_days": 5,
        "questions": [
            {
                "title": "Reverse a Singly Linked List",
                "points": 10,
                "statement": "Read the values of a linked list, separated by spaces, from "
                             "standard input. Reverse the list and print its values, "
                             "separated by spaces.",
                "starter_code": "values = input().split()\n# Write your code here\n",
                "tests": [("1 2 3 4 5\n", "5 4 3 2 1\n", False), ("7\n", "7\n", False),
                          ("10 -3 8\n", "8 -3 10\n", True), ("4 4 2 9\n", "9 2 4 4\n", True)],
            },
            {
                "title": "Valid Parentheses",
                "points": 15,
                "statement": "Read one line containing only the brackets ()[]{}. Print True if "
                             "every bracket closes in the right order, otherwise print False.",
                "starter_code": "text = input()\n# Write your code here\n",
                "tests": [("()[]{}\n", "True\n", False), ("(]\n", "False\n", False),
                          ("{[()]}\n", "True\n", True), ("([)]\n", "False\n", True),
                          ("((\n", "False\n", True)],
            },
        ],
    },
    {
        "title": "demo1",
        "class": ("AI", "A"),
        "status": "published",
        "duration_minutes": 5,
        "opens_days": -1,
        "closes_days": 1,
        "questions": [
            {
                "title": "loop",
                "points": 10,
                "statement": "what is loop",
                "starter_code": "def solve():\n    # TODO: write your solution\n    pass\n",
                "tests": [("1", "2", True)],
            },
        ],
    },
]

QUESTIONS = [
    {
        "title": "Sum of Two Numbers",
        "statement": "Read two integers from standard input and print their sum.",
        "starter_code": "a, b = map(int, input().split())\n# Write your code here\n",
        "visible": [("2 3\n", "5\n")],
        "hidden": [("7 8\n", "15\n")],
    },
    {
        "title": "Reverse a String",
        "statement": "Read one line of text and print it reversed.",
        "starter_code": "text = input()\n# Write your code here\n",
        "visible": [("hello\n", "olleh\n")],
        "hidden": [("nepal\n", "lapan\n")],
    },
]


def ensure_user(name, email, password, role):
    user = User.find_by_email(email)
    return user if user else User.create(name, email, password, role)


def student_email(first, last, used_emails):
    base = f"{first}.{last}".lower().replace(" ", "")
    email = f"{base}@student.codeexam.local"
    number = 2
    while email in used_emails:
        email = f"{base}{number}@student.codeexam.local"
        number += 1
    return email


def seed_students(school_class, teacher, used_emails, used_names, shared_hash):
    rng = random.Random(f"{SEED}:{school_class.name}:{school_class.section}")
    target = rng.randint(31, 38)
    current = list(school_class.students())
    if len(current) >= target:
        return len(current), 0

    added = 0
    if school_class.name == "SE" and school_class.section == "A":
        sita = ensure_user("Sita Sharma", "student@codeexam.local", STUDENT_PASSWORD, "student")
        if school_class.add_student(sita.id):
            added += 1
            current = list(school_class.students())
            if len(current) >= target:
                return len(current), added

    while len(current) < target:
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(SURNAMES)
        name = f"{first} {last}"
        if name.lower() in used_names:
            continue
        email = student_email(first, last, used_emails)
        user = User.insert(name=name, email=email, password_hash=shared_hash,
                           role="student", active=1, must_change_password=0)
        school_class.add_student(user.id)
        used_emails.add(email)
        used_names.add(name.lower())
        current.append({"id": user.id, "name": name, "email": email})
        added += 1
    return len(current), added


def seed_questions(exam, teacher):
    if Question.list_for_exam(exam.id):
        return 0
    for item in QUESTIONS:
        question = Question.create(
            exam.id, teacher.id, item["title"], item["statement"],
            starter_code=item["starter_code"], points=10,
        )
        for stdin, expected in item["visible"]:
            TestCase.create(question.id, stdin, expected, is_hidden=False)
        for stdin, expected in item["hidden"]:
            TestCase.create(question.id, stdin, expected, is_hidden=True)
    return len(QUESTIONS)


def questions_missing_tests(exam, spec):
    """(question, demo spec) for demo questions an older seed left without any test.
    Without tests a question can't be submitted or graded."""
    items = {item["title"]: item for item in spec["questions"] if item.get("tests")}
    return [(question, items[question.title]) for question in Question.list_for_exam(exam.id)
            if question.title in items and not TestCase.all_for_question(question.id)]


def seed_extra_exam(exam, teacher, spec):
    if Question.list_for_exam(exam.id):
        for question, item in questions_missing_tests(exam, spec):
            question.update(statement=item["statement"], starter_code=item["starter_code"])
            for stdin, expected, is_hidden in item["tests"]:
                TestCase.create(question.id, stdin, expected, is_hidden=is_hidden)
        return 0
    for position, item in enumerate(spec["questions"], start=1):
        question = Question.create(
            exam.id, teacher.id, item["title"], item["statement"],
            starter_code=item["starter_code"], points=item["points"],
            position=position,
        )
        for stdin, expected, is_hidden in item.get("tests", []):
            TestCase.create(question.id, stdin, expected, is_hidden=is_hidden)
    return len(spec["questions"])


def _seed_demo_data(verbose=True):
    """Create any missing demo rows (inside the caller's app context)."""
    def say(*args):
        if verbose:
            print(*args)

    ensure_user("Suman Adhikari", "admin@codeexam.local", "admin-pass-123", "admin")
    teacher = ensure_user("Ramesh Bhattarai", "teacher@codeexam.local",
                          "teacher-pass-123", "teacher")

    all_users = User.list_all()
    used_emails = {user.email.lower() for user in all_users}
    used_names = {user.name.lower() for user in all_users}
    shared_hash = generate_password_hash(STUDENT_PASSWORD)

    extra_students = {}
    for name, email in EXTRA_STUDENTS:
        user = User.find_by_email(email)
        if user is None:
            user = User.insert(name=name, email=email.strip().lower(),
                               password_hash=shared_hash, role="student",
                               active=1, must_change_password=1)
        extra_students[email] = user
        used_emails.add(email.lower())
        used_names.add(name.lower())

    classes = {}
    for name, section in CLASSES + EXTRA_CLASSES:
        school_class = SchoolClass.find_by_name_section(name, section)
        if school_class is None:
            school_class = SchoolClass.create(name, section, teacher.id)
            say(f"Created class: {name} Section {section}")
        classes[(name, section)] = school_class

    for (name, section), school_class in classes.items():
        if (name, section) not in CLASSES:
            continue
        total, added = seed_students(school_class, teacher, used_emails, used_names,
                                     shared_hash)
        say(f"Class {name} Section {section}: {total} students ({added} added)")

    sita = ensure_user("Sita Sharma", "student@codeexam.local",
                       STUDENT_PASSWORD, "student")
    demo_class = classes[("CS200", "A")]
    for student in (sita, extra_students["rohan@student.local"],
                    extra_students["sasmit@gmail.com"]):
        demo_class.add_student(student.id)

    now = clock.now()
    for title, key, status, opens_days, closes_days in EXAMS:
        exam = Exam.find_one_where(title=title, teacher_id=teacher.id)
        if exam is None:
            exam = Exam.create(
                teacher.id, title, 90, language="python",
                opens_at=now + timedelta(days=opens_days),
                closes_at=now + timedelta(days=closes_days),
                status=status,
            )
            say(f"Created exam: {title} ({status})")
        school_class = classes[key]
        if school_class.id not in exam.class_ids():
            exam.set_classes(list(exam.class_ids()) + [school_class.id])
        questions_added = seed_questions(exam, teacher)
        if questions_added:
            say(f"  Added {questions_added} questions to: {title}")

    for spec in EXTRA_EXAMS:
        exam = Exam.find_one_where(title=spec["title"], teacher_id=teacher.id)
        if exam is None:
            exam = Exam.create(
                teacher.id, spec["title"], spec["duration_minutes"],
                language="python",
                opens_at=now + timedelta(days=spec["opens_days"]),
                closes_at=now + timedelta(days=spec["closes_days"]),
                status=spec["status"],
            )
            say(f"Created exam: {spec['title']} ({spec['status']})")
        school_class = classes[spec["class"]]
        if school_class.id not in exam.class_ids():
            exam.set_classes(list(exam.class_ids()) + [school_class.id])
        questions_added = seed_extra_exam(exam, teacher, spec)
        if questions_added:
            say(f"  Added {questions_added} questions to: {spec['title']}")

    say(f"\nDone. Demo students password: {STUDENT_PASSWORD}")
    say("Teacher login: teacher@codeexam.local / teacher-pass-123")
    say("Admin login: admin@codeexam.local / admin-pass-123")


def seed_demo(app=None, verbose=True):
    app = app or create_app()
    with app.app_context():
        _seed_demo_data(verbose=verbose)


def _demo_data_present():
    """True when the complete demo dataset is already in the current database."""
    db = get_db()
    if User.find_by_email("admin@codeexam.local") is None:
        return False
    teacher = User.find_by_email("teacher@codeexam.local")
    if teacher is None:
        return False
    if int(db.fetch_one("SELECT COUNT(*) AS n FROM users")["n"]) < 215:
        return False
    for name, section in CLASSES + EXTRA_CLASSES:
        if SchoolClass.find_by_name_section(name, section) is None:
            return False
    for title, *_rest in EXAMS:
        if Exam.find_one_where(title=title, teacher_id=teacher.id) is None:
            return False
    for spec in EXTRA_EXAMS:
        exam = Exam.find_one_where(title=spec["title"], teacher_id=teacher.id)
        if exam is None or questions_missing_tests(exam, spec):
            return False
    expected_questions = (len(EXAMS) * len(QUESTIONS)
                          + sum(len(spec["questions"]) for spec in EXTRA_EXAMS))
    count = db.fetch_one(
        "SELECT COUNT(*) AS n FROM questions WHERE exam_id IS NOT NULL")["n"]
    return int(count) >= expected_questions


def seed_demo_if_needed(app=None, verbose=False):
    """Seed only when the demo dataset is missing. Returns True if it seeded."""
    app = app or create_app()
    with app.app_context():
        if _demo_data_present():
            return False
        _seed_demo_data(verbose=verbose)
        return True


if __name__ == "__main__":
    from database.local_setup import ensure_local_schema

    app = create_app()
    with app.app_context():
        ensure_local_schema()
    seed_demo(app)
