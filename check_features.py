import pandas as pd
import numpy as np

TRAIN_FILE = "data/processed/ciciomt2024/train_binary_balanced.csv"
TEST_FILE = "data/processed/ciciomt2024/test_binary_balanced.csv"

for file in [TRAIN_FILE, TEST_FILE]:

    print("\n==============================")
    print("Checking:", file)
    print("==============================")

    df = pd.read_csv(file)

    print("Shape:", df.shape)

    # Remove label columns
    X = df.drop(columns=["label", "binary_label"])

    print("\nNumber of features:", X.shape[1])

    # Check missing values
    missing = X.isna().sum().sum()
    print("Total NaN values:", missing)

    # Check infinite values
    infinite = np.isinf(X.select_dtypes(include=np.number)).sum().sum()
    print("Total infinite values:", infinite)

    # Check data types
    non_numeric = X.select_dtypes(exclude=np.number).columns.tolist()
    print("Non-numeric columns:", non_numeric)

print("\nDone.")