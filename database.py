import os
import sqlite3
from contextlib import contextmanager

import numpy as np


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "instance", "edupredict.db")

STUDENT_FIELDS = (
    "attendance", "previous_marks", "internal_marks", "assignment_completion",
    "study_hours", "backlogs", "family_support", "internet_access",
    "financial_difficulty", "previous_failures",
)

SAMPLE_STUDENTS = [
    ("STU-1001", "Aarav Sharma", 19, "Male", 94, 82, 88, 96, 3.5, 0, 1, 1, 0, 0),
    ("STU-1002", "Maya Patel", 20, "Female", 88, 76, 80, 85, 2.8, 1, 1, 1, 0, 0),
    ("STU-1003", "Rohan Mehta", 21, "Male", 62, 54, 48, 58, 1.5, 3, 0, 1, 1, 2),
    ("STU-1004", "Ananya Iyer", 19, "Female", 98, 91, 94, 100, 4.2, 0, 1, 1, 0, 0),
    ("STU-1005", "Kabir Singh", 22, "Male", 71, 66, 59, 72, 2.1, 2, 1, 1, 0, 1),
    ("STU-1006", "Diya Nair", 20, "Female", 83, 68, 74, 80, 2.5, 1, 1, 1, 0, 0),
    ("STU-1007", "Ishaan Verma", 21, "Male", 48, 43, 38, 42, 0.8, 4, 0, 0, 1, 3),
    ("STU-1008", "Sara Khan", 18, "Female", 91, 85, 81, 93, 3.8, 0, 1, 1, 0, 0),
    ("STU-1009", "Arjun Das", 22, "Male", 67, 59, 52, 65, 1.7, 2, 0, 1, 1, 2),
    ("STU-1010", "Meera Reddy", 20, "Female", 78, 72, 69, 76, 2.4, 1, 1, 1, 0, 0),
    ("STU-1011", "Vivaan Joshi", 19, "Male", 56, 61, 45, 50, 1.2, 3, 1, 0, 0, 2),
    ("STU-1012", "Zoya Ali", 21, "Prefer not to say", 86, 79, 83, 89, 3.1, 0, 1, 1, 0, 0),
]


@contextmanager
def get_db():
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db():
    with get_db() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                age INTEGER NOT NULL,
                gender TEXT NOT NULL,
                attendance REAL NOT NULL,
                previous_marks REAL NOT NULL,
                internal_marks REAL NOT NULL,
                assignment_completion REAL NOT NULL,
                study_hours REAL NOT NULL,
                backlogs INTEGER NOT NULL,
                family_support INTEGER NOT NULL,
                internet_access INTEGER NOT NULL,
                financial_difficulty INTEGER NOT NULL,
                previous_failures INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        count = db.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        if count == 0:
            db.executemany(
                """INSERT INTO students (
                    student_id, name, age, gender, attendance, previous_marks,
                    internal_marks, assignment_completion, study_hours, backlogs,
                    family_support, internet_access, financial_difficulty, previous_failures
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                SAMPLE_STUDENTS,
            )
