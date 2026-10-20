import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix

train_path = "data/processed/ciciomt2024/train_multiclass.csv"
test_path = "data/processed/ciciomt2024/test_multiclass.csv"

train = pd.read_csv(train_path)
test = pd.read_csv(test_path)

features = [col for col in train.columns if col not in ["label", "binary_label"]]

X_train = train[features]
y_train = train["label"]

X_test = test[features]
y_test = test["label"]

model = RandomForestClassifier(
    n_estimators=100,
    random_state=42,
    n_jobs=-1
)

model.fit(X_train, y_train)

y_pred = model.predict(X_test)

classes = sorted(y_test.unique())

cm = confusion_matrix(y_test, y_pred, labels=classes)

print("\nTop confusion pairs:\n")

confusions = []

for i in range(len(classes)):
    for j in range(len(classes)):
        if i != j and cm[i][j] > 0:
            confusions.append((cm[i][j], classes[i], classes[j]))

confusions.sort(reverse=True)

for count, actual, predicted in confusions[:15]:
    print(actual, "->", predicted, ":", count)