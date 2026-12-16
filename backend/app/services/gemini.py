"""Shared Gemini configuration for chat, extraction, and the connection check."""

import os

from google import genai
from google.genai import errors, types


GEMINI_FAILURES = {
    429: "Gemini’s request limit was reached. Please wait and try again.",
    503: "Gemini is temporarily unavailable. Please try again shortly.",
    504: "Gemini took too long to respond. Please try again.",
}


def gemini_api_key() -> str:
    return os.environ.get("GEMINI_API_KEY", "").strip()


def gemini_model() -> str:
    # Previous trial defaults are kept for easy rollback.
    return os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")
    # return os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
    # return os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")


def gemini_generation_config(**options) -> types.GenerateContentConfig:
    model = gemini_model()
    if model == "gemini-3.5-flash-lite":
        thinking_level = types.ThinkingLevel.MEDIUM if options.get("tools") else types.ThinkingLevel.MINIMAL
        return types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level=thinking_level),
            **options,
        )
    if model == "gemini-3.8-flash":
        return types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
            **options,
        )
    options.setdefault("temperature", 0)
    return types.GenerateContentConfig(**options)


def gemini_failure(error: Exception) -> tuple[int, str] | None:
    if isinstance(error, errors.APIError) and error.code in GEMINI_FAILURES:
        return error.code, GEMINI_FAILURES[error.code]
    return None


def gemini_client(api_key: str, *, timeout_ms: int) -> genai.Client:
    retry = types.HttpRetryOptions(attempts=1)
    if gemini_model() == "gemini-3.8-flash":
        timeout_ms = max(timeout_ms, 30_000)
        retry = types.HttpRetryOptions(attempts=2, initial_delay=1.0, jitter=0.5, http_status_codes=[503, 504])
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=timeout_ms, retry_options=retry),
    )
