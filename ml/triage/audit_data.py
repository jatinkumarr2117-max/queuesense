
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

train = pd.read_csv(DATA / "intake_train.csv")
labels = pd.read_csv(DATA / "train_labels.csv")

df = train.merge(
    labels,
    on="visit_id",
    how="inner",
    validate="one_to_one"
)

print("\n========== DATASET OVERVIEW ==========")
print("Training records:", len(df))
print("Input columns:", len(train.columns))
print("Label columns:", len(labels.columns))

print("\n========== MISSING VALUES ==========")
print(train.isna().sum().to_string())

print("\n========== TRIAGE DISTRIBUTION ==========")
print(df["triage_level"].value_counts().sort_index())

print("\n========== EMERGENCY DISTRIBUTION ==========")
print(df["true_emergency"].value_counts())

print("\n========== ASSESSABILITY ==========")
print(df["assessable"].value_counts())

print("\n========== VITAL SIGN RANGES ==========")

vitals = [
    "bp_systolic",
    "bp_diastolic",
    "pulse_bpm",
    "temp_c",
    "spo2_pct"
]

for col in vitals:
    print(f"\n{col}")
    print(df[col].describe())

print("\n========== COMPLAINT TEXT ==========")

complaints = df["chief_complaint"].fillna("").astype(str)

print("Empty complaints:", (complaints.str.strip() == "").sum())
print("Average complaint length:", round(complaints.str.len().mean(), 2))
print("Median complaint length:", complaints.str.len().median())

print("\n========== DEPARTMENT DISTRIBUTION ==========")
print(df["department"].value_counts().to_string())

print("\n========== RED FLAG FREQUENCIES ==========")

flags = (
    df["red_flags"]
    .fillna("")
    .str.split(";")
    .explode()
    .str.strip()
)

flags = flags[flags != ""]

print("Visits with at least one red flag:",
      df["red_flags"].fillna("").str.strip().ne("").sum())

print(flags.value_counts().to_string())

print("\n========== DATE DISTRIBUTION ==========")

df["arrival_ts"] = pd.to_datetime(df["arrival_ts"])

print("Earliest:", df["arrival_ts"].min())
print("Latest:", df["arrival_ts"].max())

print("\nRecords per day:")
print(df.groupby(df["arrival_ts"].dt.date).size().to_string())

print("\n========== AUDIT COMPLETED ==========")
