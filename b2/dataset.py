"""Dataset collection, formatting, and export utilities for AI model training.

Supports exporting conversation turns for LLM SFT/LoRA fine-tuning, speech audio
pairs for STT/TTS fine-tuning, and vision observations for object detection fine-tuning.
"""

import csv
import json
import os
import sqlite3
import time
from pathlib import Path


class DatasetCollector:
    """Manages opt-in logging of multimodal interaction samples for model training."""

    def __init__(self, data_dir, enabled=False):
        self.data_dir = Path(data_dir) / "dataset"
        self.enabled = enabled
        self.speech_dir = self.data_dir / "speech"
        self.vision_dir = self.data_dir / "vision"
        if self.enabled:
            self.speech_dir.mkdir(parents=True, exist_ok=True)
            self.vision_dir.mkdir(parents=True, exist_ok=True)

    def log_speech_sample(self, wav_bytes, transcript, speaker=None):
        if not self.enabled or not wav_bytes or not transcript:
            return None
        timestamp = int(time.time() * 1000)
        sample_id = f"speech_{timestamp}"
        wav_path = self.speech_dir / f"{sample_id}.wav"
        txt_path = self.speech_dir / f"{sample_id}.txt"
        json_path = self.speech_dir / f"{sample_id}.json"

        wav_path.write_bytes(wav_bytes)
        txt_path.write_text(transcript.strip(), encoding="utf-8")
        metadata = {
            "id": sample_id,
            "timestamp": timestamp,
            "transcript": transcript.strip(),
            "speaker": speaker or "unknown",
            "audio_file": wav_path.name,
        }
        json_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        return sample_id

    def log_vision_sample(self, frame_bytes, object_labels, person_label=None):
        if not self.enabled or frame_bytes is None:
            return None
        timestamp = int(time.time() * 1000)
        sample_id = f"vision_{timestamp}"
        img_path = self.vision_dir / f"{sample_id}.jpg"
        json_path = self.vision_dir / f"{sample_id}.json"

        img_path.write_bytes(frame_bytes)
        metadata = {
            "id": sample_id,
            "timestamp": timestamp,
            "objects": object_labels or [],
            "person": person_label,
            "image_file": img_path.name,
        }
        json_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        return sample_id


class DatasetExporter:
    """Exports persisted interaction logs into standard AI model training formats."""

    def __init__(self, db_connection_or_path):
        if isinstance(db_connection_or_path, (str, Path)):
            self.db_path = str(db_connection_or_path)
            self._own_conn = True
        else:
            self.conn = db_connection_or_path
            self.db_path = None
            self._own_conn = False

    def _get_connection(self):
        if self._own_conn:
            return sqlite3.connect(self.db_path)
        return self.conn

    def export_llm_sft(self, output_path, format_type="sharegpt", system_prompt=None):
        """Export stored entity conversations into LLM SFT datasets (ShareGPT or Alpaca)."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            # Fetch entity metadata and observation entries with text responses
            cursor.execute(
                """SELECT e.id, em.key, em.value_json
                   FROM entities e
                   JOIN entity_metadata em ON e.id = em.entity_id
                   WHERE em.namespace = 'core' AND em.key IN ('prompt', 'response', 'person')"""
            )
            rows = cursor.fetchall()
        except sqlite3.OperationalError:
            rows = []
        finally:
            if self._own_conn:
                conn.close()

        # Group data into conversational turns
        entity_dialogs = {}
        for entity_id, key, val_json in rows:
            if entity_id not in entity_dialogs:
                entity_dialogs[entity_id] = {}
            try:
                entity_dialogs[entity_id][key] = json.loads(val_json)
            except (json.JSONDecodeError, TypeError):
                entity_dialogs[entity_id][key] = val_json

        dataset = []
        default_sys = system_prompt or "You are B2, a friendly, observant voice droid."

        for entity_id, data in entity_dialogs.items():
            user_msg = data.get("prompt")
            assistant_msg = data.get("response")
            if not user_msg or not assistant_msg:
                continue

            if format_type.lower() == "sharegpt":
                sample = {
                    "id": f"b2_dialog_{entity_id}",
                    "conversations": [
                        {"from": "system", "value": default_sys},
                        {"from": "human", "value": str(user_msg)},
                        {"from": "gpt", "value": str(assistant_msg)},
                    ],
                }
            else:  # Alpaca format
                sample = {
                    "instruction": str(user_msg),
                    "input": "",
                    "output": str(assistant_msg),
                    "system": default_sys,
                }
            dataset.append(sample)

        with open(output_path, "w", encoding="utf-8") as f:
            for item in dataset:
                f.write(json.dumps(item) + "\n")

        return len(dataset)

    def export_stt_manifest(self, speech_dataset_dir, output_csv_path):
        """Export collected speech recordings into LJSpeech CSV format for Whisper/Piper fine-tuning."""
        speech_dir = Path(speech_dataset_dir)
        output_csv_path = Path(output_csv_path)
        output_csv_path.parent.mkdir(parents=True, exist_ok=True)

        samples = []
        if speech_dir.is_dir():
            for json_file in sorted(speech_dir.glob("*.json")):
                try:
                    data = json.loads(json_file.read_text(encoding="utf-8"))
                    wav_file = data.get("audio_file")
                    transcript = data.get("transcript")
                    if wav_file and transcript and (speech_dir / wav_file).exists():
                        sample_id = data.get("id", json_file.stem)
                        samples.append((sample_id, transcript, transcript))
                except (json.JSONDecodeError, OSError):
                    continue

        with open(output_csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, delimiter="|")
            for sample in samples:
                writer.writerow(sample)

        return len(samples)
