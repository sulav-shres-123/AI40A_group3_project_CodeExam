"""Fill LOCAL development with demo classes, exams and Nepali-named students.

Run from the project root, with the venv on:   python -m database.seed_demo

Creates (idempotently, so running it again adds nothing twice):
  * 6 classes: SE, Ethical and AI, each with Section A and Section B
  * 30-40 students per class with Nepali names (password: student-pass-123)
  * 6 exams, one per class, each with 2 questions and visible + hidden tests

For your own laptop only. Never run this on the real server.
"""
import random
from datetime import timedelta

from werkzeug.security import generate_password_hash

from app import create_app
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

# exam title, class, status, opens relative to now, closes relative to now
EXAMS = [
    ("SE Section A Midterm Exam", ("SE", "A"), "published", -1, 5),
    ("SE Section B Midterm Exam", ("SE", "B"), "published", -1, 5),
    ("Ethical Section A Midterm Exam", ("Ethical", "A"), "published", -1, 5),
    ("Ethical Section B Midterm Exam", ("Ethical", "B"), "published", 1, 6),
    ("AI Section A Midterm Exam", ("AI", "A"), "published", -1, 5),
    ("AI Section B Midterm Exam", ("AI", "B"), "draft", 2, 7),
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


app = create_app()
with app.app_context():
    ensure_user("Suman Adhikari", "admin@codeexam.local", "admin-pass-123", "admin")
    teacher = ensure_user("Ramesh Bhattarai", "teacher@codeexam.local",
                          "teacher-pass-123", "teacher")

    all_users = User.list_all()
    used_emails = {user.email.lower() for user in all_users}
    used_names = {user.name.lower() for user in all_users}
    shared_hash = generate_password_hash(STUDENT_PASSWORD)

    classes = {}
    for name, section in CLASSES:
        school_class = SchoolClass.find_by_name_section(name, section)
        if school_class is None:
            school_class = SchoolClass.create(name, section, teacher.id)
            print(f"Created class: {name} Section {section}")
        classes[(name, section)] = school_class

    for (name, section), school_class in classes.items():
        total, added = seed_students(school_class, teacher, used_emails, used_names, shared_hash)
        print(f"Class {name} Section {section}: {total} students ({added} added)")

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
            print(f"Created exam: {title} ({status})")
        school_class = classes[key]
        if school_class.id not in exam.class_ids():
            exam.set_classes(list(exam.class_ids()) + [school_class.id])
        questions_added = seed_questions(exam, teacher)
        if questions_added:
            print(f"  Added {questions_added} questions to: {title}")

    print(f"\nDone. Demo students password: {STUDENT_PASSWORD}")
    print(f"Teacher login: teacher@codeexam.local / teacher-pass-123")
