"""Access log and AI-powered key prediction."""

from __future__ import annotations

import json
import os
import re
import time
from collections import deque


class AccessLogger:
    """Logs key accesses with timestamps for pattern analysis."""

    def __init__(self, max_entries: int = 500) -> None:
        self._log: deque[tuple[float, str, str]] = deque(maxlen=max_entries)

    def log(self, key: str, command: str) -> None:
        """Append (timestamp, key, command) tuple."""
        self._log.append((time.monotonic(), key, command))

    def get_recent(self, n: int = 500) -> list[dict]:
        """Return last n entries as list of dicts."""
        now = time.monotonic()
        entries = list(self._log)[-n:]
        return [
            {"timestamp": now - ts, "key": key, "command": cmd}
            for ts, key, cmd in entries
        ]


class AIPredictor:
    """Sends access logs to AI API to predict hot keys."""

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("VERTEX_AI_KEY") or os.environ.get("ANTHROPIC_API_KEY")
        self.project_id = os.environ.get("GCP_PROJECT_ID", "")
        self._use_vertex = bool(os.environ.get("VERTEX_AI_KEY") or os.environ.get("GCP_PROJECT_ID"))

    def predict(self, access_log: list[dict]) -> list[str]:
        """Send access log to AI, return list of predicted hot keys."""
        if not access_log:
            return []
        if not self.api_key and not self._use_vertex:
            return []

        # Format access log as readable string
        log_str = "\n".join(
            f"{e['timestamp']:.1f}s ago: {e['command']} {e['key']}"
            for e in access_log[-100:]
        )

        prompt = (
            "You are a cache optimization system. "
            "Given this access log, predict which keys will be requested next. "
            "Return ONLY a JSON array of key names. Max 20 keys.\n\n"
            + log_str
        )

        try:
            response = self._call_api(prompt)
            return self._parse_response(response)
        except Exception:
            return []

    def _call_api(self, prompt: str) -> str:
        """Call AI API (Vertex AI or Anthropic)."""
        if self._use_vertex:
            return self._call_vertex(prompt)
        return self._call_anthropic(prompt)

    def _call_vertex(self, prompt: str) -> str:
        """Call Vertex AI Gemini API."""
        import vertexai
        from vertexai.generative_models import GenerativeModel

        vertexai.init(project=self.project_id, location="us-central1")
        model = GenerativeModel("gemini-1.5-flash")
        response = model.generate_content(prompt)
        return response.text

    def _call_anthropic(self, prompt: str) -> str:
        """Call Anthropic Claude API."""
        import anthropic

        client = anthropic.Anthropic(api_key=self.api_key)
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=256,
            messages=[{"role": "user", "content": prompt}],
        )
        return msg.content[0].text

    def _parse_response(self, response: str) -> list[str]:
        """Parse JSON array from AI response."""
        match = re.search(r"\[.*?\]", response, re.DOTALL)
        if not match:
            return []
        try:
            result = json.loads(match.group())
            return [str(k) for k in result if isinstance(k, (str, int, float))][:20]
        except json.JSONDecodeError:
            return []
