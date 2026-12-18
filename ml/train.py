import joblib
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")  # lets charts save without a window
import matplotlib.pyplot as plt
from lightgbm import LGBMRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import train_test_split

try:
    from .simulate import make_data, FEATURES
except ImportError:
    from simulate import make_data, FEATURES

BASE_DIR = Path(__file__).resolve().parent

df = make_data()
X = df[FEATURES]
y = df["actual_wait"]

# Keep 20% of the data hidden so we test on queues the model never saw
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

# 1) Baseline: the simple formula
baseline_pred = (X_test["queue_length"]
                 * X_test["recent_service_time"]
                 / X_test["counters"])
baseline_mae = mean_absolute_error(y_test, baseline_pred)

# 2) ML model
model = LGBMRegressor(n_estimators=300, learning_rate=0.05,
                      num_leaves=31, random_state=42, verbose=-1)
model.fit(X_train, y_train)
ml_pred = model.predict(X_test)
ml_mae = mean_absolute_error(y_test, ml_pred)

print(f"Baseline MAE: {baseline_mae:.2f} minutes")
print(f"LightGBM MAE: {ml_mae:.2f} minutes")
improvement = (baseline_mae - ml_mae) / baseline_mae * 100
print(f"Improvement:  {improvement:.0f}%")

# Save the trained model for the backend
joblib.dump(model, BASE_DIR / "model.joblib")
print("Saved model.joblib")

# Chart for the judges
fig, ax = plt.subplots(1, 2, figsize=(11, 4))

ax[0].bar(["Simple formula", "ML model"], [baseline_mae, ml_mae],
          color=["#999999", "#1D9E75"])
ax[0].set_ylabel("Average error (minutes), lower is better")
ax[0].set_title("Wait-time prediction error")
for i, v in enumerate([baseline_mae, ml_mae]):
    ax[0].text(i, v, f"{v:.1f}", ha="center", va="bottom")

imp = model.feature_importances_
order = np.argsort(imp)
ax[1].barh(np.array(FEATURES)[order], imp[order], color="#1D9E75")
ax[1].set_title("What the model pays attention to")

plt.tight_layout()
plt.savefig(BASE_DIR / "results.png", dpi=150)
print("Saved results.png")