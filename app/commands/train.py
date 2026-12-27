"""Train and evaluate a local review-only model against operator-supplied CSV."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

from app.services.risk import FEATURES, features, probability


def train(rows):
    partitions = {"train": [], "test": []}
    groups = {}
    seen = {}
    for row in rows:
        url, group, split, label = (
            row["url"],
            row["domain_group"],
            row["split"],
            int(row["label"]),
        )
        if not group or groups.setdefault(group, split) != split or label not in (0, 1):
            raise ValueError("Check labels and domain separation")
        if url in seen:
            if seen[url] != (split, label):
                raise ValueError("Cross-split or conflicting duplicate URL")
            continue
        seen[url] = (split, label)
        partitions[split].append((features(url), label))
    if any({y for _, y in part} != {0, 1} for part in partitions.values()):
        raise ValueError("Both classes required in train and test")
    weights = [0.0] * len(FEATURES)
    for _ in range(150):
        gradient = [0.0] * len(weights)
        for x, y in partitions["train"]:
            err = probability(weights, x) - y
            for i, value in enumerate(x):
                gradient[i] += err * value
        weights = [
            w - 0.5 * (g / len(partitions["train"]) + 0.01 * w)
            for w, g in zip(weights, gradient)
        ]
    test = partitions["test"]
    matrix = [[0, 0], [0, 0]]
    for x, y in test:
        matrix[y][int(probability(weights, x) >= 0.5)] += 1
    (_, fp), (fn, tp) = matrix
    version = "shadow-" + hashlib.sha256(json.dumps(weights).encode()).hexdigest()[:12]
    return dict(
        version=version,
        weights=weights,
        features=FEATURES,
        evaluation=dict(
            n=len(test),
            matrix=matrix,
            precision=tp / max(1, tp + fp),
            recall=tp / (tp + fn),
            f1=2 * tp / (2 * tp + fp + fn),
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.csv.open(newline="") as data:
        model = train(csv.DictReader(data))
    with args.output.open("x") as artifact:
        json.dump(model, artifact, indent=2)
    print(model["evaluation"])
