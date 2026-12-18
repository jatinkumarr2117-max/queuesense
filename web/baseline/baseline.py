#!/usr/bin/env python3
"""Conservative H1 rules for the QueueSense synthetic clinician-assist demo.

Rules are transparent screening triggers, not a clinical protocol or diagnosis.
All output requires clinician review. Dataset/model are synthetic and unvalidated.
"""
from __future__ import annotations

import argparse
import os
import re

import numpy as np
import pandas as pd

# Explicitly map all 30 H1 red-flag labels. Phrases are screening cues only;
# context and clinical confirmation remain the clinician's responsibility.
RF_KEYWORDS = {
    "RF_CHEST_PAIN_CARDIAC": ["chest pain", "chest tight", "chest pressure", "seene mein dard", "सीने में दर्द", "nenju vali"],
    "RF_STROKE_SIGNS": ["face droop", "face deviated", "mouth tilted", "slurred speech", "one sided weakness", "one side weak", "muh tedha", "munh tedha", "लकवा"],
    "RF_RESP_DISTRESS": ["difficulty breathing", "shortness of breath", "cannot breathe", "can't breathe", "gasping", "blue lips", "saans nahi", "saans phool", "सांस नहीं"],
    "RF_ALTERED_SENSORIUM": ["unconscious", "not responding", "unresponsive", "confused", "altered sensorium", "behosh", "hosh nahi", "बेहोश"],
    "RF_SEIZURE": ["seizure", "convulsion", "convulsing", "fits", "jhatke", "daura", "mirgi", "दौरा"],
    "RF_SEVERE_BLEEDING": ["heavy bleeding", "uncontrolled bleeding", "bleeding won't stop", "vomiting blood", "blood in vomit", "khoon ki ulti", "black stool"],
    "RF_PREGNANCY_BLEEDING": ["bleeding in pregnancy", "pregnant and bleeding", "pregnancy bleeding", "pregnancy mein bleeding", " गर्भावस्था में रक्तस्राव"],
    "RF_ECLAMPSIA_SIGNS": ["pregnant seizure", "seizure in pregnancy", "pregnancy convulsion", "pregnant and fits", "eclampsia"],
    "RF_REDUCED_FETAL_MOVEMENT": ["reduced fetal movement", "baby not moving", "baby movement reduced", "no fetal movement", "baby not kicking"],
    "RF_POISONING": ["poisoning", "poison", "pesticide", "insecticide", "overdose", "swallowed chemical", "zeher", "ज़हर", "कीटनाशक"],
    "RF_SNAKEBITE": ["snake bite", "snakebite", "saanp", "saap", "सांप ने काटा"],
    "RF_SCORPION_STING": ["scorpion sting", "scorpion bite", "bichhu", "bichhoo", "बिच्छू"],
    "RF_SEVERE_DEHYDRATION": ["severe dehydration", "unable to drink", "not passing urine", "sunken eyes", "बहुत कमजोरी और पानी"],
    "RF_HIGH_FEVER_INFANT": ["fever in newborn", "fever in 2 month", "fever in 1 month", "infant fever", "baby fever"],
    "RF_CHILD_DANGER_SIGNS": ["child unable to drink", "child lethargic", "child unconscious", "child convulsion", "not feeding baby", " बच्चा सुस्त"],
    "RF_SEPSIS_SIGNS": ["sepsis", "septic", "possible blood infection", "fever with confusion", "infection and drowsy"],
    "RF_MENINGITIS_SIGNS": ["neck stiffness with fever", "stiff neck and fever", "meningitis", "fever with stiff neck"],
    "RF_DENGUE_WARNING": ["dengue warning", "severe abdominal pain dengue", "persistent vomiting dengue", "bleeding dengue", "dengue with drowsy"],
    "RF_SUICIDAL": ["suicidal", "suicide attempt", "want to die", "kill myself", "end my life", "self harm", "overdose to die"],
    "RF_ACUTE_PSYCHOSIS_AGITATION": ["acute psychosis", "hearing voices", "violent agitation", "severely agitated", "not in touch with reality"],
    "RF_TRAUMA_MAJOR": ["major accident", "road traffic accident", "fell from height", "fell from roof", "head injury", "major trauma", " गंभीर दुर्घटना"],
    "RF_ANAPHYLAXIS": ["anaphylaxis", "throat closing", "tongue swelling", "face swelling and breathing", "allergic reaction and breathless"],
    "RF_DKA_SIGNS": ["diabetic ketoacidosis", "dka", "diabetes vomiting deep breathing", "fruity breath diabetes"],
    "RF_HYPOGLYCAEMIA": ["low blood sugar", "hypoglycemia", "hypoglycaemia", "sugar very low", "diabetic unconscious", "insulin and confused"],
    "RF_HEAT_STROKE": ["heat stroke", "heatstroke", "collapsed in heat", "hot body and confused"],
    "RF_ACUTE_ABDOMEN": ["acute abdomen", "severe abdominal pain", "rigid abdomen", "stomach pain unbearable", "sudden severe belly pain"],
    "RF_THUNDERCLAP_HEADACHE": ["thunderclap headache", "sudden worst headache", "worst headache of life", "sudden severe headache"],
    "RF_TESTICULAR_TORSION": ["testicular torsion", "sudden testicle pain", "sudden testicular pain", "testicle swollen and painful"],
    "RF_EYE_EMERGENCY": ["chemical in eye", "acid in eye", "sudden vision loss", "sudden blindness", "eye injury", "chemical splash eye"],
    "RF_BURNS_MAJOR": ["major burn", "large burn", "deep burn", "burns to face", "burns to airway", "electrical burn"],
}
L1_KEYWORDS = [
    "unresponsive", "responds only to pain", "only responds to pain",
    "active convulsion", "continuous seizure", "gasping", "blue lips",
    "not breathing", "cannot breathe and blue", "shock", "cold clammy",
    "uncontrolled massive bleeding", "bleeding heavily and faint",
    "throat closing", "airway swelling", "anaphylaxis collapse",
    "pesticide poisoning frothing", "frothing at mouth", "heavy secretions",
    "hypoglycemia confused", "hypoglycaemia confused", "low sugar drowsy",
]
L3_KEYWORDS = ["fracture", "haddi toot", "bone broken", "appendic", "right lower abdomen", "kidney stone", "pathri", "jaundice", "peeliya", "deep wound", "persistent fever"]
L5_KEYWORDS = ["refill", "medicine refill", "dawai lene", "dawai khatam", "certificate", "spectacles", "itching", "khujli", "ringworm", "daad", "routine checkup", "cold", "zukaam", "acidity", "toothache", "daant", "back pain", "kamar", "knee pain", "pimple", "old report"]
DEPT_KEYWORDS = [
    ("Obstetrics & Gynaecology", ["pregnan", "garbh", "period", "menstrual", "white discharge", "anc"]),
    ("Dental", ["tooth", "toothache", "daant", "daadh", "gum", "masood"]),
    ("Ophthalmology", ["eye", "aankh", "vision", "chashma", "glasses", "motiyabind"]),
    ("ENT", ["ear", "kaan", "throat", "gala", "nose", "naak"]),
    ("Dermatology", ["itch", "khujli", "ringworm", "daad", "rash", "pimple", "skin"]),
    ("Orthopaedics", ["back pain", "kamar", "knee", "ghutn", "sprain", "fracture", "haddi", "neck pain"]),
    ("General Surgery", ["cut", "boil", "phoda", "dog bite", "piles", "hernia", "stone", "pathri", "wound", "abdomen"]),
    ("Pulmonology/Chest & TB", ["tb", "tuberculosis", "asthma", "wheez", "chronic cough"]),
    ("Psychiatry", ["sleep", "neend", "tension", "udaas", "sad", "alcohol", "daru", "anxiety", "depression"]),
]
UNINFORMATIVE = {"", "-", "--", ".", "?", "??", "na", "nan", "opd", "same", "check", "xx", "....", "doctor ko dikhana hai"}


def _series(df, name):
    if name not in df:
        return pd.Series(np.nan, index=df.index, dtype=float)
    return pd.to_numeric(df[name], errors="coerce")


def clean_vitals(df):
    out = pd.DataFrame(index=df.index)
    s, d = _series(df, "bp_systolic"), _series(df, "bp_diastolic")
    swap = s.notna() & d.notna() & (s < d)
    original_s = s.copy()
    s.loc[swap], d.loc[swap] = d.loc[swap], original_s.loc[swap]
    out["sbp"] = s.where(s.between(20, 260))
    out["dbp"] = d.where(d.between(20, 160))
    out["hr"] = _series(df, "pulse_bpm").where(lambda x: x.between(25, 250))
    t = _series(df, "temp_c")
    t = t.where(~t.between(86, 113), (t - 32) * 5 / 9)
    out["temp"] = t.where(t.between(30, 45))
    out["spo2"] = _series(df, "spo2_pct").where(lambda x: x.between(50, 100))
    return out


def _age_years(row):
    months = pd.to_numeric(pd.Series([row.get("age_months")]), errors="coerce").iloc[0]
    years = pd.to_numeric(pd.Series([row.get("age_years")]), errors="coerce").iloc[0]
    if pd.notna(months) and months >= 0:
        return float(months) / 12
    return float(years) if pd.notna(years) and years >= 0 else np.nan


def vitals_level(age, preg, v):
    """H1 primer vital thresholds; NaN values never trigger a comparison."""
    sbp, dbp, hr, temp, spo2 = v.sbp, v.dbp, v.hr, v.temp, v.spo2
    # Level 1 immediate-danger thresholds.
    if pd.notna(spo2) and spo2 < 85:
        return 1
    if pd.notna(age):
        if age >= 10 and pd.notna(sbp) and sbp < 80:
            return 1
        if age < (1 / 12) and pd.notna(sbp) and sbp < 60:
            return 1
        if (1 / 12) <= age < 1 and pd.notna(sbp) and sbp < 70:
            return 1
        if 1 <= age < 10 and pd.notna(sbp) and sbp < (70 + 2 * age):
            return 1
        if age < 8 and pd.notna(hr) and hr < 60:
            return 1

    danger = (pd.notna(spo2) and spo2 < 92) or (pd.notna(temp) and temp <= 35)
    if pd.notna(age):
        danger |= age >= 10 and pd.notna(sbp) and sbp <= 90
        danger |= age >= 16 and pd.notna(sbp) and sbp >= 220
        danger |= age >= 16 and pd.notna(hr) and (hr >= 131 or hr <= 40)
        danger |= 8 <= age < 16 and pd.notna(hr) and (hr > 120 or hr <= 40)
        danger |= age < 0.25 and pd.notna(temp) and (temp >= 38 or temp < 36)
        if age < 0.25 and pd.notna(hr):
            danger |= hr > 180
        elif age < 3 and pd.notna(hr):
            danger |= hr > 160
        elif age < 8 and pd.notna(hr):
            danger |= hr > 140
    if preg == "Y":
        danger |= (pd.notna(sbp) and sbp >= 160) or (pd.notna(dbp) and dbp >= 110)
    if danger:
        return 2
    # The H1 amber-fever threshold applies only from 3 months of age.\n    amber = (pd.notna(spo2) and 92 <= spo2 <= 93) or (\n        pd.notna(age) and age >= 0.25 and pd.notna(temp) and temp >= 39.1\n    )
    if pd.notna(age) and age >= 16 and pd.notna(hr):
        amber |= 111 <= hr <= 130
    if preg == "Y":
        amber |= (pd.notna(sbp) and 140 <= sbp < 160) or (pd.notna(dbp) and 90 <= dbp < 110)
    return 3 if amber else 9


def predict(df):
    df = df.copy()
    for col in ("visit_id", "chief_complaint", "pregnant"):
        if col not in df:
            df[col] = ""
    vitals = clean_vitals(df)
    rows = []
    for i, row in df.iterrows():
        complaint = str(row.get("chief_complaint") or "").lower().strip()
        age = _age_years(row)
        preg = str(row.get("pregnant") or "").strip().upper()
        usable = int(vitals.loc[i, ["sbp", "dbp", "hr", "temp", "spo2"]].notna().sum())
        if complaint in UNINFORMATIVE and usable <= 1:
            rows.append((row["visit_id"], "ABSTAIN", "", "", 0.0))
            continue

        flags = [code for code, phrases in RF_KEYWORDS.items() if any(p in complaint for p in phrases)]
        if pd.notna(age) and age < 0.25 and pd.notna(vitals.loc[i, "temp"]) and vitals.loc[i, "temp"] >= 38:
            flags.append("RF_HIGH_FEVER_INFANT")
        level_by_vitals = vitals_level(age, preg, vitals.loc[i])
        life_threat = any(term in complaint for term in L1_KEYWORDS)
        spo2_value = vitals.loc[i, "spo2"]
        if (pd.notna(spo2_value) and spo2_value < 90 and "RF_RESP_DISTRESS" in flags):
            life_threat = True
        if level_by_vitals == 1 or life_threat:
            level = 1
        elif flags or level_by_vitals == 2:
            level = 2
        elif level_by_vitals == 3 or any(k in complaint for k in L3_KEYWORDS):
            level = 3
        elif any(k in complaint for k in L5_KEYWORDS) and not (pd.notna(age) and age < 0.25):
            level = 5
        else:
            level = 4

        if level <= 2:
            department = "Emergency/Casualty"
        else:
            department = next((dept for dept, words in DEPT_KEYWORDS if any(w in complaint for w in words)), "General Medicine")
            if pd.notna(age) and age < 12 and department == "General Medicine":
                department = "Paediatrics"
        rows.append((row["visit_id"], level, department, ";".join(sorted(set(flags))), 0.6 if level <= 2 else 0.5))
    return pd.DataFrame(rows, columns=["visit_id", "triage_level", "department", "red_flags", "confidence"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="web/data/intake_test.csv")
    parser.add_argument("--out", default="submission/H1_predictions.csv")
    args = parser.parse_args()
    data = pd.read_csv(args.input, encoding="utf-8")
    predictions = predict(data)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    predictions.to_csv(args.out, index=False, encoding="utf-8")
    print(f"Wrote {len(predictions)} predictions to {args.out}")


if __name__ == "__main__":
    main()
