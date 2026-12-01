
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
import time

TRAIN_FILE = "data/processed/ciciomt2024/train_multiclass.csv"

print("Loading training data...")

train_df = pd.read_csv(TRAIN_FILE)

X_train = train_df.drop(columns=["label", "binary_label"])
y_train = train_df["label"]

print("Training shape:", X_train.shape)

print("\nTraining Random Forest with 200 trees...")

model = RandomForestClassifier(
    n_estimators=200,
    random_state=42,
    n_jobs=-1
)

start_time = time.time()
model.fit(X_train, y_train)
training_time = time.time() - start_time

print("Training completed in {:.2f} seconds".format(training_time))

importance_df = pd.DataFrame({
    "Feature": X_train.columns,
    "Importance": model.feature_importances_
})

importance_df = importance_df.sort_values(
    by="Importance",
    ascending=False
)

print("\nTop 20 Important Features:")
print(importance_df.head(20).to_string(index=False))

importance_df.to_csv(
    "results/random_forest_feature_importance.csv",
    index=False
)

print("\nAll feature importance scores saved to:")
print("results/random_forest_feature_importance.csv")
