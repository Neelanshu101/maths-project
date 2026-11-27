"""Train reproducible demonstration models on an explicitly synthetic dataset."""
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, roc_auc_score


FEATURES = [
    "attendance", "previous_marks", "internal_marks", "assignment_completion",
    "study_hours", "backlogs", "family_support", "internet_access",
    "financial_difficulty", "previous_failures",
]
def generate_synthetic_dataset(path, rows=2400):
    """Generate fixed-seed demonstration examples; labels are rule-derived, not real outcomes."""
    rng = np.random.default_rng(2025)
    attendance = rng.uniform(35, 100, rows)
    previous_marks = rng.uniform(25, 98, rows)
    internal_marks = rng.uniform(20, 100, rows)
    assignment_completion = rng.uniform(15, 100, rows)
    study_hours = rng.uniform(0, 7, rows)
    backlogs = rng.poisson(1.2, rows).clip(0, 8)
    family_support = rng.binomial(1, 0.72, rows)
    internet_access = rng.binomial(1, 0.88, rows)
    financial_difficulty = rng.binomial(1, 0.24, rows)
    previous_failures = rng.poisson(0.55, rows).clip(0, 6)
    frame = pd.DataFrame({
        "attendance": attendance, "previous_marks": previous_marks,
        "internal_marks": internal_marks, "assignment_completion": assignment_completion,
        "study_hours": study_hours, "backlogs": backlogs,
        "family_support": family_support, "internet_access": internet_access,
        "financial_difficulty": financial_difficulty, "previous_failures": previous_failures,
    })
    noise = rng.normal(0, 5, rows)
    frame["expected_marks"] = np.clip(
        0.20 * previous_marks + 0.28 * internal_marks
        + 0.16 * attendance + 0.14 * assignment_completion
        + 2.3 * study_hours - 2.5 * backlogs + noise, 0, 100,
    )
    dropout_score = (
        0.045 * (75 - attendance).clip(0)
        + 0.035 * (60 - previous_marks).clip(0)
        + 0.055 * (60 - internal_marks).clip(0)
        + 0.75 * backlogs + 0.72 * previous_failures
        + 1.05 * financial_difficulty + 0.55 * (1 - family_support)
        + 0.4 * (1 - internet_access) - 0.2 * study_hours
        + rng.normal(0, 0.7, rows)
    )
    frame["dropout"] = (dropout_score > 2.5).astype(int)
    frame["passed"] = (frame["expected_marks"] >= 40).astype(int)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    frame.to_csv(path, index=False)
    return frame


def train_models(dataset_path, model_dir):
    frame = generate_synthetic_dataset(dataset_path)
    os.makedirs(model_dir, exist_ok=True)
    x_train, x_test, y_train, y_test = train_test_split(
        frame[FEATURES], frame["expected_marks"], test_size=0.2, random_state=42,
    )
    performance = RandomForestRegressor(
        n_estimators=180, min_samples_leaf=3, random_state=42, n_jobs=-1,
    ).fit(x_train, y_train)
    perf_mae = mean_absolute_error(y_test, performance.predict(x_test))

    x_train, x_test, y_train, y_test = train_test_split(
        frame[FEATURES], frame["passed"], test_size=0.2, random_state=42,
        stratify=frame["passed"],
    )
    pass_model = RandomForestClassifier(
        n_estimators=180, min_samples_leaf=3, class_weight="balanced",
        random_state=42, n_jobs=-1,
    ).fit(x_train, y_train)
    pass_auc = roc_auc_score(y_test, pass_model.predict_proba(x_test)[:, 1])

    x_train, x_test, y_train, y_test = train_test_split(
        frame[FEATURES], frame["dropout"], test_size=0.2, random_state=42,
        stratify=frame["dropout"],
    )
    dropout = RandomForestClassifier(
        n_estimators=180, min_samples_leaf=3, class_weight="balanced",
        random_state=42, n_jobs=-1,
    ).fit(x_train, y_train)
    auc = roc_auc_score(y_test, dropout.predict_proba(x_test)[:, 1])
    joblib.dump(performance, os.path.join(model_dir, "performance_model.joblib"))
    joblib.dump(pass_model, os.path.join(model_dir, "pass_model.joblib"))
    joblib.dump(dropout, os.path.join(model_dir, "dropout_model.joblib"))
    return {
        "performance_mae": round(float(perf_mae), 2),
        "pass_auc": round(float(pass_auc), 3),
        "dropout_auc": round(float(auc), 3),
    }


def load_or_train_models(base_dir):
    model_dir = os.path.join(base_dir, "models")
    dataset_path = os.path.join(base_dir, "dataset", "synthetic_students.csv")
    performance_path = os.path.join(model_dir, "performance_model.joblib")
    pass_path = os.path.join(model_dir, "pass_model.joblib")
    dropout_path = os.path.join(model_dir, "dropout_model.joblib")
    if not (os.path.exists(performance_path) and os.path.exists(pass_path) and os.path.exists(dropout_path)):
        train_models(dataset_path, model_dir)
    return {
        "performance": joblib.load(performance_path),
        "pass": joblib.load(pass_path),
        "dropout": joblib.load(dropout_path),
    }


def _features(student):
    return pd.DataFrame([{field: float(student[field]) for field in FEATURES}], columns=FEATURES)


def predict_performance(models, student):
    expected = float(np.clip(models["performance"].predict(_features(student))[0], 0, 100))
    fail_probability = float(models["pass"].predict_proba(_features(student))[0][0])
    dropout_probability = float(models["dropout"].predict_proba(_features(student))[0][1])
    level = "High" if dropout_probability >= 0.65 else ("Medium" if dropout_probability >= 0.35 else "Low")
    return {
        "expected_marks": round(expected, 1),
        "category": "Advanced" if expected >= 80 else ("Proficient" if expected >= 65 else ("Developing" if expected >= 50 else "Needs support")),
        "pass_probability": round(100 * (1 - fail_probability), 1),
        "fail_probability": round(100 * fail_probability, 1),
        "risk": level,
        "model_note": "Pass/fail and risk probabilities are separate model estimates from a synthetic demonstration dataset.",
    }


def predict_dropout(models, student):
    features = _features(student)
    probability = float(models["dropout"].predict_proba(features)[0][1])
    risk = "High" if probability >= 0.65 else ("Medium" if probability >= 0.35 else "Low")
    candidates = [
        (max(0, 75 - float(student["attendance"])) / 75, "Attendance is below the 75% support threshold.", "Create an attendance support plan and check in weekly."),
        (max(0, 60 - float(student["previous_marks"])) / 60, "Previous academic marks indicate a learning gap.", "Arrange subject-specific tutoring and a progress review."),
        (max(0, 60 - float(student["internal_marks"])) / 60, "Internal assessment results are below the expected level.", "Offer additional academic sessions before the next assessment."),
        (float(student["backlogs"]) / 4, "Multiple backlog subjects increase academic pressure.", "Prioritise backlog subjects with an advisor and a catch-up timetable."),
        (float(student["previous_failures"]) / 3, "Previous failed subjects may need targeted support.", "Review previous results with an academic counsellor."),
        (float(student["financial_difficulty"]), "Financial difficulty may affect study continuity.", "Connect the student with the college financial-aid office."),
        (1 - int(student["family_support"]), "Limited family support may reduce available support.", "Offer a counsellor check-in and identify a trusted support contact."),
        (1 - int(student["internet_access"]), "Limited internet access may restrict learning resources.", "Provide campus computer-lab access and offline learning materials."),
        (max(0, 2 - float(student["study_hours"])) / 2, "Low study engagement may affect academic progress.", "Agree on a manageable weekly study routine with a mentor."),
        (max(0, 80 - float(student["assignment_completion"])) / 80, "Some assignments may remain incomplete.", "Break pending assignments into small milestones and follow up."),
    ]
    factors = [item[1] for item in sorted(candidates, key=lambda item: item[0], reverse=True) if item[0] > 0.12][:3]
    recommendations = [item[2] for item in sorted(candidates, key=lambda item: item[0], reverse=True) if item[0] > 0.12][:3]
    if not factors:
        factors = ["No major risk factors were detected in the supplied indicators."]
        recommendations = ["Continue regular academic check-ins and maintain current study habits."]
    return {
        "risk": risk,
        "probability": round(probability * 100, 1),
        "contributing_factors": factors,
        "recommendations": recommendations,
        "model_note": "This is a screening estimate from a synthetic demonstration dataset, not a validated clinical or academic decision.",
    }


if __name__ == "__main__":
    base = os.path.abspath(os.path.dirname(__file__))
    print("Training on clearly labelled synthetic demonstration data...")
    print(train_models(os.path.join(base, "dataset", "synthetic_students.csv"), os.path.join(base, "models")))
