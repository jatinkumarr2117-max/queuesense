import joblib
from pathlib import Path

import pandas as pd

try:
    from .simulate import FEATURES
except ImportError:
    from simulate import FEATURES

MODEL_PATH = Path(__file__).resolve().with_name("model.joblib")
_model = joblib.load(MODEL_PATH)


def predict_wait(hour, weekday, queue_length, counters,
                 priority_share, recent_service_time):
    row = pd.DataFrame([[hour, weekday, queue_length, counters,
                         priority_share, recent_service_time]],
                       columns=FEATURES)
    minutes = float(_model.predict(row)[0])
    return max(0, round(minutes))


if __name__ == "__main__":
    # 12 people ahead, 2 doctors, 1 PM on a Monday
    print(predict_wait(13, 0, 12, 2, 0.2, 7.0), "minutes")
    # Same queue at 10 AM on a Sunday
    print(predict_wait(10, 6, 12, 2, 0.2, 5.0), "minutes")