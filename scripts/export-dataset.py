#!/usr/bin/env python3
"""CLI utility to export B2 Droid interaction logs into AI model training datasets.

Usage:
  python scripts/export-dataset.py --task llm --format sharegpt --output dataset_sft.jsonl
  python scripts/export-dataset.py --task stt --output speech_manifest.csv
"""

import argparse
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).parents[1]))

from b2.config import DATA_DIR
from b2.dataset import DatasetExporter


def main():
    parser = argparse.ArgumentParser(
        description="Export B2 Droid data into AI model training datasets."
    )
    parser.add_argument(
        "--task",
        choices=["llm", "stt"],
        default="llm",
        help="Target model training task (llm=LLM SFT, stt=Speech STT/TTS)",
    )
    parser.add_argument(
        "--db",
        default=str(DATA_DIR / "b2.sqlite3"),
        help="Path to B2 SQLite database",
    )
    parser.add_argument(
        "--format",
        choices=["sharegpt", "alpaca"],
        default="sharegpt",
        help="LLM dataset output format",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output filepath for exported dataset",
    )
    parser.add_argument(
        "--speech-dir",
        default=str(DATA_DIR / "dataset" / "speech"),
        help="Path to collected speech audio samples",
    )

    args = parser.parse_args()
    exporter = DatasetExporter(args.db)

    if args.task == "llm":
        count = exporter.export_llm_sft(args.output, format_type=args.format)
        print(f"Exported {count} LLM conversation samples in {args.format} format to {args.output}")
    elif args.task == "stt":
        count = exporter.export_stt_manifest(args.speech_dir, args.output)
        print(f"Exported {count} speech samples to LJSpeech manifest at {args.output}")


if __name__ == "__main__":
    main()
