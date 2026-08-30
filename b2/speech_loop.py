"""Speech capture pipeline and concurrent Whisper STT transcription."""

import concurrent.futures
import os
import time
from b2.commands import is_noise


class SpeechLoopPipeline:
    """Manages asynchronous speech transcription with continuous utterance capture."""

    def __init__(self, speech_service, mic, max_workers=2, max_continuations=2):
        self.speech_service = speech_service
        self.mic = mic
        self.max_continuations = max_continuations
        self.executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="b2-transcription"
        )
        self.sequence = 0

    def shutdown(self, wait=False, cancel_futures=True):
        self.executor.shutdown(wait=wait, cancel_futures=cancel_futures)

    def transcribe(self, filename, model):
        return self.speech_service.transcribe(filename, model)

    def transcribe_with_continuations(self, filename, model, capture_utterance_fn):
        primary = self.executor.submit(self.transcribe, filename, model)
        continuations = []
        if self.mic:
            self.mic.start_capture()
        try:
            while not primary.done() and len(continuations) < self.max_continuations:
                self.sequence += 1
                follow_file = f"/tmp/droid-continuation-{os.getpid()}-{self.sequence}.wav"
                recording = capture_utterance_fn(
                    follow_file, wait_timeout=0.25, service_background=False
                )
                if recording:
                    continuations.append(recording)
        finally:
            if self.mic:
                self.mic.stop_capture()

        texts = [primary.result()]
        for recording in continuations:
            try:
                follow_text = self.transcribe(recording, model)
                print(f"Continuation transcription: {follow_text!r}")
                if not is_noise(follow_text):
                    texts.append(follow_text)
            finally:
                try:
                    os.unlink(recording)
                except OSError:
                    pass
        combined = " ".join(part.strip() for part in texts if part and part.strip())
        if len(texts) > 1:
            print(f"Combined {len(texts)} speech segments into one request.")
        return combined
