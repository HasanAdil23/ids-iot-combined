import pandas as pd

test_counts = {}

for chunk in pd.read_csv(
    "data/raw/kaggle_ciciomt2024/test.csv",
    usecols=["label"],
    chunksize=200000
):
    counts = chunk["label"].value_counts()

    for label, count in counts.items():
        if label in test_counts:
            test_counts[label] += count
        else:
            test_counts[label] = count

print("TEST CLASS DISTRIBUTION:")

for label, count in sorted(test_counts.items()):
    print(label, ":", count)