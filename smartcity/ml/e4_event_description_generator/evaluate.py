import json
from pathlib import Path

import torch
from datasets import load_dataset
from peft import PeftModel
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data" / "processed"
ADAPTER_DIR = ROOT / "models" / "flan_t5_event_generator"
BASE_MODEL = "google/flan-t5-base"


def load_adapter():
    tokenizer = AutoTokenizer.from_pretrained(
        str(ADAPTER_DIR) if (ADAPTER_DIR / "adapter_config.json").exists() else BASE_MODEL
    )
    base = AutoModelForSeq2SeqLM.from_pretrained(BASE_MODEL)
    if (ADAPTER_DIR / "adapter_config.json").exists():
        model = PeftModel.from_pretrained(base, str(ADAPTER_DIR))
    else:
        model = base
    model.eval()
    return tokenizer, model


def generate(tokenizer, model, prompt):
    inputs = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=512)
    with torch.no_grad():
        ids = model.generate(**inputs, max_new_tokens=256, num_beams=4)
    return tokenizer.decode(ids[0], skip_special_tokens=True)


def main():
    test = load_dataset("json", data_files={"test": str(DATA_DIR / "test.jsonl")})["test"]
    tokenizer, model = load_adapter()

    predictions = []
    references = []
    examples = []
    for i, item in enumerate(test):
        category = f" Catégorie : {item['category']}." if item.get("category") else ""
        prompt = f"{item['instruction']}{category}\nDescription : {item['input']}"
        prediction = generate(tokenizer, model, prompt)
        predictions.append(prediction)
        references.append(item["output"])
        if i < 20:
            examples.append({
                "original": item["input"],
                "reference": item["output"],
                "prediction": prediction,
            })

    try:
        import evaluate
        rouge = evaluate.load("rouge")
        rouge_scores = rouge.compute(
            predictions=predictions,
            references=references,
            use_aggregator=True,
        )
    except Exception as exc:
        rouge_scores = {"error": str(exc)}

    output = {
        "test_examples": len(test),
        "rouge": rouge_scores,
        "examples": examples,
        "adapter_present": (ADAPTER_DIR / "adapter_config.json").exists(),
    }
    report = ROOT / "evaluation_report.json"
    report.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
