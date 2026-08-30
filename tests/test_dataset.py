"""Unit tests for AI dataset collection and export utilities."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from b2.dataset import DatasetCollector, DatasetExporter
from b2.entities import EntityRepository
from b2.storage import DatabaseService


class TestAIDatasetSuite(unittest.TestCase):
    def test_dataset_collector_disabled_by_default(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            collector = DatasetCollector(tmp_dir, enabled=False)
            sample_id = collector.log_speech_sample(b"RIFF...", "hello b2")
            self.assertIsNone(sample_id)

    def test_dataset_collector_opt_in_logging(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            collector = DatasetCollector(tmp_dir, enabled=True)
            sample_id = collector.log_speech_sample(b"RIFF_AUDIO_DATA", "hello b2", speaker="Alex")
            self.assertIsNotNone(sample_id)
            wav_file = collector.speech_dir / f"{sample_id}.wav"
            txt_file = collector.speech_dir / f"{sample_id}.txt"
            json_file = collector.speech_dir / f"{sample_id}.json"

            self.assertTrue(wav_file.exists())
            self.assertEqual(wav_file.read_bytes(), b"RIFF_AUDIO_DATA")
            self.assertEqual(txt_file.read_text(encoding="utf-8"), "hello b2")
            metadata = json.loads(json_file.read_text(encoding="utf-8"))
            self.assertEqual(metadata["transcript"], "hello b2")
            self.assertEqual(metadata["speaker"], "Alex")

    def test_export_llm_sft_formats(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_file = Path(tmp_dir) / "b2.sqlite3"
            db = DatabaseService(db_file)
            entities = EntityRepository(db.connection)
            entities.ensure_schema()

            entity_id = entities.create("conversation", "Turn 1")
            entities.set_metadata(entity_id, "prompt", "What is your name?")
            entities.set_metadata(entity_id, "response", "I am B2, a helpful droid.")

            exporter = DatasetExporter(db_file)
            
            # Export ShareGPT format
            sharegpt_file = Path(tmp_dir) / "sharegpt.jsonl"
            count = exporter.export_llm_sft(sharegpt_file, format_type="sharegpt")
            self.assertEqual(count, 1)
            line = json.loads(sharegpt_file.read_text(encoding="utf-8").strip())
            self.assertIn("conversations", line)
            self.assertEqual(line["conversations"][1]["value"], "What is your name?")
            self.assertEqual(line["conversations"][2]["value"], "I am B2, a helpful droid.")

            # Export Alpaca format
            alpaca_file = Path(tmp_dir) / "alpaca.jsonl"
            count_alpaca = exporter.export_llm_sft(alpaca_file, format_type="alpaca")
            self.assertEqual(count_alpaca, 1)
            line_alpaca = json.loads(alpaca_file.read_text(encoding="utf-8").strip())
            self.assertEqual(line_alpaca["instruction"], "What is your name?")
            self.assertEqual(line_alpaca["output"], "I am B2, a helpful droid.")

    def test_export_stt_manifest(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            collector = DatasetCollector(tmp_dir, enabled=True)
            collector.log_speech_sample(b"AUDIO_1", "turn left", speaker="User1")
            collector.log_speech_sample(b"AUDIO_2", "drive forward", speaker="User2")

            exporter = DatasetExporter(Path(tmp_dir) / "dummy.db")
            manifest_file = Path(tmp_dir) / "manifest.csv"
            count = exporter.export_stt_manifest(collector.speech_dir, manifest_file)
            self.assertEqual(count, 2)
            content = manifest_file.read_text(encoding="utf-8")
            self.assertIn("turn left", content)
            self.assertIn("drive forward", content)


if __name__ == "__main__":
    unittest.main()
