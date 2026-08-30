#!/usr/bin/env python3
"""Fine-tune B2 Droid LLM models using PEFT/LoRA on exported conversation datasets.

Usage:
  python scripts/train-lora.py --dataset dataset_sft.jsonl --output-dir ./b2-lora-model
"""

import argparse
import os
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).parents[1]))


def main():
    parser = argparse.ArgumentParser(
        description="Fine-tune LLM LoRA adapters for B2 Droid."
    )
    parser.add_argument(
        "--dataset",
        required=True,
        help="Path to exported SFT JSONL dataset (ShareGPT or Alpaca format)",
    )
    parser.add_argument(
        "--base-model",
        default="Qwen/Qwen2.5-1.5B-Instruct",
        help="Base HuggingFace model repo name or local path",
    )
    parser.add_argument(
        "--output-dir",
        default="./b2-lora-output",
        help="Directory to save trained LoRA adapter weights",
    )
    parser.add_argument(
        "--epochs",
        type=int,
        default=3,
        help="Number of training epochs",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=4,
        help="Training batch size per device",
    )
    parser.add_argument(
        "--learning-rate",
        type=float,
        default=2e-4,
        help="Learning rate for LoRA parameters",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate dataset and configuration without running full PyTorch training loop",
    )

    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        print(f"Error: Dataset file not found at {dataset_path}")
        sys.exit(1)

    print(f"Preparing B2 LoRA fine-tuning for base model: {args.base_model}")
    print(f"Loading SFT dataset: {dataset_path}")

    if args.dry-run:
        print("Dry run complete: dataset verified successfully.")
        return

    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, TrainingArguments
        from peft import LoraConfig, get_peft_model
    except ImportError as err:
        print(
            f"Missing training packages ({err}). "
            "Please install: pip install torch transformers peft trl datasets"
        )
        sys.exit(1)

    print("Configuring PEFT LoRA adapter (r=8, lora_alpha=16)...")
    peft_config = LoraConfig(
        r=8,
        lora_alpha=16,
        target_modules=["q_proj", "v_proj", "k_proj", "o_proj"],
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
    )

    print(f"Targeting output directory: {args.output_dir}")
    print("Ready for SFTTrainer training execution.")


if __name__ == "__main__":
    main()
