"""Chronological validation and final training for the synthetic H1 OPD dataset.

Only intake_train.csv and train_labels.csv are used. intake_test.csv is never read.
The saved artifact is for clinician-assist demonstrations only, not clinical use.
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import accuracy_score, f1_score, recall_score
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MultiLabelBinarizer

from ml.triage_common import build_feature_transformer, prepare_features

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "web" / "data"
MODEL_PATH = ROOT / "ml" / "triage_model.joblib"
REPORT_PATH = ROOT / "ml" / "h1_training_report.json"


def parse_flags(value):
    if pd.isna(value):
        return []
    return sorted({part.strip() for part in str(value).split(";") if part.strip()})


def make_pipeline(alpha=1e-5):
    return Pipeline([
        ("features", build_feature_transformer()),
        ("classifier", SGDClassifier(
            loss="log_loss", alpha=alpha, max_iter=60, tol=1e-3,
            class_weight="balanced", random_state=42,
        )),
    ])


def make_flag_pipeline():
    return Pipeline([
        ("features", build_feature_transformer()),
        ("classifier", OneVsRestClassifier(
            SGDClassifier(
                loss="log_loss", alpha=2e-5, max_iter=60, tol=1e-3,
                class_weight="balanced", random_state=43,
            ),
            n_jobs=-1,
        )),
    ])


def temporal_split(frame):
    timestamps = pd.to_datetime(frame["arrival_ts"], errors="coerce")
    if timestamps.isna().any():
        raise ValueError("arrival_ts contains invalid values; refusing random fallback.")
    cutoff = timestamps.quantile(0.80)
    train_mask = timestamps < cutoff
    valid_mask = ~train_mask
    if train_mask.sum() == 0 or valid_mask.sum() == 0:
        raise ValueError("Could not create chronological holdout.")
    return train_mask, valid_mask, cutoff


def main():
    intake = pd.read_csv(DATA_DIR / "intake_train.csv", encoding="utf-8")
    labels = pd.read_csv(DATA_DIR / "train_labels.csv", encoding="utf-8")
    data = intake.merge(labels, on="visit_id", how="inner", validate="one_to_one")
    if len(data) != len(intake) or len(data) != len(labels):
        raise ValueError("Dataset join is incomplete or contains duplicate visit IDs.")

    train_mask, valid_mask, cutoff = temporal_split(data)
    train_all, valid_all = data.loc[train_mask].copy(), data.loc[valid_mask].copy()

    # Triage and department targets are assessed only for assessable visits.
    assessed = data[data["assessable"].astype(int) == 1].copy()
    assessed_train = assessed.loc[train_mask.reindex(assessed.index, fill_value=False)]
    assessed_valid = assessed.loc[valid_mask.reindex(assessed.index, fill_value=False)]
    if assessed_train.empty or assessed_valid.empty:
        raise ValueError("Temporal split produced an empty assessed partition.")

    X_train = prepare_features(assessed_train)
    X_valid = prepare_features(assessed_valid)
    y_train = assessed_train["triage_level"].astype(str)
    y_valid = assessed_valid["triage_level"].astype(str)

    missing_classes = sorted(set(y_valid.unique()) - set(y_train.unique()))
    if missing_classes:
        raise ValueError(f"Temporal training partition lacks triage classes: {missing_classes}")

    triage_eval = make_pipeline().fit(X_train, y_train)
    triage_pred = triage_eval.predict(X_valid)
    emergency_truth = y_valid.isin(["1", "2"])
    emergency_pred = pd.Series(triage_pred, index=y_valid.index).isin(["1", "2"])
    emergency_recall = recall_score(emergency_truth, emergency_pred, zero_division=0)

    dept_train = assessed_train["department"].astype(str)
    dept_valid = assessed_valid["department"].astype(str)
    dept_eval = make_pipeline().fit(X_train, dept_train)
    dept_pred = dept_eval.predict(X_valid)

    # Evaluate multilabel red flags on the same chronological holdout.
    flag_encoder = MultiLabelBinarizer()
    all_flags = data["red_flags"].apply(parse_flags)
    y_flags_all = flag_encoder.fit_transform(all_flags)
    flag_train_y = y_flags_all[train_mask.to_numpy()]
    flag_valid_y = y_flags_all[valid_mask.to_numpy()]
    flag_eval = make_flag_pipeline().fit(
        prepare_features(train_all), flag_train_y
    )
    flag_prob = flag_eval.predict_proba(prepare_features(valid_all))
    flag_pred = (flag_prob >= 0.55).astype(int)

    report = {
        "dataset": "H1 OPD Triage Assistant synthetic hackathon dataset",
        "training_rows_total": int(len(data)),
        "assessable_rows_total": int(len(assessed)),
        "temporal_cutoff": str(cutoff),
        "temporal_train_rows": int(len(train_all)),
        "temporal_validation_rows": int(len(valid_all)),
        "triage_train_assessable": int(len(assessed_train)),
        "triage_validation_assessable": int(len(assessed_valid)),
        "triage_accuracy": round(float(accuracy_score(y_valid, triage_pred)), 4),
        "triage_macro_f1": round(float(f1_score(y_valid, triage_pred, average="macro")), 4),
        "emergency_recall_levels_1_2": round(float(emergency_recall), 4),
        "emergency_true_count_validation": int(emergency_truth.sum()),
        "department_accuracy": round(float(accuracy_score(dept_valid, dept_pred)), 4),
        "red_flag_micro_f1": round(float(f1_score(flag_valid_y, flag_pred, average="micro", zero_division=0)), 4),
        "red_flag_micro_precision": round(float(
            (flag_valid_y & flag_pred).sum() / max(flag_pred.sum(), 1)
        ), 4),
        "red_flag_micro_recall": round(float(
            (flag_valid_y & flag_pred).sum() / max(flag_valid_y.sum(), 1)
        ), 4),
        "red_flag_classes": int(len(flag_encoder.classes_)),
        "notice": "Synthetic data only; temporal holdout is not clinical validation.",
    }

    # Final artifacts are trained on all permitted labelled training records.
    assessed_features = prepare_features(assessed)
    triage_model = make_pipeline().fit(assessed_features, assessed["triage_level"].astype(str))
    department_model = make_pipeline().fit(assessed_features, assessed["department"].astype(str))
    red_flag_model = make_flag_pipeline().fit(
        prepare_features(data), y_flags_all
    )

    artifact = {
        "version": "queuesense-h1-temporal-v2",
        "triage_model": triage_model,
        "department_model": department_model,
        "red_flag_model": red_flag_model,
        "red_flag_classes": flag_encoder.classes_.tolist(),
        "confidence_threshold": 0.42,
        "red_flag_threshold": 0.55,
        "training_rows": int(len(assessed)),
        "data_notice": "Synthetic hackathon data only; not clinically validated.",
        "validation": report,
    }
    joblib.dump(artifact, MODEL_PATH, compress=3)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"MODEL_SAVED={MODEL_PATH}")
    print(f"REPORT_SAVED={REPORT_PATH}")


if __name__ == "__main__":
    main()
