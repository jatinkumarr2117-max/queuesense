import numpy as np
import pandas as pd

# The model's inputs. The ORDER matters, so never change it later.
FEATURES = ["hour", "weekday", "queue_length", "counters",
            "priority_share", "recent_service_time"]

HOUR_FACTOR = {9: 0.9, 10: 1.0, 11: 1.15, 12: 1.1, 13: 1.25,
               14: 1.0, 15: 0.95, 16: 1.0, 17: 0.9}
WEEKDAY_FACTOR = [1.2, 1.0, 0.95, 1.0, 1.05, 1.15, 0.8]  # Mon..Sun


def make_data(n=20000, seed=42):
    rng = np.random.default_rng(seed)

    hour = rng.integers(0, 24, n)              # Full-day hospital operation
    weekday = rng.integers(0, 7, n)            # 0 = Monday
    counters = rng.integers(1, 11, n)          # 1 to 10 staffed counters
    queue_length = rng.integers(0, 201, n)     # people ahead
    priority_share = rng.uniform(0, 0.4, n)    # share of priority patients

    hf = np.array([HOUR_FACTOR.get(h, 0.9) for h in hour])
    hf_prev = np.array([HOUR_FACTOR.get(h - 1, 0.9) for h in hour])
    wf = np.array([WEEKDAY_FACTOR[d] for d in weekday])

    # True minutes per person right now (hidden from the model)
    true_service = 15.0 * hf * wf * (1 + 0.35 * priority_share)

    # What staff would "recently" have seen: slightly out of date and noisy
    recent_service_time = 15.0 * hf_prev * wf * rng.normal(1, 0.12, n)

    # Real wait: more counters help, but not perfectly.
    # Lunch hour adds extra delay from breaks.
    wait = queue_length * true_service / (counters ** 0.85)
    wait += np.where(hour == 13, 12, 0)
    wait += rng.normal(0, 6, n)
    wait = np.clip(wait, 0, None)

    return pd.DataFrame({
        "hour": hour, "weekday": weekday, "queue_length": queue_length,
        "counters": counters, "priority_share": priority_share.round(2),
        "recent_service_time": recent_service_time.round(2),
        "actual_wait": wait.round(1),
    })


if __name__ == "__main__":
    df = make_data()
    print(df.head())
    print(df.describe())