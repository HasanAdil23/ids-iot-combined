import pandas as pd

train_counts = {}

for chunk in pd.read_csv(
    "data/raw/kaggle_ciciomt2024/train.csv",
    usecols=["label"],
    chunksize=200000
):
    counts = chunk["label"].value_counts()

    for label, count in counts.items():
        if label in train_counts:
            train_counts[label] += count
        else:
            train_counts[label] = count

print("TRAIN CLASS DISTRIBUTION:")

for label, count in sorted(train_counts.items()):
    print(label, ":", count)