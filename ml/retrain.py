import joblib
from pathlib import Path
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import train_test_split

try:
    from .simulate import make_data, FEATURES
except ImportError:
    from simulate import make_data, FEATURES

BASE_DIR = Path(__file__).resolve().parent

# The general data our first model was trained on
base = make_data()

# A new clinic whose doctor is 30% slower than our simulator assumed
venue = make_data(n=600, seed=7)
venue["actual_wait"] = (venue["actual_wait"] * 1.3).round(1)

# Split the clinic's data: 80% to learn from, 20% to test on
venue_train, venue_test = train_test_split(venue, test_size=0.2, random_state=1)

# 1) The OLD model on this clinic
old_model = joblib.load(BASE_DIR / "model.joblib")
old_pred = old_model.predict(venue_test[FEATURES])
old_mae = mean_absolute_error(venue_test["actual_wait"], old_pred)

# 2) Retrain with the clinic's own data added (repeated 5 times so it counts more)
combined = pd.concat([base] + [venue_train] * 5, ignore_index=True)
new_model = LGBMRegressor(n_estimators=300, learning_rate=0.05,
                          num_leaves=31, random_state=42, verbose=-1)
new_model.fit(combined[FEATURES], combined["actual_wait"])
new_pred = new_model.predict(venue_test[FEATURES])
new_mae = mean_absolute_error(venue_test["actual_wait"], new_pred)

print(f"Old model error on this clinic:       {old_mae:.2f} minutes")
print(f"After retraining on clinic data:      {new_mae:.2f} minutes")
print(f"Improvement: {(old_mae - new_mae) / old_mae * 100:.0f}%")

joblib.dump(new_model, BASE_DIR / "model_venue.joblib")
print("Saved model_venue.joblib")