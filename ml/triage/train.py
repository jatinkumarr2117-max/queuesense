from pathlib import Path
import json
import re
import warnings

import joblib
import numpy as np
import pandas as pd

from lightgbm import LGBMClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    classification_report,
    confusion_matrix,
    recall_score,
)
from sklearn.utils.class_weight import compute_sample_weight

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
ARTIFACT_DIR = Path(__file__).resolve().parent / "artifacts"

INTAKE_FILE = DATA_DIR / "intake_train.csv"
LABEL_FILE = DATA_DIR / "train_labels.csv"

ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

NUMERIC_FEATURES = [
    "age_years",
    "age_months",
    "bp_systolic",
    "bp_diastolic",
    "pulse_bpm",
    "temp_c",
    "spo2_pct",
    "hour",
    "weekday",
]

CATEGORICAL_FEATURES = [
    "sex",
    "pregnant",
    "arrival_mode",
]


def clean_text(value):
    if pd.isna(value):
        return ""

    value = str(value).lower()
    value = re.sub(r"[^a-zA-Z0-9\u0900-\u097F\s]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def prepare_data():

    intake = pd.read_csv(INTAKE_FILE)
    labels = pd.read_csv(LABEL_FILE)

    df = intake.merge(
        labels,
        on="visit_id",
        how="inner",
        validate="one_to_one",
    )

    df["arrival_ts"] = pd.to_datetime(
        df["arrival_ts"],
        errors="coerce",
    )

    if df["arrival_ts"].isna().any():
        raise ValueError("Invalid arrival timestamps found.")

    df = df.sort_values("arrival_ts").reset_index(drop=True)

    for column in [
        "chief_complaint",
        "known_conditions",
        "current_medications",
    ]:
        df[column] = df[column].apply(clean_text)

    df["combined_text"] = (
        df["chief_complaint"]
        + " "
        + df["known_conditions"]
        + " "
        + df["current_medications"]
    )

    df["hour"] = df["arrival_ts"].dt.hour
    df["weekday"] = df["arrival_ts"].dt.dayofweek

    # Convert Fahrenheit to Celsius when stored in temp_c.
    mask = df["temp_c"].between(86, 113)

    df.loc[mask, "temp_c"] = (
        df.loc[mask, "temp_c"] - 32
    ) * 5 / 9

    ranges = {
        "age_years": (0, 120),
        "age_months": (0, 1440),
        "bp_systolic": (20, 260),
        "bp_diastolic": (20, 260),
        "pulse_bpm": (25, 250),
        "temp_c": (30, 45),
        "spo2_pct": (50, 100),
    }

    for column, (low, high) in ranges.items():

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )

        df.loc[
            ~df[column].between(low, high),
            column,
        ] = np.nan

    for column in CATEGORICAL_FEATURES:
        df[column] = (
            df[column]
            .fillna("UNKNOWN")
            .astype(str)
            .str.strip()
            .replace("", "UNKNOWN")
        )

    df["pregnant"] = df["pregnant"].replace(
        {"nan": "UNKNOWN", "None": "UNKNOWN"}
    )

    df = df.dropna(
        subset=["triage_level", "department"]
    ).copy()

    return df


def build_pipeline():

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "text",
                TfidfVectorizer(
                    max_features=12000,
                    ngram_range=(1, 2),
                    sublinear_tf=True,
                    min_df=2,
                ),
                "combined_text",
            ),
            (
                "numeric",
                Pipeline([
                    ("imputer", SimpleImputer(strategy="median")),
                ]),
                NUMERIC_FEATURES,
            ),
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore"),
                CATEGORICAL_FEATURES,
            ),
        ],
        remainder="drop",
    )

    classifier = LGBMClassifier(
        objective="multiclass",
        n_estimators=300,
        learning_rate=0.04,
        num_leaves=31,
        min_child_samples=25,
        reg_lambda=1.0,
        random_state=42,
        verbosity=-1,
        n_jobs=-1,
    )

    return Pipeline([
        ("preprocessor", preprocessor),
        ("classifier", classifier),
    ])


def evaluate_model(name, model, X_val, y_val):

    predictions = model.predict(X_val)

    print("\n" + "=" * 60)
    print(name)
    print("=" * 60)

    accuracy = accuracy_score(y_val, predictions)

    macro_f1 = f1_score(
        y_val,
        predictions,
        average="macro",
        zero_division=0,
    )

    print("Accuracy:", round(accuracy, 4))
    print("Macro F1:", round(macro_f1, 4))

    print("\nClassification report:")
    print(classification_report(
        y_val,
        predictions,
        zero_division=0,
    ))

    print("Confusion matrix:")
    print(confusion_matrix(y_val, predictions))

    return predictions, accuracy, macro_f1


def main():

    print("\nLoading training data...", flush=True)

    df = prepare_data()

    print("Total records:", len(df), flush=True)

    split_date = pd.Timestamp("2026-08-24")

    train_df = df[df["arrival_ts"] < split_date].copy()
    val_df = df[df["arrival_ts"] >= split_date].copy()

    print("Training records:", len(train_df), flush=True)
    print("Validation records:", len(val_df), flush=True)

    if train_df.empty or val_df.empty:
        raise ValueError("Invalid chronological split.")

    excluded = [
        "triage_level",
        "department",
        "true_emergency",
        "red_flags",
        "assessable",
        "visit_id",
        "arrival_ts",
    ]

    X_train = train_df.drop(columns=excluded)
    X_val = val_df[X_train.columns]

    # ---------------- TRIAGE MODEL ----------------

    print("\nTraining triage classifier...", flush=True)

    y_train = train_df["triage_level"].astype(int)
    y_val = val_df["triage_level"].astype(int)

    triage_model = build_pipeline()

    triage_weights = compute_sample_weight(
        class_weight="balanced",
        y=y_train,
    )

    triage_model.fit(
        X_train,
        y_train,
        classifier__sample_weight=triage_weights,
    )

    triage_predictions, triage_accuracy, triage_f1 = (
        evaluate_model(
            "TRIAGE CLASSIFIER",
            triage_model,
            X_val,
            y_val,
        )
    )

    emergency_recall = recall_score(
        y_val.isin([1, 2]),
        pd.Series(triage_predictions).isin([1, 2]),
        zero_division=0,
    )

    print(
        "Emergency recall:",
        round(emergency_recall, 4),
    )

    # ---------------- DEPARTMENT MODEL ----------------

    print("\nTraining department classifier...", flush=True)

    dept_train = train_df[
        train_df["assessable"] == 1
    ].copy()

    dept_val = val_df[
        val_df["assessable"] == 1
    ].copy()

    if dept_train.empty or dept_val.empty:
        raise ValueError(
            "No assessable records available for department training."
        )

    X_dept_train = dept_train[X_train.columns]
    X_dept_val = dept_val[X_train.columns]

    y_dept_train = dept_train["department"]
    y_dept_val = dept_val["department"]

    department_model = build_pipeline()

    dept_weights = compute_sample_weight(
        class_weight="balanced",
        y=y_dept_train,
    )

    department_model.fit(
        X_dept_train,
        y_dept_train,
        classifier__sample_weight=dept_weights,
    )

    (
        dept_predictions,
        dept_accuracy,
        dept_f1,
    ) = evaluate_model(
        "DEPARTMENT CLASSIFIER",
        department_model,
        X_dept_val,
        y_dept_val,
    )

    # ---------------- SAVE MODELS ----------------

    print("\nSaving trained models...", flush=True)

    joblib.dump(
        triage_model,
        ARTIFACT_DIR / "triage_model.joblib",
    )

    joblib.dump(
        department_model,
        ARTIFACT_DIR / "department_model.joblib",
    )

    metrics = {
        "training_records": int(len(train_df)),
        "validation_records": int(len(val_df)),
        "triage_accuracy": float(triage_accuracy),
        "triage_macro_f1": float(triage_f1),
        "emergency_recall": float(emergency_recall),
        "department_accuracy": float(dept_accuracy),
        "department_macro_f1": float(dept_f1),
        "validation_start": str(val_df["arrival_ts"].min()),
        "validation_end": str(val_df["arrival_ts"].max()),
    }

    with open(
        ARTIFACT_DIR / "training_metrics.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(metrics, file, indent=4)

    print("\nTRAINING COMPLETED", flush=True)
    print(json.dumps(metrics, indent=4), flush=True)
    print("\nArtifacts saved to:", ARTIFACT_DIR, flush=True)


if __name__ == "__main__":
    main()