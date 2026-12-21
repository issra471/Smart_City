"""Télécharge les sources publiques uniquement pour étudier et documenter leur format."""
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def main():
    try:
        from datasets import load_dataset
    except ImportError as exc:
        raise SystemExit("Installez datasets : pip install datasets") from exc

    downloads = ROOT / "data" / "raw"
    downloads.mkdir(parents=True, exist_ok=True)

    french = load_dataset("angeluriot/french_instruct", split="train")
    french.select(range(min(500, len(french)))).to_json(
        downloads / "french_instruct_sample.jsonl",
        force_ascii=False,
    )

    # PAWS-X est conservé comme source de reformulation potentielle.
    paws = load_dataset("google-research-datasets/paws-x", "fr")
    paws["train"].select(range(min(500, len(paws["train"])))).to_json(
        downloads / "paws_x_fr_sample.jsonl",
        force_ascii=False,
    )

    print("Sources publiques téléchargées dans", downloads)


if __name__ == "__main__":
    main()
