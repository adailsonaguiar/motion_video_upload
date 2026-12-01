"""Estado persistente (JSON atômico) para deduplicação de eventos."""

import json
import os
import tempfile


class State:
    """Guarda os IDs de eventos já enviados, em disco, de forma atômica."""

    def __init__(self, path: str):
        self.path = path
        self._sent: dict[str, float] = {}
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._sent = data.get("sent", {})
        except (json.JSONDecodeError, OSError):
            # Estado corrompido: recomeça vazio em vez de travar.
            self._sent = {}

    def contains(self, event_id: str) -> bool:
        return event_id in self._sent

    def mark_sent(self, event_id: str, ts: float) -> None:
        self._sent[event_id] = ts
        self._save()

    def _save(self) -> None:
        data = {"sent": self._sent}
        dirname = os.path.dirname(self.path) or "."
        os.makedirs(dirname, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=dirname, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)  # gravação atômica
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
