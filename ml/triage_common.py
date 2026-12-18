from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

NUMERIC_COLUMNS = [
    "age_years", "age_months", "bp_systolic", "bp_diastolic",
    "pulse_bpm", "temp_c", "spo2_pct",
]
CATEGORICAL_COLUMNS = ["sex", "pregnant", "arrival_mode"]
TEXT_SOURCE_COLUMNS = [
    "chief_complaint", "known_conditions", "current_medications"
]


def prepare_features(frame):
    data = frame.copy()
    for column in TEXT_SOURCE_COLUMNS:
        if column not in data:
            data[column] = ""
    data["combined_text"] = (
        data[TEXT_SOURCE_COLUMNS]
        .fillna("")
        .astype(str)
        .agg(" ".join, axis=1)
    )

    for column in NUMERIC_COLUMNS:
        if column not in data:
            data[column] = None

    for column in CATEGORICAL_COLUMNS:
        if column not in data:
            data[column] = "unknown"
        data[column] = data[column].fillna("unknown").astype(str)

    return data


def build_feature_transformer():
    text = FeatureUnion([
        ("word", TfidfVectorizer(
            lowercase=True,
            strip_accents="unicode",
            ngram_range=(1, 2),
            min_df=2,
            max_features=30000,
            sublinear_tf=True,
        )),
        ("character", TfidfVectorizer(
            analyzer="char_wb",
            lowercase=True,
            ngram_range=(3, 5),
            min_df=3,
            max_features=20000,
            sublinear_tf=True,
        )),
    ])

    numeric = Pipeline([
        ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
        ("scale", StandardScaler(with_mean=False)),
    ])

    categorical = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("onehot", OneHotEncoder(handle_unknown="ignore")),
    ])

    return ColumnTransformer([
        ("text", text, "combined_text"),
        ("numeric", numeric, NUMERIC_COLUMNS),
        ("categorical", categorical, CATEGORICAL_COLUMNS),
    ], remainder="drop", sparse_threshold=0.3)
