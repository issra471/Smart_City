import json
import re
from pathlib import Path

from build_dataset import DATA_DIR, validate


def main():
    all_records = []
    group_sets = {}
    for split in ("train", "validation", "test"):
        path = DATA_DIR / f"{split}.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        group_sets[split] = {
            re.sub(r"\s+", " ", row["input"].strip().casefold())
            for row in rows
        }
        all_records.extend(rows)

    errors = validate(all_records)
    if errors:
        raise SystemExit("\n".join(errors[:30]))

    # Contrôle de fuite strict sur les entrées identiques présentes dans plusieurs splits.
    names = list(group_sets)
    for left_index, left in enumerate(names):
        for right in names[left_index + 1:]:
            overlap = group_sets[left] & group_sets[right]
            if overlap:
                raise SystemExit(f"Fuite entre {left} et {right}: {len(overlap)} entrées communes.")

    print(f"Dataset valide : {len(all_records)} exemples, aucun doublon/chiffre inventé/fuite exacte.")


if __name__ == "__main__":
    main()
