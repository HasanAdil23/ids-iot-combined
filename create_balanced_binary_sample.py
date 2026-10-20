import pandas as pd
import os

TRAIN_FILE = "data/processed/ciciomt2024/train_binary.csv"
TEST_FILE = "data/processed/ciciomt2024/test_binary.csv"

OUTPUT_DIR = "data/processed/ciciomt2024"

def create_balanced_file(input_file, output_file, benign_count, attack_count):
    df = pd.read_csv(input_file)

    attack_labels = sorted(
        df.loc[df["binary_label"] == 1, "label"].unique()
    )

    print("\nProcessing:", input_file)
    print("Attack classes:", len(attack_labels))

    # Select benign samples
    benign = df[df["binary_label"] == 0].sample(
        n=benign_count,
        random_state=42
    )

    # Divide attack samples across all attack classes
    base_count = attack_count // len(attack_labels)
    remainder = attack_count % len(attack_labels)

    attack_parts = []

    for i, attack_label in enumerate(attack_labels):
        count = base_count

        if i < remainder:
            count += 1

        class_data = df[df["label"] == attack_label]

        selected = class_data.sample(
            n=count,
            random_state=42 + i
        )

        attack_parts.append(selected)

        print(attack_label, "->", count)

    attacks = pd.concat(attack_parts)

    # Combine benign and attack samples
    result = pd.concat([benign, attacks])

    # Shuffle everything
    result = result.sample(
        frac=1,
        random_state=42
    ).reset_index(drop=True)

    result.to_csv(output_file, index=False)

    print("\nCreated:", output_file)
    print("Total rows:", len(result))
    print("\nBinary distribution:")
    print(result["binary_label"].value_counts())

    print("\nOriginal label distribution:")
    print(result["label"].value_counts())


os.makedirs(OUTPUT_DIR, exist_ok=True)

create_balanced_file(
    TRAIN_FILE,
    os.path.join(OUTPUT_DIR, "train_binary_balanced.csv"),
    benign_count=5000,
    attack_count=5000
)

create_balanced_file(
    TEST_FILE,
    os.path.join(OUTPUT_DIR, "test_binary_balanced.csv"),
    benign_count=1000,
    attack_count=1000
)

print("\nDone.")