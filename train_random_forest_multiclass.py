import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
from sklearn.metrics import classification_report, confusion_matrix
import time

TRAIN_FILE = "data/processed/ciciomt2024/train_multiclass.csv"
TEST_FILE = "data/processed/ciciomt2024/test_multiclass.csv"

print("Loading data...")

train_df = pd.read_csv(TRAIN_FILE)
test_df = pd.read_csv(TEST_FILE)

X_train = train_df.drop(columns=["label", "binary_label"])
y_train = train_df["label"]

X_test = test_df.drop(columns=["label", "binary_label"])
y_test = test_df["label"]

print("Training shape:", X_train.shape)
print("Testing shape:", X_test.shape)

print("\nTraining Random Forest...")

start_time = time.time()

model = RandomForestClassifier(
    n_estimators=100,
    random_state=42,
    n_jobs=-1
)

model.fit(X_train, y_train)

training_time = time.time() - start_time

print("Training completed.")
print("Training time: {:.2f} seconds".format(training_time))

print("\nMaking predictions...")

start_time = time.time()

y_pred = model.predict(X_test)

prediction_time = time.time() - start_time

print("Prediction completed.")
print("Prediction time: {:.2f} seconds".format(prediction_time))

accuracy = accuracy_score(y_test, y_pred)

precision = precision_score(
    y_test,
    y_pred,
    average="macro",
    zero_division=0
)

recall = recall_score(
    y_test,
    y_pred,
    average="macro",
    zero_division=0
)

f1 = f1_score(
    y_test,
    y_pred,
    average="macro",
    zero_division=0
)

print("\n==============================")
print("18-CLASS RANDOM FOREST RESULTS")
print("==============================")

print("Accuracy :", round(accuracy, 4))
print("Macro Precision:", round(precision, 4))
print("Macro Recall   :", round(recall, 4))
print("Macro F1       :", round(f1, 4))

print("\nClassification Report:")
print(
    classification_report(
        y_test,
        y_pred,
        zero_division=0
    )
)

print("\nConfusion Matrix:")
print(confusion_matrix(y_test, y_pred))

print("\nDone.")