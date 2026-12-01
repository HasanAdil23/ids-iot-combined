
import pandas as pd
import time

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    classification_report
)

TRAIN_FILE = "data/processed/ciciomt2024/train_multiclass.csv"
TEST_FILE = "data/processed/ciciomt2024/test_multiclass.csv"

print("Loading datasets...")

train_df = pd.read_csv(TRAIN_FILE)
test_df = pd.read_csv(TEST_FILE)

X_train = train_df.drop(columns=["label", "binary_label"])
y_train = train_df["label"]

X_test = test_df.drop(columns=["label", "binary_label"])
y_test = test_df["label"]

print("Training shape:", X_train.shape)
print("Testing shape:", X_test.shape)

experiments = [
    {
        "name": "Baseline",
        "params": {
            "n_estimators": 100,
            "random_state": 42,
            "n_jobs": -1
        }
    },
    {
        "name": "More Trees",
        "params": {
            "n_estimators": 200,
            "random_state": 42,
            "n_jobs": -1
        }
    },
    {
        "name": "Limited Depth",
        "params": {
            "n_estimators": 100,
            "max_depth": 30,
            "min_samples_leaf": 2,
            "random_state": 42,
            "n_jobs": -1
        }
    },
    {
        "name": "Balanced Classes",
        "params": {
            "n_estimators": 200,
            "max_depth": 30,
            "min_samples_leaf": 2,
            "class_weight": "balanced",
            "random_state": 42,
            "n_jobs": -1
        }
    }
]

results = []

for experiment in experiments:

    name = experiment["name"]
    params = experiment["params"]

    print("\n================================")
    print("Experiment:", name)
    print("================================")

    model = RandomForestClassifier(**params)

    start_time = time.time()
    model.fit(X_train, y_train)
    training_time = time.time() - start_time

    start_time = time.time()
    y_pred = model.predict(X_test)
    prediction_time = time.time() - start_time

    accuracy = accuracy_score(y_test, y_pred)

    precision = precision_score(
        y_test, y_pred,
        average="macro",
        zero_division=0
    )

    recall = recall_score(
        y_test, y_pred,
        average="macro",
        zero_division=0
    )

    f1 = f1_score(
        y_test, y_pred,
        average="macro",
        zero_division=0
    )

    results.append({
        "Experiment": name,
        "Accuracy": accuracy,
        "Macro Precision": precision,
        "Macro Recall": recall,
        "Macro F1": f1,
        "Training Time": training_time,
        "Prediction Time": prediction_time
    })

    print("Accuracy:", round(accuracy, 4))
    print("Macro Precision:", round(precision, 4))
    print("Macro Recall:", round(recall, 4))
    print("Macro F1:", round(f1, 4))
    print("Training time:", round(training_time, 2), "seconds")
    print("Prediction time:", round(prediction_time, 2), "seconds")

    if name == "Balanced Classes":
        print("\nClassification Report:")
        print(classification_report(
            y_test,
            y_pred,
            zero_division=0
        ))

print("\n================================")
print("FINAL EXPERIMENT COMPARISON")
print("================================")

results_df = pd.DataFrame(results)

print(results_df.to_string(index=False))

results_df.to_csv(
    "results/random_forest_tuning_results.csv",
    index=False
)

print("\nResults saved to:")
print("results/random_forest_tuning_results.csv")

print("\nAll experiments completed.")
