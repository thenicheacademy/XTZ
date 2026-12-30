"""OpenAI-compatible chat and embeddings, including local Ollama."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

DEFAULT_OPENAI_BASE = "https://api.openai.com/v1"
DEFAULT_OLLAMA_BASE = "http://127.0.0.1:11434/v1"


@dataclass
class ModelConfig:
    provider: str
    base_url: str
    api_key: str
    chat_model: str
    embedding_model: str

    @property
    def enabled(self) -> bool:
        return bool(self.chat_model and self.base_url)

    @property
    def embeddings_enabled(self) -> bool:
        return bool(self.embedding_model and self.base_url)


class ModelError(RuntimeError):
    pass


def normalize_base_url(provider: str, base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        url = DEFAULT_OLLAMA_BASE if provider == "ollama" else DEFAULT_OPENAI_BASE
    if provider == "ollama" and not url.endswith("/v1"):
        url = url + "/v1"
    return url


def _headers(config: ModelConfig) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    elif config.provider == "ollama":
        headers["Authorization"] = "Bearer ollama"
    return headers


def chat_complete(
    config: ModelConfig,
    messages: list[dict[str, str]],
    *,
    timeout: float = 45.0,
    temperature: float = 0.1,
) -> str:
    if not config.enabled:
        raise ModelError("No chat model is configured.")
    payload = {
        "model": config.chat_model,
        "messages": messages,
        "temperature": temperature,
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                f"{config.base_url}/chat/completions",
                headers=_headers(config),
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise ModelError("Could not reach the model API.") from exc
    if response.status_code >= 400:
        raise ModelError(f"Model API returned HTTP {response.status_code}.")
    data = response.json()
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ModelError("Model API returned an unexpected response.") from exc
    if not isinstance(content, str) or not content.strip():
        raise ModelError("The model returned an empty answer.")
    return content.strip()


def embed_texts(config: ModelConfig, texts: list[str], *, timeout: float = 45.0) -> list[list[float]]:
    if not config.embeddings_enabled:
        raise ModelError("No embedding model is configured.")
    if not texts:
        return []
    payload: dict[str, Any] = {"model": config.embedding_model, "input": texts}
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                f"{config.base_url}/embeddings",
                headers=_headers(config),
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise ModelError("Could not reach the embeddings API.") from exc
    if response.status_code >= 400:
        raise ModelError(f"Embeddings API returned HTTP {response.status_code}.")
    data = response.json()
    try:
        items = sorted(data["data"], key=lambda item: item.get("index", 0))
        vectors = [list(map(float, item["embedding"])) for item in items]
    except (KeyError, TypeError, ValueError) as exc:
        raise ModelError("Embeddings API returned an unexpected response.") from exc
    if len(vectors) != len(texts):
        raise ModelError("Embeddings API returned the wrong number of vectors.")
    return vectors


def ping(config: ModelConfig) -> str:
    if not config.enabled:
        raise ModelError("Set a chat model before testing the connection.")
    answer = chat_complete(
        config,
        [
            {"role": "system", "content": "Reply with the single word pong."},
            {"role": "user", "content": "ping"},
        ],
        timeout=20.0,
        temperature=0,
    )
    return answer
