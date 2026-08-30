"""Face and voice identity resolution and pending user interaction management."""

import threading
import time


class IdentityManager:
    """Manages cross-modal identity fusion (face + voice) and structured pending actions."""

    def __init__(self, face_max_age=15.0, voice_max_age=10.0, action_timeout=45.0):
        self.face_max_age = face_max_age
        self.voice_max_age = voice_max_age
        self.action_timeout = action_timeout
        self.pending_action = None
        self.action_lock = threading.Lock()
        self.enrolment_lock = threading.Lock()
        self.enrolment_active = False

    def set_pending_action(self, action_type, **payload):
        with self.action_lock:
            self.pending_action = {
                "type": action_type,
                "created": time.monotonic(),
                **payload
            }

    def take_pending_action(self):
        with self.action_lock:
            action = self.pending_action
            self.pending_action = None
        if not action:
            return None
        if time.monotonic() - action["created"] > self.action_timeout:
            return None
        return action

    def has_pending_action(self):
        with self.action_lock:
            action = self.pending_action
        return bool(
            action
            and time.monotonic() - action.get("created", 0) <= self.action_timeout
        )

    def resolve_identity(self, vision_state, vision_lock, voice_identity, voice_lock):
        with vision_lock:
            face_name = vision_state.get("identified_person")
            face_confidence = vision_state.get("identity_confidence")
            face_updated = vision_state.get("updated", 0)

        with voice_lock:
            speaker_name = voice_identity.get("name")
            speaker_confidence = voice_identity.get("confidence")
            speaker_updated = voice_identity.get("updated", 0)

        now = time.monotonic()

        if not face_name or not face_updated or now - face_updated > self.face_max_age:
            face_name, face_confidence = None, None

        if not speaker_name or not speaker_updated or now - speaker_updated > self.voice_max_age:
            speaker_name, speaker_confidence = None, None

        if face_name and speaker_name:
            if face_name.lower() != speaker_name.lower():
                print(
                    f"Identity conflict: face={face_name}, "
                    f"voice={speaker_name}. Treating as unknown."
                )
                return None, None
            return face_name, min(
                1.0,
                ((face_confidence or 0.5) + (speaker_confidence or 0.5)) / 2 + 0.15
            )

        if face_name:
            return face_name, face_confidence

        if speaker_name:
            return speaker_name, speaker_confidence

        return None, None

    def start_background_enrolment(self, name, enrol_face_fn):
        with self.enrolment_lock:
            if self.enrolment_active:
                return False
            self.enrolment_active = True

        def learn():
            try:
                result = enrol_face_fn(name)
                print(f"Background face learning: {result}")
            finally:
                with self.enrolment_lock:
                    self.enrolment_active = False

        threading.Thread(target=learn, daemon=True).start()
        return True
