import pandas as pd
import os

TRAIN_FILE = "data/raw/kaggle_ciciomt2024/train.csv"
TEST_FILE = "data/raw/kaggle_ciciomt2024/test.csv"

OUTPUT_DIR = "data/processed/ciciomt2024"

TRAIN_PER_CLASS = 5000
TEST_PER_CLASS = 1000

os.makedirs(OUTPUT_DIR, exist_ok=True)


def create_sample(input_file, output_file, samples_per_class):
    collected = {}
    finished = set()

    for chunk in pd.read_csv(input_file, chunksize=200000):

        chunk["binary_label"] = chunk["label"].apply(
            lambda x: 0 if x == "benign" else 1
        )

        for label in chunk["label"].unique():

            if label in finished:
                continue

            label_rows = chunk[chunk["label"] == label]

            if label not in collected:
                collected[label] = []

            remaining = samples_per_class - sum(
                len(part) for part in collected[label]
            )

            if remaining > 0:
                collected[label].append(
                    label_rows.head(remaining)
                )

            total_collected = sum(
                len(part) for part in collected[label]
            )

            if total_collected >= samples_per_class:
                finished.add(label)

        if len(finished) == 18:
            break

    result_parts = []

    for label in collected:
        result_parts.append(
            pd.concat(collected[label], ignore_index=True)
        )

    result = pd.concat(result_parts, ignore_index=True)

    result = result.sample(
        frac=1,
        random_state=42
    ).reset_index(drop=True)

    result.to_csv(output_file, index=False)

    print("Created:", output_file)
    print("Rows:", len(result))
    print("\nBinary label distribution:")
    print(result["binary_label"].value_counts())
    print("\nOriginal label distribution:")
    print(result["label"].value_counts())


print("Creating training sample...")
create_sample(
    TRAIN_FILE,
    OUTPUT_DIR + "/train_binary.csv",
    TRAIN_PER_CLASS
)

print("\nCreating test sample...")
create_sample(
    TEST_FILE,
    OUTPUT_DIR + "/test_binary.csv",
    TEST_PER_CLASS
)

print("\nSampling complete.")