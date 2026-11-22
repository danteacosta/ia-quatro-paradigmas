from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import time
from typing import Any, Protocol
import urllib.error
import urllib.request


class LLMProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class LLMResponse:
    raw_json: dict[str, Any]
    model: str
    execution_mode: str
    latency_ms: float
    prompt_version: str
    temperature: float | None = None
    seed: int | None = None


class LLMProvider(Protocol):
    execution_mode: str
    model_name: str

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        case_id: str,
        task: str,
    ) -> LLMResponse: ...


class FixtureLLMProvider:
    execution_mode = "fixture_replay_offline"

    def __init__(self, fixture_path: Path) -> None:
        raw = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.fixture_id: str = raw["fixture_id"]
        self.model_name: str = raw["simulated_model_label"]
        self._triage: dict[str, dict[str, Any]] = raw["triage_responses"]
        self._extraction: dict[str, dict[str, Any]] = raw["extraction_responses"]

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        case_id: str,
        task: str,
    ) -> LLMResponse:
        start = time.perf_counter()
        table = self._triage if task == "triage" else self._extraction
        if case_id not in table:
            raise LLMProviderError(
                f"Fixture offline '{self.fixture_id}' nao contem entrada para {task}:{case_id}"
            )
        payload = json.loads(json.dumps(table[case_id]))
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return LLMResponse(
            raw_json=payload,
            model=self.model_name,
            execution_mode=self.execution_mode,
            latency_ms=elapsed_ms,
            prompt_version=f"{task}-v1.0",
            temperature=0.0,
            seed=42,
        )


class OpenAICompatibleProvider:
    execution_mode = "live_llm"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
        temperature: float = 0.2,
        timeout_seconds: float = 20.0,
        seed: int | None = 42,
    ) -> None:
        if not api_key.strip():
            raise LLMProviderError("LLM_API_KEY ausente para execucao em modo live.")
        normalized_url = base_url.rstrip("/")
        if not normalized_url.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            raise LLMProviderError(
                "LLM_BASE_URL deve usar https:// (ou http://localhost para servidor local)."
            )
        self._api_key = api_key
        self._endpoint = f"{normalized_url}/chat/completions"
        self.model_name = model
        self._temperature = temperature
        self._timeout_seconds = timeout_seconds
        self._seed = seed

    @classmethod
    def from_env(cls) -> OpenAICompatibleProvider:
        api_key = os.getenv("LLM_API_KEY", "") or os.getenv("OPENAI_API_KEY", "")
        base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
        model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        temperature = float(os.getenv("LLM_TEMPERATURE", "0.2"))
        timeout_seconds = float(os.getenv("LLM_TIMEOUT_SECONDS", "20"))
        seed_raw = os.getenv("LLM_SEED", "42").strip()
        seed = int(seed_raw) if seed_raw else None
        return cls(
            api_key=api_key,
            base_url=base_url,
            model=model,
            temperature=temperature,
            timeout_seconds=timeout_seconds,
            seed=seed,
        )

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        case_id: str,
        task: str,
    ) -> LLMResponse:
        body: dict[str, Any] = {
            "model": self.model_name,
            "temperature": self._temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if self._seed is not None:
            body["seed"] = self._seed

        req = urllib.request.Request(
            self._endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self._timeout_seconds) as resp:
                raw_text = resp.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LLMProviderError(f"Falha na chamada ao provedor LLM ({type(exc).__name__})") from exc

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        try:
            envelope = json.loads(raw_text)
            content = envelope["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            if not isinstance(parsed, dict):
                raise ValueError("Conteudo JSON do LLM nao e um objeto")
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMProviderError("Resposta do LLM invalida ou fora do esquema JSON") from exc

        return LLMResponse(
            raw_json=parsed,
            model=self.model_name,
            execution_mode=self.execution_mode,
            latency_ms=elapsed_ms,
            prompt_version=f"{task}-v1.0",
            temperature=self._temperature,
            seed=self._seed,
        )
