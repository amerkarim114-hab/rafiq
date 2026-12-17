"""Settings and provider resolution.

The app speaks the OpenAI chat-completions protocol, so every provider below
works through the same client. Nothing here is required: with no environment
variables at all the app falls back to a keyless public endpoint.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    name: str
    endpoint: str          # full chat-completions URL
    key_env: str           # environment variable holding the key ("" = none)
    default_model: str
    label: str             # what the UI shows
    key_optional: bool = False  # works without a key, faster with one


PROVIDERS: dict[str, Provider] = {
    "groq": Provider(
        name="groq",
        endpoint="https://api.groq.com/openai/v1/chat/completions",
        key_env="GROQ_API_KEY",
        default_model="llama-3.3-70b-versatile",
        label="Groq",
    ),
    "openrouter": Provider(
        name="openrouter",
        endpoint="https://openrouter.ai/api/v1/chat/completions",
        key_env="OPENROUTER_API_KEY",
        default_model="meta-llama/llama-3.3-70b-instruct",
        label="OpenRouter",
    ),
    "huggingface": Provider(
        name="huggingface",
        endpoint="https://router.huggingface.co/v1/chat/completions",
        key_env="HF_TOKEN",
        default_model="Qwen/Qwen2.5-7B-Instruct",
        label="Hugging Face",
    ),
    "openai": Provider(
        name="openai",
        endpoint="https://api.openai.com/v1/chat/completions",
        key_env="OPENAI_API_KEY",
        default_model="gpt-4o-mini",
        label="OpenAI",
    ),
    "pollinations": Provider(
        name="pollinations",
        endpoint="https://text.pollinations.ai/openai",
        key_env="POLLINATIONS_API_KEY",
        default_model="openai-fast",
        label="Pollinations",
        key_optional=True,
    ),
}

# Order matters: the first provider with a key wins.
PRIORITY = ("groq", "openrouter", "huggingface", "openai", "pollinations")


@dataclass(frozen=True)
class Settings:
    provider: Provider
    model: str
    temperature: float
    max_tokens: int
    timeout: int
    timezone: str
    app_name: str = "Rafiq"

    @property
    def api_key(self) -> str:
        return os.environ.get(self.provider.key_env, "").strip() if self.provider.key_env else ""


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def resolve_provider() -> Provider:
    """Explicit RAFIQ_PROVIDER wins, then the first provider with a key."""
    forced = os.environ.get("RAFIQ_PROVIDER", "").strip().lower()
    if forced in PROVIDERS:
        return PROVIDERS[forced]
    for name in PRIORITY:
        provider = PROVIDERS[name]
        if provider.key_optional or not provider.key_env or os.environ.get(provider.key_env, "").strip():
            return provider
    return PROVIDERS["pollinations"]


def load_settings() -> Settings:
    provider = resolve_provider()
    return Settings(
        provider=provider,
        model=os.environ.get("RAFIQ_MODEL", "").strip() or provider.default_model,
        temperature=_env_float("RAFIQ_TEMPERATURE", 0.8),
        max_tokens=_env_int("RAFIQ_MAX_TOKENS", 1200),
        timeout=_env_int("RAFIQ_TIMEOUT", 90),
        timezone=os.environ.get("RAFIQ_TIMEZONE", "").strip() or "Africa/Cairo",
    )
