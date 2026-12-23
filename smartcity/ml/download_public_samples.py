"""Essaie un échantillon borné de French Instruct et OrangeSum."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "data" / "raw"
LIMIT = 2000


def main():
    from datasets import load_dataset

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    report = {}
    try:
        dataset = load_dataset("angeluriot/french_instruct", split="train", streaming=True)
        samples = []
        for row in dataset:
            samples.append(row)
            if len(samples) >= LIMIT:
                break
        columns = list(samples[0]) if samples else []
        (RAW_DIR / "french_instruct_sample.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in samples),
            encoding="utf-8",
        )
        report["french_instruct"] = {"rows_sampled": len(samples), "columns": columns}
    except Exception as exc:
        report["french_instruct"] = {"error": str(exc)}

    try:
        dataset = load_dataset("GEM/OrangeSum", streaming=True)
        config_names = list(dataset)
        report["orangesum"] = {"configs": config_names}
        if config_names:
            split_name = next(iter(dataset[config_names[0]]))
            samples = list(dataset[config_names[0]][split_name].take(LIMIT))
            columns = list(samples[0]) if samples else []
            (RAW_DIR / "orangesum_sample.jsonl").write_text(
                "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in samples),
                encoding="utf-8",
            )
            report["orangesum"].update(
                {"split": split_name, "rows_sampled": len(samples), "columns": columns}
            )
    except Exception as exc:
        report["orangesum"] = {"error": str(exc)}

    print(json.dumps(report, ensure_ascii=False, indent=2))
    (RAW_DIR / "public_sample_inspection.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
