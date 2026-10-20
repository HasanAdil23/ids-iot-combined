import pandas as pd
import os

TRAIN_FILE = "data/processed/ciciomt2024/train_binary.csv"
TEST_FILE = "data/processed/ciciomt2024/test_binary.csv"

OUTPUT_DIR = "data/processed/ciciomt2024"


def create_multiclass_file(input_file, output_file, max_per_class):

    df = pd.read_csv(input_file)

    labels = sorted(df["label"].unique())

    print("\nProcessing:", input_file)
    print("Number of classes:", len(labels))

    selected_parts = []

    for i, label in enumerate(labels):

        class_data = df[df["label"] == label]

        count = min(max_per_class, len(class_data))

        selected = class_data.sample(
            n=count,
            random_state=42 + i
        )

        selected_parts.append(selected)

        print(label, "->", count)

    result = pd.concat(selected_parts)

    # Shuffle the complete dataset
    result = result.sample(
        frac=1,
        random_state=42
    ).reset_index(drop=True)

    result.to_csv(output_file, index=False)

    print("\nCreated:", output_file)
    print("Total rows:", len(result))

    print("\nClass distribution:")
    print(result["label"].value_counts())


os.makedirs(OUTPUT_DIR, exist_ok=True)

create_multiclass_file(
    TRAIN_FILE,
    os.path.join(OUTPUT_DIR, "train_multiclass.csv"),
    max_per_class=5000
)

create_multiclass_file(
    TEST_FILE,
    os.path.join(OUTPUT_DIR, "test_multiclass.csv"),
    max_per_class=1000
)

print("\nDone.")