from pathlib import Path
import pandas as pd

from ml.triage.red_flag_detection import detect_red_flags

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

train = pd.read_csv(DATA / "intake_train.csv")
labels = pd.read_csv(DATA / "train_labels.csv")

df = train.merge(
    labels[["visit_id", "red_flags"]],
    on="visit_id",
    how="inner",
    validate="one_to_one",
)

def parse_flags(value):
    if pd.isna(value) or not str(value).strip():
        return set()

    return {
        flag.strip()
        for flag in str(value).replace(",", ";").split(";")
        if flag.strip()
    }


# Inspect important categories with missed detections.
TARGET_FLAGS = [
    "RF_ACUTE_ABDOMEN",
    "RF_DENGUE_WARNING",
    "RF_PREGNANCY_BLEEDING",
    "RF_EYE_EMERGENCY",
    "RF_STROKE_SIGNS",
    "RF_RESP_DISTRESS",
    "RF_POISONING",
    "RF_TRAUMA_MAJOR",
    "RF_SEVERE_DEHYDRATION",
    "RF_MENINGITIS_SIGNS",
    "RF_TESTICULAR_TORSION",
    "RF_BURNS_MAJOR",
]

for flag in TARGET_FLAGS:
    print("\n" + "=" * 80)
    print("FLAG:", flag)
    print("=" * 80)

    subset = df[
        df["red_flags"].fillna("").apply(
            lambda value: flag in parse_flags(value)
        )
    ]

    missed = []

    for _, row in subset.iterrows():
        actual = parse_flags(row["red_flags"])
        predicted = set(detect_red_flags(row.to_dict()))

        if flag in actual and flag not in predicted:
            missed.append(row)

    print("Actual examples:", len(subset))
    print("Missed examples:", len(missed))

    for row in missed[:12]:
        print("\nComplaint:", row["chief_complaint"])
        print("Age:", row["age_years"])
        print("Age months:", row["age_months"])
        print("Pregnant:", row["pregnant"])
        print("Conditions:", row["known_conditions"])
        print("Temperature:", row["temp_c"])