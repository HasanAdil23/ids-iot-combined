import pandas as pd
from xgboost import XGBClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.preprocessing import LabelEncoder
import time

TRAIN_FILE = "data/processed/ciciomt2024/train_multiclass.csv"
TEST_FILE = "data/processed/ciciomt2024/test_multiclass.csv"

print("Loading data...")

train_df = pd.read_csv(TRAIN_FILE)
test_df = pd.read_csv(TEST_FILE)

X_train = train_df.drop(columns=["label", "binary_label"])
X_test = test_df.drop(columns=["label", "binary_label"])

# Convert attack names into numeric class IDs
label_encoder = LabelEncoder()

y_train = label_encoder.fit_transform(train_df["label"])
y_test = label_encoder.transform(test_df["label"])

print("Training shape:", X_train.shape)
print("Testing shape:", X_test.shape)
print("Number of classes:", len(label_encoder.classes_))

print("\nTraining XGBoost...")

start_time = time.time()

model = XGBClassifier(
    n_estimators=100,
    max_depth=6,
    learning_rate=0.1,
    random_state=42,
    n_jobs=-1,
    eval_metric="mlogloss"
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
print("18-CLASS XGBOOST RESULTS")
print("==============================")

print("Accuracy      :", round(accuracy, 4))
print("Macro Precision:", round(precision, 4))
print("Macro Recall   :", round(recall, 4))
print("Macro F1       :", round(f1, 4))

print("\nClassification Report:")

print(
    classification_report(
        y_test,
        y_pred,
        labels=range(len(label_encoder.classes_)),
        target_names=label_encoder.classes_,
        zero_division=0
    )
)

print("\nConfusion Matrix:")

cm = confusion_matrix(
    y_test,
    y_pred,
    labels=range(len(label_encoder.classes_))
)

print(cm)

print("\nClass order used in confusion matrix:")
for i, label in enumerate(label_encoder.classes_):
    print(i, "=", label)

print("\nDone.")