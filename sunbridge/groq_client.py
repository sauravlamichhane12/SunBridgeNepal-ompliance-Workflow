from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import requests


class GroqError(RuntimeError):
    pass


@dataclass
class GroqClient:
    api_key: str | None = None
    model: str | None = None
    base_url: str = "https://api.groq.com/openai/v1"
    timeout: int = 90

    def __post_init__(self) -> None:
        _load_local_env()
        if self.api_key is None:
            self.api_key = os.getenv("GROQ_API_KEY")
        if self.model is None:
            self.model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 1200,
        response_format: dict | None = None,
        tools: list[dict] | None = None,
        tool_choice: str | dict | None = None,
        service_tier: str | None = None,
    ) -> str:
        if not self.api_key:
            raise GroqError("GROQ_API_KEY is not set.")

        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format is not None:
            payload["response_format"] = response_format
        if tools is not None:
            payload["tools"] = tools
        if tool_choice is not None:
            payload["tool_choice"] = tool_choice
        if service_tier is not None:
            payload["service_tier"] = service_tier
        response = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self.timeout,
        )
        if response.status_code >= 400:
            raise GroqError(f"Groq request failed ({response.status_code}): {response.text[:500]}")

        data = response.json()
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise GroqError(f"Unexpected Groq response shape: {data!r}") from exc


def _load_local_env() -> None:
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        value = value.strip().strip('"').strip("'")
        os.environ[key] = value
