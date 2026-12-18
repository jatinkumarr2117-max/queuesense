"""Train a clinician-assist triage model on the synthetic H1 hackathon dataset.

This model is for the synthetic demonstration only. It is not clinically validated
and must never independently assign priority to real patients.
"""
from pathlib import Path

import joblib
import pandas as pd
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import accuracy_score, f1_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MultiLabelBinarizer

try:
    from .triage_common import build_feature_transformer, prepare_features
except ImportError:
    from triage_common import build_feature_transformer, prepare_features


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "web" / "data"
MODEL_PATH = Path(__file__).resolve().with_name("triage_model.joblib")


def parse_flags(value):
    if pd.isna(value):
        return []
    return sorted({
        part.strip()
        for part in str(value).split(";")
        if part.strip()
    })


def make_pipeline():
    return Pipeline([
        ("features", build_feature_transformer()),
        ("classifier", SGDClassifier(
            loss="log_loss",
            alpha=1e-5,
            max_iter=45,
            tol=1e-3,
            class_weight="balanced",
            random_state=42,
        )),
    ])


def main():
    intake = pd.read_csv(DATA_DIR / "intake_train.csv", encoding="utf-8")
    labels = pd.read_csv(DATA_DIR / "train_labels.csv", encoding="utf-8")
    data = intake.merge(labels, on="visit_id", how="inner")
    data["assessable"] = pd.to_numeric(
        data["assessable"], errors="coerce"
    ).fillna(0).astype(int)

    assessed = data[data["assessable"] == 1].copy()
    assessed["triage_target"] = assessed["triage_level"].astype(str)
    assessed["department_target"] = assessed["department"].astype(str)
    X = prepare_features(assessed)
    y_triage = assessed["triage_target"]
    y_department = assessed["department_target"]

    X_train, X_valid, y_train, y_valid = train_test_split(
        X, y_triage, test_size=0.2, random_state=42, stratify=y_triage
    )
    triage_eval = make_pipeline()
    triage_eval.fit(X_train, y_train)
    triage_pred = triage_eval.predict(X_valid)
    emergency_truth = y_valid.isin(["1", "2"])
    emergency_pred = pd.Series(triage_pred, index=y_valid.index).isin(["1", "2"])
    emergency_recall = (
        recall_score(emergency_truth, emergency_pred, zero_division=0)
        if emergency_truth.any() else 0.0
    )
    print(
        "Triage holdout:",
        "accuracy=", round(accuracy_score(y_valid, triage_pred), 4),
        "macro_f1=", round(f1_score(y_valid, triage_pred, average="macro"), 4),
        "emergency_recall=", round(emergency_recall, 4),
    )

    Xd_train, Xd_valid, yd_train, yd_valid = train_test_split(
        X, y_department, test_size=0.2, random_state=42,
        stratify=y_department
    )
    department_eval = make_pipeline()
    department_eval.fit(Xd_train, yd_train)
    department_pred = department_eval.predict(Xd_valid)
    print(
        "Department holdout accuracy=",
        round(accuracy_score(yd_valid, department_pred), 4)
    )

    triage_model = make_pipeline().fit(X, y_triage)
    department_model = make_pipeline().fit(X, y_department)

    flags = data["red_flags"].apply(parse_flags)
    flag_encoder = MultiLabelBinarizer()
    y_flags = flag_encoder.fit_transform(flags)
    red_flag_model = Pipeline([
        ("features", build_feature_transformer()),
        ("classifier", OneVsRestClassifier(
            SGDClassifier(
                loss="log_loss",
                alpha=2e-5,
                max_iter=45,
                tol=1e-3,
                class_weight="balanced",
                random_state=43,
            ),
            n_jobs=-1,
        )),
    ])
    red_flag_model.fit(prepare_features(data), y_flags)

    artifact = {
        "version": "queuesense-h1-synthetic-v1",
        "triage_model": triage_model,
        "department_model": department_model,
        "red_flag_model": red_flag_model,
        "red_flag_classes": flag_encoder.classes_.tolist(),
        "confidence_threshold": 0.42,
        "red_flag_threshold": 0.55,
        "training_rows": int(len(assessed)),
        "data_notice": "Synthetic hackathon data only; not clinically validated.",
    }
    joblib.dump(artifact, MODEL_PATH, compress=3)
    print(f"Saved synthetic clinician-assist model to {MODEL_PATH}")


if __name__ == "__main__":
    main()
