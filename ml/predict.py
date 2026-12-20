import joblib
import math
from functools import lru_cache
from pathlib import Path

import pandas as pd

try:
    from .simulate import FEATURES
except ImportError:
    from simulate import FEATURES

MODEL_PATH = Path(__file__).resolve().with_name("model.joblib")


@lru_cache(maxsize=1)
def _load_model():
    """Load the optional experiment only when a prediction is requested."""
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(
            "The synthetic wait-time model artifact is missing. "
            "Run the wait-time training workflow before requesting predictions."
        )
    model = joblib.load(MODEL_PATH)
    if not callable(getattr(model, "predict", None)):
        raise RuntimeError("The wait-time model artifact does not expose predict().")
    return model


def predict_wait(hour, weekday, queue_length, counters,
                 priority_share, recent_service_time):
    row = pd.DataFrame([[hour, weekday, queue_length, counters,
                         priority_share, recent_service_time]],
                       columns=FEATURES)
    model = _load_model()
    minutes = float(model.predict(row)[0])
    if not math.isfinite(minutes):
        raise RuntimeError("The wait-time model returned a non-finite prediction.")
    return max(0, round(minutes))


if __name__ == "__main__":
    # 12 people ahead, 2 doctors, 1 PM on a Monday
    print(predict_wait(13, 0, 12, 2, 0.2, 7.0), "minutes")
    # Same queue at 10 AM on a Sunday
    print(predict_wait(10, 6, 12, 2, 0.2, 5.0), "minutes")
