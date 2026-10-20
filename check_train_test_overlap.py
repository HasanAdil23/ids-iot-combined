import pandas as pd

train_path = "data/processed/ciciomt2024/train_multiclass.csv"
test_path = "data/processed/ciciomt2024/test_multiclass.csv"

train = pd.read_csv(train_path)
test = pd.read_csv(test_path)

features = [col for col in train.columns if col not in ["label", "binary_label"]]

print("Train rows:", len(train))
print("Test rows:", len(test))
print("Number of features:", len(features))

train_features = train[features].astype(str).agg("|".join, axis=1)
test_features = test[features].astype(str).agg("|".join, axis=1)

train_set = set(train_features)

overlap = 0

for row in test_features:
    if row in train_set:
        overlap += 1

print("\nExact feature-row overlap:")
print("Test rows also found in train:", overlap)
print("Percentage of test rows overlapping:",
      round((overlap / len(test)) * 100, 2), "%")