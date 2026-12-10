"""Configurable Ollama HTTP client for connectivity checks and local LLM inference."""

from dataclasses import dataclass, field
import json
import logging
import time
from typing import Any

import httpx

from app.core.config import Settings
from app.core.exceptions import ExternalServiceError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OllamaHealthResult:
    """Result of probing the configured Ollama server."""

    reachable: bool
    latency_ms: float | None
    configured_model: str
    configured_model_available: bool
    available_models: list[str] = field(default_factory=list)
    detail: str = ""


@dataclass(frozen=True)
class OllamaChatResult:
    """Structured inference response from Ollama /api/chat."""

    model_name: str
    content: str
    parsed_json: dict[str, Any]
    duration_ms: float


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON response or extract fenced JSON object cleanly."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("LLM output must be a JSON object.")
    return parsed


class OllamaClient:
    """Lightweight async-compatible Ollama REST client."""

    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.ollama_base_url
        self._default_model = settings.ollama_default_model
        self._timeout = settings.ollama_timeout_seconds

    @property
    def base_url(self) -> str:
        """Configured Ollama API base URL."""
        return self._base_url

    @property
    def default_model(self) -> str:
        """Configured default Ollama model identifier."""
        return self._default_model

    async def check_health(self, model_name: str | None = None) -> OllamaHealthResult:
        """Probe Ollama /api/tags to verify connectivity and inspect pulled models."""
        target_model = (model_name or self._default_model).strip()
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(base_url=self._base_url, timeout=10.0) as client:
                response = await client.get("/api/tags")
                response.raise_for_status()
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            payload = response.json()
            models = [
                str(item["name"])
                for item in payload.get("models", [])
                if isinstance(item, dict) and "name" in item
            ]
            model_available = any(
                name == target_model or name.startswith(f"{target_model}:")
                for name in models
            )
            detail = (
                f"Connected; model '{target_model}' ready"
                if model_available
                else f"Connected; model '{target_model}' not pulled yet"
            )
            return OllamaHealthResult(
                reachable=True,
                latency_ms=latency_ms,
                configured_model=target_model,
                configured_model_available=model_available,
                available_models=models,
                detail=detail,
            )
        except httpx.HTTPError as exc:
            logger.debug("Ollama health probe failed: %s", type(exc).__name__)
            return OllamaHealthResult(
                reachable=False,
                latency_ms=None,
                configured_model=target_model,
                configured_model_available=False,
                available_models=[],
                detail=f"Ollama unreachable ({type(exc).__name__})",
            )

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model_name: str | None = None,
    ) -> OllamaChatResult:
        """Invoke Ollama /api/chat expecting a JSON object response."""
        target_model = (model_name or self._default_model).strip()
        health = await self.check_health(model_name=target_model)
        if not health.reachable:
            raise ExternalServiceError(
                "ollama",
                f"Ollama service at {self._base_url} is unreachable.",
            )
        if not health.configured_model_available:
            raise ExternalServiceError(
                "ollama",
                f"Configured Ollama model '{target_model}' is not downloaded. Pull it with 'ollama pull {target_model}'.",
            )

        request_body = {
            "model": target_model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as client:
                response = await client.post("/api/chat", json=request_body)
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise ExternalServiceError(
                "ollama",
                f"Ollama inference timed out after {self._timeout}s using model '{target_model}'.",
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise ExternalServiceError(
                "ollama",
                f"Ollama returned HTTP {exc.response.status_code} for model '{target_model}'.",
            ) from exc
        except httpx.HTTPError as exc:
            raise ExternalServiceError(
                "ollama",
                f"Ollama communication failed ({type(exc).__name__}).",
            ) from exc

        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        payload = response.json()
        raw_content = str(payload.get("message", {}).get("content", "")).strip()
        if not raw_content:
            raise ExternalServiceError("ollama", "Ollama returned an empty response.")

        try:
            parsed = _extract_json_object(raw_content)
        except (json.JSONDecodeError, ValueError) as exc:
            raise ExternalServiceError(
                "ollama", f"Malformed JSON from LLM: {exc}"
            ) from exc

        return OllamaChatResult(
            model_name=target_model,
            content=raw_content,
            parsed_json=parsed,
            duration_ms=duration_ms,
        )
