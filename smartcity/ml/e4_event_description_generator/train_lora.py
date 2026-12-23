import copy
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
DATA_DIR = ROOT / "data" / "processed"
OUTPUT_DIR = ROOT / "models" / "flan_t5_event_generator"
BASE_MODEL = "google/flan-t5-base"


def format_example(example):
    category = f" Catégorie : {example['category']}." if example.get("category") else ""
    prompt = f"{example['instruction']}{category}\nDescription : {example['input']}"
    return prompt, example["output"]


def main():
    dataset = load_dataset(
        "json",
        data_files={
            "train": str(DATA_DIR / "train.jsonl"),
            "validation": str(DATA_DIR / "validation.jsonl"),
            "test": str(DATA_DIR / "test.jsonl"),
        },
    )
    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL)
    model = AutoModelForSeq2SeqLM.from_pretrained(BASE_MODEL)

    lora_config = LoraConfig(
        task_type=TaskType.SEQ_2_SEQ_LM,
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        target_modules=["q", "v"],
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    def tokenize(split):
        prompts = []
        outputs = []
        for example in split:
            prompt, output = format_example(example)
            prompts.append(prompt)
            outputs.append(output)
        inputs = tokenizer(
            prompts,
            truncation=True,
            max_length=512,
            padding=False,
        )
        targets = tokenizer(
            text_target=outputs,
            truncation=True,
            max_length=256,
            padding=False,
        )
        inputs["labels"] = targets["input_ids"]
        return inputs

    tokenized = dataset.map(tokenize, batched=True, remove_columns=dataset["train"].column_names)
    collator = DataCollatorForSeq2Seq(tokenizer=tokenizer, model=model, padding=True)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    training_args = Seq2SeqTrainingArguments(
        output_dir=str(OUTPUT_DIR),
        per_device_train_batch_size=2,
        per_device_eval_batch_size=2,
        gradient_accumulation_steps=8,
        learning_rate=2e-4,
        num_train_epochs=5,
        warmup_ratio=0.1,
        predict_with_generate=True,
        generation_max_length=256,
        logging_steps=10,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        save_total_limit=2,
        fp16=torch.cuda.is_available(),
        bf16=False,
        report_to="none",
    )

    trainer = Seq2SeqTrainer(
        model=model,
        args=training_args,
        train_dataset=tokenized["train"],
        eval_dataset=tokenized["validation"],
        processing_class=tokenizer,
        data_collator=collator,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=2)],
    )
    trainer.train()
    trainer.save_model(str(OUTPUT_DIR))
    tokenizer.save_pretrained(str(OUTPUT_DIR))

    (OUTPUT_DIR / "training_summary.json").write_text(
        json.dumps({
            "base_model": BASE_MODEL,
            "lora": {"r": 16, "lora_alpha": 32, "lora_dropout": 0.05, "target_modules": ["q", "v"]},
            "train_examples": len(tokenized["train"]),
            "validation_examples": len(tokenized["validation"]),
            "test_examples": len(tokenized["test"]),
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Adaptateurs LoRA enregistrés dans {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
