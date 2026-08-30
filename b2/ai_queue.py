"""Persistent offline AI request queue and background retry delivery."""

import collections
import json
import threading
import time
from pathlib import Path


class PendingAIQueue:
    """Manages pending AI queries during temporary model-server outages."""

    def __init__(self, storage_path, retry_delay=60, default_timeout=30):
        self.storage_path = Path(storage_path)
        self.retry_delay = retry_delay
        self.default_timeout = default_timeout
        self.lock = threading.Lock()
        self.event = threading.Event()
        self.requests = collections.deque()
        self.replies = collections.deque()
        self.load()

    def load(self):
        with self.lock:
            self.requests.clear()
            if self.storage_path.is_file():
                try:
                    data = json.loads(self.storage_path.read_text(encoding="utf-8"))
                    if isinstance(data, list):
                        self.requests.extend(data)
                except (json.JSONDecodeError, OSError) as error:
                    print(f"Warning: could not read pending AI queue: {error}")
            if self.requests:
                self.event.set()

    def save(self):
        with self.lock:
            payload = list(self.requests)
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.storage_path.with_suffix(".tmp")
            temporary.write_text(json.dumps(payload) + "\n", encoding="utf-8")
            temporary.replace(self.storage_path)
        except OSError as error:
            print(f"Could not persist pending AI questions: {error}")

    def enqueue(self, text, allow_actions=False, timestamp_fn=None):
        now_str = timestamp_fn() if timestamp_fn else time.strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.lock:
            if self.requests and self.requests[-1].get("text") == text:
                return
            self.requests.append({
                "text": text,
                "created_at": now_str,
                "retry_not_before": time.time() + self.retry_delay,
                "allow_actions": bool(allow_actions),
            })
        self.save()
        self.event.set()

    def snapshot_status(self):
        with self.lock:
            return {
                "pending_ai_questions": len(self.requests),
                "queued_replies": len(self.replies),
            }

    def deliver_reply(self, execute_fn, speak_fn):
        with self.lock:
            item = self.replies.popleft() if self.replies else None
        if item is None:
            return False
        answer, _ = execute_fn(item["answer"], allow_actions=item.get("allow_actions", False))
        if not answer:
            return False
        print(f"B2 delayed answer to '{item['question']}': {answer}")
        speak_fn(answer)
        return True

    def worker_loop(self, ask_b2_fn, foreground_event, interaction_lock, shutdown_event=None):
        while shutdown_event is None or not shutdown_event.is_set():
            self.event.wait(timeout=15)
            self.event.clear()
            with self.lock:
                request = self.requests[0] if self.requests else None
            if request is None:
                continue
            if "retry_not_before" not in request:
                request["retry_not_before"] = time.time() + 15
                self.save()
            retry_not_before = float(request["retry_not_before"])
            if (foreground_event and foreground_event.is_set()) or time.time() < retry_not_before:
                self.event.wait(timeout=5)
                self.event.set()
                continue
            if interaction_lock and not interaction_lock.acquire(blocking=False):
                self.event.wait(timeout=5)
                self.event.set()
                continue
            try:
                if foreground_event and foreground_event.is_set():
                    self.event.set()
                    continue
                answer = ask_b2_fn(request["text"], request_kind="background-retry", timeout=self.default_timeout)
            except Exception as error:
                print(f"Pending AI question still waiting: {error}")
                request["retry_not_before"] = time.time() + self.retry_delay
                self.save()
                self.event.wait(timeout=15)
                self.event.set()
                continue
            finally:
                if interaction_lock:
                    interaction_lock.release()
            with self.lock:
                if self.requests and self.requests[0] == request:
                    self.requests.popleft()
                self.replies.append({
                    "question": request["text"],
                    "answer": answer,
                    "allow_actions": request.get("allow_actions", False),
                })
                has_more = bool(self.requests)
            self.save()
            if has_more:
                self.event.set()
