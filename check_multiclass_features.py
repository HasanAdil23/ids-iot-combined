import pandas as pd
import numpy as np

TRAIN_FILE = "data/processed/ciciomt2024/train_multiclass.csv"
TEST_FILE = "data/processed/ciciomt2024/test_multiclass.csv"

for file in [TRAIN_FILE, TEST_FILE]:

    print("\n==============================")
    print("Checking:", file)
    print("==============================")

    df = pd.read_csv(file)

    X = df.drop(columns=["label", "binary_label"])

    print("Shape:", X.shape)
    print("NaN values:", X.isna().sum().sum())
    print(
        "Infinite values:",
        np.isinf(X.select_dtypes(include=np.number)).sum().sum()
    )
    print(
        "Non-numeric columns:",
        X.select_dtypes(exclude=np.number).columns.tolist()
    )

print("\nDone.")