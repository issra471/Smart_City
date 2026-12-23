"""Fine-tune FLAN-T5-base avec LoRA sur le dataset local."""

import json
from pathlib import Path

import torch
from datasets import load_dataset
from peft import LoraConfig, TaskType, get_peft_model
from transformers import (
    AutoModelForSeq2SeqLM,
    AutoTokenizer,
    DataCollatorForSeq2Seq,
    EarlyStoppingCallback,
    Seq2SeqTrainer,
    Seq2SeqTrainingArguments,
)


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "models" / "flan_t5_event_generator"
MODEL_NAME = "google/flan-t5-base"
MAX_SOURCE_LEN = 256
MAX_TARGET_LEN = 192
CPU_TRAIN_LIMIT = 864
CPU_EVAL_LIMIT = 32


def _validate_target_modules(model):
    """Vérifie les vrais noms de projection T5 avant d'appliquer LoRA."""
    module_names = {name.rsplit(".", 1)[-1] for name, _ in model.named_modules()}
    missing = {"q", "v"} - module_names
    if missing:
        raise RuntimeError(
            "Les modules LoRA attendus sont absents du modèle : "
            + ", ".join(sorted(missing))
        )
    return sorted({"q", "v"} & module_names)


def _tokenize_dataset(dataset, tokenizer):
    def tokenize(batch):
        source = [
            f"{instruction}\nDescription : {text}"
            for instruction, text in zip(batch["instruction"], batch["input"])
        ]
        encoded = tokenizer(
            source,
            truncation=True,
            max_length=MAX_SOURCE_LEN,
            padding=False,
        )
        labels = tokenizer(
            text_target=batch["output"],
            truncation=True,
            max_length=MAX_TARGET_LEN,
            padding=False,
        )
        encoded["labels"] = labels["input_ids"]
        return encoded

    return dataset.map(
        tokenize,
        batched=True,
        remove_columns=dataset["train"].column_names,
        desc="Tokenisation des descriptions",
    )


def main():
    train_file = DATA_DIR / "train.jsonl"
    validation_file = DATA_DIR / "validation.jsonl"
    if not train_file.is_file() or not validation_file.is_file():
        raise SystemExit("Dataset absent. Lancez d'abord : python ml/build_dataset.py")

    dataset = load_dataset(
        "json",
        data_files={
            "train": str(train_file),
            "validation": str(validation_file),
        },
    )
    use_cuda = torch.cuda.is_available()
    epochs = 5 if use_cuda else 1
    if not use_cuda:
        print(
            "CPU détecté : entraînement de démonstration sur "
            f"{min(CPU_TRAIN_LIMIT, len(dataset['train']))} exemples et {epochs} époques. "
            "Pour un entraînement complet, utilisez le notebook Colab T4."
        )
        dataset["train"] = dataset["train"].shuffle(seed=42).select(
            range(min(CPU_TRAIN_LIMIT, len(dataset["train"])))
        )
        dataset["validation"] = dataset["validation"].select(
            range(min(CPU_EVAL_LIMIT, len(dataset["validation"])))
        )

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    base_model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_NAME)
    targets = _validate_target_modules(base_model)
    model = get_peft_model(
        base_model,
        LoraConfig(
            task_type=TaskType.SEQ_2_SEQ_LM,
            r=16,
            lora_alpha=32,
            lora_dropout=0.05,
            bias="none",
            target_modules=targets,
        ),
    )
    model.print_trainable_parameters()

    tokenized = _tokenize_dataset(dataset, tokenizer)
    collator = DataCollatorForSeq2Seq(
        tokenizer=tokenizer,
        model=model,
        padding=True,
        label_pad_token_id=-100,
    )
    bf16_enabled = bool(use_cuda and torch.cuda.is_bf16_supported())

    args = Seq2SeqTrainingArguments(
        output_dir=str(OUTPUT_DIR),
        per_device_train_batch_size=4 if use_cuda else 2,
        per_device_eval_batch_size=4 if use_cuda else 2,
        gradient_accumulation_steps=4 if use_cuda else 2,
        learning_rate=3e-4,
        num_train_epochs=epochs,
        warmup_ratio=0.05,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        predict_with_generate=False,
        logging_steps=5,
        save_total_limit=2,
        bf16=bf16_enabled,
        fp16=False,
        dataloader_num_workers=0,
        report_to="none",
        seed=42,
    )
    trainer = Seq2SeqTrainer(
        model=model,
        args=args,
        train_dataset=tokenized["train"],
        eval_dataset=tokenized["validation"],
        processing_class=tokenizer,
        data_collator=collator,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=2)],
    )
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    trainer.train()
    trainer.save_model(str(OUTPUT_DIR))
    tokenizer.save_pretrained(str(OUTPUT_DIR))

    summary = {
        "base_model": MODEL_NAME,
        "adapter": "LoRA / PEFT",
        "target_modules": targets,
        "r": 16,
        "lora_alpha": 32,
        "lora_dropout": 0.05,
        "epochs_requested": epochs,
        "train_examples": len(tokenized["train"]),
        "validation_examples": len(tokenized["validation"]),
        "device": "cuda" if use_cuda else "cpu",
        "bf16": bf16_enabled,
        "fp16": False,
        "training_metrics": trainer.state.log_history,
    }
    (OUTPUT_DIR / "training_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Adaptateur LoRA entraîné : {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
