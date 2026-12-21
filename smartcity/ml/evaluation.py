"""Compare FLAN-T5-base et FLAN-T5-base + LoRA sur le jeu test réel."""

import json
import re
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer


ROOT = Path(__file__).resolve().parent
TEST_FILE = ROOT / "data" / "test.jsonl"
ADAPTER_DIR = ROOT / "models" / "flan_t5_event_generator"
REPORT_DIR = ROOT / "reports"
MODEL_NAME = "google/flan-t5-base"
NUMBER_PATTERN = re.compile(r"\b\d+(?::\d+)?\b")
DATE_PATTERN = re.compile(r"\b(?:\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|\d{4}-\d{2}-\d{2})\b")


def _generate(tokenizer, model, item):
    prompt = f"{item['instruction']}\nDescription : {item['input']}"
    tokens = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=256)
    device = next(model.parameters()).device
    tokens = {name: value.to(device) for name, value in tokens.items()}
    instruction = item["instruction"].casefold()
    if "titre" in instruction:
        max_new_tokens = 40
    elif "résum" in instruction or "resum" in instruction:
        max_new_tokens = 96
    else:
        max_new_tokens = 128
    with torch.no_grad():
        generated = model.generate(
            **tokens,
            max_new_tokens=max_new_tokens,
            num_beams=1,
            no_repeat_ngram_size=3,
        )
    return tokenizer.decode(generated[0], skip_special_tokens=True).strip()


def _hallucination_rate(inputs, predictions):
    flagged = 0
    for source, output in zip(inputs, predictions):
        source_numbers = set(NUMBER_PATTERN.findall(source))
        output_numbers = set(NUMBER_PATTERN.findall(output))
        has_new_date = bool(DATE_PATTERN.search(output)) and not DATE_PATTERN.search(source)
        if output_numbers - source_numbers or has_new_date:
            flagged += 1
    return flagged / len(predictions) if predictions else 0.0


def main():
    if not TEST_FILE.is_file():
        raise SystemExit("Jeu de test absent : lancez python ml/build_dataset.py.")
    if not (ADAPTER_DIR / "adapter_config.json").is_file():
        raise SystemExit("Adaptateur LoRA absent : lancez python ml/train_lora.py.")

    examples = [
        json.loads(line)
        for line in TEST_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    tokenizer = AutoTokenizer.from_pretrained(str(ADAPTER_DIR))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    base_model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_NAME).to(device).eval()
    tuned_model = PeftModel.from_pretrained(
        AutoModelForSeq2SeqLM.from_pretrained(MODEL_NAME).to(device),
        str(ADAPTER_DIR),
    ).eval()

    originals = [item["input"] for item in examples]
    references = [item["output"] for item in examples]
    base_predictions = [_generate(tokenizer, base_model, item) for item in examples]
    tuned_predictions = [_generate(tokenizer, tuned_model, item) for item in examples]

    import evaluate

    rouge = evaluate.load("rouge")
    base_rouge = rouge.compute(predictions=base_predictions, references=references)
    tuned_rouge = rouge.compute(predictions=tuned_predictions, references=references)
    bertscore = evaluate.load("bertscore")
    base_bert = bertscore.compute(
        predictions=base_predictions,
        references=references,
        lang="fr",
    )
    tuned_bert = bertscore.compute(
        predictions=tuned_predictions,
        references=references,
        lang="fr",
    )

    report = {
        "model": MODEL_NAME,
        "test_examples": len(examples),
        "base": {
            "rouge": base_rouge,
            "bertscore_f1": sum(base_bert["f1"]) / len(base_bert["f1"]),
            "hallucination_rate": _hallucination_rate(originals, base_predictions),
        },
        "lora": {
            "rouge": tuned_rouge,
            "bertscore_f1": sum(tuned_bert["f1"]) / len(tuned_bert["f1"]),
            "hallucination_rate": _hallucination_rate(originals, tuned_predictions),
        },
        "examples": [
            {
                "original": originals[index],
                "before_lora": base_predictions[index],
                "after_lora": tuned_predictions[index],
                "reference": references[index],
            }
            for index in range(min(10, len(examples)))
        ],
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "evaluation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = [
        "# Évaluation AI Event Description Generator",
        "",
        f"Jeu de test : {len(examples)} exemples. Les scores ci-dessous sont calculés à l'exécution.",
        "",
        "| Modèle | ROUGE-1 | ROUGE-2 | ROUGE-L | BERTScore F1 | Taux de sorties à vérifier |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for label, metrics in (("FLAN-T5 avant LoRA", report["base"]), ("FLAN-T5 après LoRA", report["lora"])):
        rouge_scores = metrics["rouge"]
        lines.append(
            f"| {label} | {rouge_scores['rouge1']:.4f} | {rouge_scores['rouge2']:.4f} "
            f"| {rouge_scores['rougeL']:.4f} | {metrics['bertscore_f1']:.4f} "
            f"| {metrics['hallucination_rate']:.1%} |"
        )
    lines.extend([
        "",
        "## Original | FLAN-T5 avant | FLAN-T5 après LoRA",
        "",
        "| Original | FLAN-T5 avant | FLAN-T5 après LoRA | Référence |",
        "|---|---|---|---|",
    ])
    for item in report["examples"]:
        cells = [
            item["original"],
            item["before_lora"],
            item["after_lora"],
            item["reference"],
        ]
        lines.append("| " + " | ".join(value.replace("|", "\\|").replace("\n", " ") for value in cells) + " |")
    lines.append("")
    (REPORT_DIR / "evaluation_report.md").write_text(
        "\n".join(lines),
        encoding="utf-8",
    )
    print(json.dumps({key: report[key] for key in ("test_examples", "base", "lora")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
