import csv
import io
import os
from datetime import datetime
from functools import wraps

import numpy as np
from flask import Flask, Response, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import STUDENT_FIELDS, get_db, init_db
from train_model import load_or_train_models, predict_dropout, predict_performance


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("EDUPREDICT_SECRET", "local-demo-key-change-before-deployment")
app.config["JSON_SORT_KEYS"] = False

DEMO_EMAIL = "admin@edupredict.edu"
DEMO_PASSWORD_HASH = generate_password_hash("demo1234")
models = load_or_train_models(BASE_DIR)
init_db()


@app.context_processor
def inject_workspace_dates():
    today = datetime.now()
    start_year = today.year if today.month >= 9 else today.year - 1
    academic_year = f"{start_year}–{str(start_year + 1)[-2:]}"
    return {
        "current_date": today.strftime("%A, %B %d, %Y").replace(" 0", " "),
        "academic_year": academic_year,
    }


def api_or_page_login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("authenticated"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Please sign in to continue."}), 401
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def read_student_input(payload):
    """Validate form/API input and return fields with their database types."""
    required = {
        "student_id": ("Student ID", str),
        "name": ("Student name", str),
        "age": ("Age", int),
        "gender": ("Gender", str),
        "attendance": ("Attendance", float),
        "previous_marks": ("Previous marks", float),
        "internal_marks": ("Internal marks", float),
        "assignment_completion": ("Assignment completion", float),
        "study_hours": ("Study hours", float),
        "backlogs": ("Backlog subjects", int),
        "family_support": ("Family support", int),
        "internet_access": ("Internet access", int),
        "financial_difficulty": ("Financial difficulty", int),
        "previous_failures": ("Previous failures", int),
    }
    values = {}
    errors = []
    for key, (label, kind) in required.items():
        raw = payload.get(key)
        if raw is None or str(raw).strip() == "":
            errors.append(f"{label} is required.")
            continue
        try:
            value = kind(raw)
        except (TypeError, ValueError):
            errors.append(f"{label} must be a valid {kind.__name__}.")
            continue
        values[key] = value

    if errors:
        raise ValueError(" ".join(errors))
    if not values["student_id"].strip() or len(values["student_id"]) > 24:
        raise ValueError("Student ID must be between 1 and 24 characters.")
    if not values["name"].strip() or len(values["name"]) > 100:
        raise ValueError("Student name must be between 1 and 100 characters.")
    if not 16 <= values["age"] <= 100:
        raise ValueError("Age must be between 16 and 100.")
    if values["gender"] not in {"Female", "Male", "Non-binary", "Prefer not to say"}:
        raise ValueError("Choose a valid gender option.")
    for key in ("attendance", "previous_marks", "internal_marks", "assignment_completion"):
        if not 0 <= values[key] <= 100:
            raise ValueError(f"{required[key][0]} must be between 0 and 100.")
    if not 0 <= values["study_hours"] <= 24:
        raise ValueError("Study hours must be between 0 and 24.")
    for key in ("backlogs", "previous_failures"):
        if not 0 <= values[key] <= 30:
            raise ValueError(f"{required[key][0]} must be between 0 and 30.")
    for key in ("family_support", "internet_access", "financial_difficulty"):
        if values[key] not in (0, 1):
            raise ValueError(f"{required[key][0]} must be yes or no.")
    values["name"] = values["name"].strip()
    values["student_id"] = values["student_id"].strip()
    return values


def model_row(student):
    return {field: student[field] for field in STUDENT_FIELDS}


@app.get("/")
def home():
    return redirect(url_for("dashboard") if session.get("authenticated") else url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("authenticated"):
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        payload = request.get_json(silent=True) or request.form
        email = str(payload.get("email", "")).strip().lower()
        password = str(payload.get("password", ""))
        if email == DEMO_EMAIL and check_password_hash(DEMO_PASSWORD_HASH, password):
            session["authenticated"] = True
            session["email"] = email
            return jsonify({"ok": True, "redirect": url_for("dashboard")})
        return jsonify({"error": "That email and password combination was not recognised."}), 401
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/dashboard")
@api_or_page_login_required
def dashboard():
    return render_template("dashboard.html", active_page="dashboard", page_title="Overview")


@app.get("/students")
@api_or_page_login_required
def students_page():
    return render_template("students.html", active_page="students", page_title="Students")


@app.get("/performance")
@api_or_page_login_required
def performance_page():
    return render_template("performance.html", active_page="performance", page_title="Performance prediction")


@app.get("/dropout")
@api_or_page_login_required
def dropout_page():
    return render_template("dropout.html", active_page="dropout", page_title="Dropout risk")


@app.get("/analytics")
@api_or_page_login_required
def analytics_page():
    return render_template("analytics.html", active_page="analytics", page_title="Analytics & reports")


@app.get("/about")
@api_or_page_login_required
def about_page():
    return render_template("about.html", active_page="about", page_title="About the project")


@app.get("/api/dashboard")
@api_or_page_login_required
def dashboard_data():
    with get_db() as db:
        students = [dict(row) for row in db.execute("SELECT * FROM students ORDER BY name").fetchall()]
    risk_predictions = [(student, predict_dropout(models, model_row(student))) for student in students]
    marks = [predict_performance(models, model_row(student))["expected_marks"] for student in students]
    high_risk = []
    for student, prediction in sorted(risk_predictions, key=lambda pair: pair[1]["probability"], reverse=True):
        if prediction["risk"] == "High":
            high_risk.append({
                "student_id": student["student_id"],
                "name": student["name"],
                "attendance": student["attendance"],
                "probability": prediction["probability"],
            })
    return jsonify({
        "total_students": len(students),
        "at_risk": sum(prediction["risk"] in ("Medium", "High") for _, prediction in risk_predictions),
        "dropout_rate": round(float(np.mean([p["probability"] for _, p in risk_predictions])), 1) if students else 0,
        "average_performance": round(float(np.mean(marks)), 1) if marks else 0,
        "performance_distribution": [
            {"label": label, "count": sum(1 for mark in marks if low <= mark < high)}
            for label, low, high in [
                ("Needs support", 0, 50), ("Developing", 50, 65),
                ("Proficient", 65, 80), ("Advanced", 80, 101),
            ]
        ],
        "risk_distribution": [
            {"label": label, "count": sum(p["risk"] == label for _, p in risk_predictions)}
            for label in ("Low", "Medium", "High")
        ],
        "recent_students": [
            {"name": s["name"], "student_id": s["student_id"], "created_at": s["created_at"]}
            for s in sorted(students, key=lambda row: row["created_at"], reverse=True)[:5]
        ],
        "high_risk_students": high_risk[:5],
    })


@app.route("/api/students", methods=["GET", "POST"])
@api_or_page_login_required
def students_api():
    if request.method == "GET":
        query = request.args.get("q", "").strip()
        gender = request.args.get("gender", "").strip()
        with get_db() as db:
            rows = db.execute(
                """SELECT * FROM students
                   WHERE (? = '' OR student_id LIKE ? OR name LIKE ?)
                     AND (? = '' OR gender = ?)
                   ORDER BY name""",
                (query, f"%{query}%", f"%{query}%", gender, gender),
            ).fetchall()
        records = []
        for row in rows:
            student = dict(row)
            student["risk"] = predict_dropout(models, model_row(student))["risk"]
            student["predicted_marks"] = predict_performance(models, model_row(student))["expected_marks"]
            records.append(student)
        return jsonify(records)

    try:
        values = read_student_input(request.get_json(silent=True) or {})
        with get_db() as db:
            db.execute(
                f"INSERT INTO students ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                tuple(values.values()),
            )
        return jsonify({"ok": True}), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        if "UNIQUE constraint failed" in str(exc):
            return jsonify({"error": "That student ID is already in use."}), 409
        raise


@app.route("/api/students/<int:student_pk>", methods=["PUT", "DELETE"])
@api_or_page_login_required
def student_record_api(student_pk):
    with get_db() as db:
        exists = db.execute("SELECT id FROM students WHERE id = ?", (student_pk,)).fetchone()
        if not exists:
            return jsonify({"error": "Student record not found."}), 404
        if request.method == "DELETE":
            db.execute("DELETE FROM students WHERE id = ?", (student_pk,))
            return jsonify({"ok": True})
        try:
            values = read_student_input(request.get_json(silent=True) or {})
            assignments = ", ".join(f"{key} = ?" for key in values)
            db.execute(
                f"UPDATE students SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (*values.values(), student_pk),
            )
            return jsonify({"ok": True})
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                return jsonify({"error": "That student ID is already in use."}), 409
            raise


@app.post("/api/predict/performance")
@api_or_page_login_required
def performance_prediction_api():
    try:
        values = read_student_input(request.get_json(silent=True) or {})
        return jsonify(predict_performance(models, values))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.post("/api/predict/dropout")
@api_or_page_login_required
def dropout_prediction_api():
    try:
        values = read_student_input(request.get_json(silent=True) or {})
        return jsonify(predict_dropout(models, values))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.get("/api/analytics")
@api_or_page_login_required
def analytics_api():
    with get_db() as db:
        students = [dict(row) for row in db.execute("SELECT * FROM students ORDER BY name").fetchall()]
    rows = []
    for student in students:
        performance = predict_performance(models, model_row(student))
        dropout = predict_dropout(models, model_row(student))
        rows.append({
            "student_id": student["student_id"], "name": student["name"],
            "attendance": student["attendance"], "expected_marks": performance["expected_marks"],
            "risk": dropout["risk"], "risk_probability": dropout["probability"],
        })
    return jsonify(rows)


@app.get("/api/students.csv")
@api_or_page_login_required
def export_students():
    with get_db() as db:
        students = [dict(row) for row in db.execute("SELECT * FROM students ORDER BY name").fetchall()]
    output = io.StringIO()
    fields = list(STUDENT_FIELDS) + ["predicted_marks", "dropout_risk", "dropout_probability"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for student in students:
        performance = predict_performance(models, model_row(student))
        dropout = predict_dropout(models, model_row(student))
        writer.writerow({
            **{field: student[field] for field in STUDENT_FIELDS},
            "predicted_marks": performance["expected_marks"],
            "dropout_risk": dropout["risk"],
            "dropout_probability": dropout["probability"],
        })
    return Response(
        output.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=edupredict-student-report.csv"},
    )


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=int(os.environ.get("PORT", "5000")))
