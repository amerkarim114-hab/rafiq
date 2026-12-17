"""OpenAI-compatible chat client with retries and a fallback provider.

Everything here speaks the same protocol, so the app is not tied to one
vendor: set a key for Groq, OpenRouter, Hugging Face or OpenAI and the same
code path uses it. With no key at all it uses a public keyless endpoint.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Iterable, Iterator

import requests

from .config import PRIORITY, PROVIDERS, Provider, Settings


class ProviderError(RuntimeError):
    """The model could not be reached, after retries and fallbacks."""


class _Retryable(Exception):
    pass


class RateLimited(ProviderError):
    """The provider asked us to slow down. Carries how long it wants."""

    def __init__(self, message: str, retry_after: int = 45) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _wait_seconds(response) -> int:
    """How long a 402/429 wants us to wait, from the header or the body."""
    header = response.headers.get("Retry-After", "")
    if header.strip().isdigit():
        return int(header.strip())
    try:
        body = response.json()
    except Exception:  # noqa: BLE001 - a body that is not JSON just means "unknown"
        body = {}
    for key in ("retry_after", "retryAfter"):
        value = body.get(key) if isinstance(body, dict) else None
        if isinstance(value, (int, float)):
            return int(value)
    error = body.get("error") if isinstance(body, dict) else None
    text = json.dumps(error or body) if error or body else ""
    found = re.search(r"every (\d+) seconds", text)
    if found:
        return int(found.group(1))
    return 45


RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


class ChatClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.session = requests.Session()
        self.last_used: str = settings.provider.label

    # Free Groq accounts get a small daily quota per model, so a provider is
    # tried with each of its models before we give up on it.
    EXTRA_MODELS: dict[str, tuple[str, ...]] = {
        "groq": ("qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"),
    }

    def _candidates(self) -> list[tuple[Provider, str]]:
        """(provider, model) pairs: the configured one first, then fallbacks."""
        providers = [self.settings.provider]
        for name in PRIORITY:
            provider = PROVIDERS[name]
            if provider.name == self.settings.provider.name:
                continue
            if provider.key_env and not provider.key_optional and not self._key(provider):
                continue
            providers.append(provider)
        pairs: list[tuple[Provider, str]] = []
        for provider in providers:
            first = self._model(provider)
            pairs.append((provider, first))
            for model in self.EXTRA_MODELS.get(provider.name, ()):
                if model != first:
                    pairs.append((provider, model))
        return pairs

    @staticmethod
    def _key(provider: Provider) -> str:
        return os.environ.get(provider.key_env, "").strip() if provider.key_env else ""

    def _headers(self, provider: Provider) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        key = self._key(provider)
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def _model(self, provider: Provider) -> str:
        if provider.name == self.settings.provider.name:
            return self.settings.model
        return provider.default_model

    def _label(self, provider: Provider, model: str) -> str:
        return f"{provider.label} ({model})"

    def _body(self, provider: Provider, model: str, messages: list[dict], stream: bool,
              temperature: float | None, max_tokens: int | None) -> dict:
        body = {
            "model": model,
            "messages": messages,
            "temperature": self.settings.temperature if temperature is None else temperature,
            "max_tokens": self.settings.max_tokens if max_tokens is None else max_tokens,
            "stream": stream,
        }
        if provider.name == "pollinations":
            body["private"] = True
            body["referrer"] = "rafiq-chat"
        return body

    def stream(self, messages: list[dict], temperature: float | None = None,
               max_tokens: int | None = None) -> Iterator[str]:
        """Yield text deltas. Raises ProviderError only when every route failed."""
        errors: list[str] = []
        limited: RateLimited | None = None
        for provider, model in self._candidates():
            for attempt in range(2):
                try:
                    produced = False
                    for delta in self._stream_once(provider, model, messages, temperature, max_tokens):
                        produced = True
                        yield delta
                    if produced:
                        self.last_used = self._label(provider, model)
                        return
                    errors.append(f"{provider.name}/{model}: empty response")
                    break
                except RateLimited as exc:
                    # A per-model quota: try the next model instead of giving up.
                    errors.append(f"{provider.name}/{model}: {exc}")
                    limited = exc
                    break
                except _Retryable as exc:
                    errors.append(f"{provider.name}/{model}: {exc}")
                    time.sleep(min(2 ** attempt, 6))
                    continue
                except Exception as exc:  # noqa: BLE001 - try the next model or provider
                    errors.append(f"{provider.name}/{model}: {exc}")
                    break
        if limited is not None:
            raise limited
        raise ProviderError("; ".join(errors) or "no provider available")

    def complete(self, messages: list[dict], temperature: float | None = None,
                 max_tokens: int | None = None) -> str:
        """Non-streaming completion, used for internal summaries."""
        limited: RateLimited | None = None
        for provider, model in self._candidates():
            try:
                response = self.session.post(
                    provider.endpoint,
                    headers=self._headers(provider),
                    json=self._body(provider, model, messages, False, temperature, max_tokens),
                    timeout=(10, self.settings.timeout),
                )
                if response.status_code in (402, 429):
                    raise RateLimited(f"rate limited (HTTP {response.status_code})",
                                      _wait_seconds(response))
                if response.status_code in RETRY_STATUS:
                    raise _Retryable(f"HTTP {response.status_code}")
                response.raise_for_status()
                data = response.json()
                return (data["choices"][0]["message"]["content"] or "").strip()
            except RateLimited as exc:
                limited = exc
                continue
            except Exception:  # noqa: BLE001 - try the next model or provider
                continue
        if limited is not None:
            raise limited
        return ""

    def _stream_once(self, provider: Provider, model: str, messages: list[dict],
                     temperature: float | None, max_tokens: int | None) -> Iterator[str]:
        response = self.session.post(
            provider.endpoint,
            headers=self._headers(provider),
            json=self._body(provider, model, messages, True, temperature, max_tokens),
            stream=True,
            timeout=(10, self.settings.timeout),
        )
        if response.status_code in (402, 429):
            raise RateLimited(f"rate limited (HTTP {response.status_code})",
                              _wait_seconds(response))
        if response.status_code in RETRY_STATUS:
            raise _Retryable(f"HTTP {response.status_code}")
        response.raise_for_status()
        # The provider streams UTF-8 but often omits the charset in the
        # Content-Type header, so requests falls back to ISO-8859-1 and every
        # Arabic letter comes out as mojibake. Pin the encoding.
        response.encoding = "utf-8"
        for raw in response.iter_lines(decode_unicode=True):
            if not raw:
                continue
            line = raw.strip()
            if line.startswith("data:"):
                line = line[5:].strip()
            if line == "[DONE]":
                return
            if not line:
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError:
                continue
            choices = chunk.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            text = delta.get("content")
            if text:
                yield text


def join_deltas(deltas: Iterable[str]) -> str:
    return "".join(deltas)
