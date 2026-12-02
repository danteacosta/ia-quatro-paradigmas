from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

LOOPBACK_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})
CODEX_DISABLED_FEATURES: tuple[str, ...] = (
    "shell_tool",
    "unified_exec",
    "apps",
    "plugins",
    "browser_use",
    "computer_use",
    "code_mode_host",
    "multi_agent",
    "hooks",
    "goals",
    "view_image",
    "sleep_tool",
)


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
    effective_system_prompt: str = ""
    effective_user_prompt: str = ""
    token_usage: dict[str, int] = field(default_factory=dict)
    reproducibility_note: str = ""
    requested_model: str | None = None
    observed_model: str | None = None
    model_source: str = ""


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


def validate_base_url(base_url: str) -> str:
    normalized = base_url.strip().rstrip("/")
    parsed = urllib.parse.urlsplit(normalized)

    if parsed.scheme not in {"http", "https"}:
        raise LLMProviderError("LLM_BASE_URL deve usar esquema https:// (ou http:// em loopback).")
    if parsed.username is not None or parsed.password is not None:
        raise LLMProviderError("LLM_BASE_URL nao pode conter credenciais (userinfo) na URL.")

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise LLMProviderError("LLM_BASE_URL deve especificar um host valido.")

    try:
        _ = parsed.port
    except ValueError as exc:
        raise LLMProviderError("LLM_BASE_URL contem porta invalida.") from exc

    if parsed.scheme == "http" and hostname not in LOOPBACK_HOSTS:
        raise LLMProviderError(
            "LLM_BASE_URL com http:// e permitido apenas para host loopback exato "
            "(localhost, 127.0.0.1 ou ::1); use https:// para hosts remotos."
        )

    return normalized


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        raise LLMProviderError(
            f"Redirect HTTP ({code}) bloqueado em chamada autenticada ao provedor LLM."
        )


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise TypeError("Conteudo JSON do LLM nao e um objeto")
    return parsed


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
            effective_system_prompt=system_prompt,
            effective_user_prompt=user_prompt,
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
        normalized_url = validate_base_url(base_url)
        self._api_key = api_key
        self._endpoint = f"{normalized_url}/chat/completions"
        self.model_name = model
        self._temperature = temperature
        self._timeout_seconds = timeout_seconds
        self._seed = seed
        self._opener = urllib.request.build_opener(NoRedirectHandler())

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
            with self._opener.open(req, timeout=self._timeout_seconds) as resp:
                raw_text = resp.read().decode("utf-8")
        except LLMProviderError:
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LLMProviderError(f"Falha na chamada ao provedor LLM ({type(exc).__name__})") from exc

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        try:
            envelope = json.loads(raw_text)
            content = envelope["choices"][0]["message"]["content"]
            parsed = _extract_json_object(str(content))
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
            effective_system_prompt=system_prompt,
            effective_user_prompt=user_prompt,
        )


SubprocessRunner = Callable[..., subprocess.CompletedProcess[str]]


def _parse_codex_jsonl_events(stdout_text: str) -> tuple[str | None, dict[str, int], str | None]:
    resolved_model: str | None = None
    token_usage: dict[str, int] = {}
    last_agent_message: str | None = None

    for line in stdout_text.splitlines():
        stripped = line.strip()
        if not stripped or not stripped.startswith("{"):
            continue
        try:
            event = json.loads(stripped)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue

        for candidate in (
            event.get("model"),
            (event.get("session") or {}).get("model")
            if isinstance(event.get("session"), dict)
            else None,
            (event.get("response") or {}).get("model")
            if isinstance(event.get("response"), dict)
            else None,
            (event.get("turn") or {}).get("model") if isinstance(event.get("turn"), dict) else None,
        ):
            if isinstance(candidate, str) and candidate.strip():
                resolved_model = candidate.strip()

        usage = event.get("usage")
        if isinstance(usage, dict):
            for key in ("input_tokens", "cached_input_tokens", "output_tokens", "total_tokens"):
                val = usage.get(key)
                if isinstance(val, int) and not isinstance(val, bool):
                    token_usage[key] = val

        item = event.get("item")
        if isinstance(item, dict) and item.get("type") == "agent_message":
            text = item.get("text")
            if isinstance(text, str) and text.strip():
                last_agent_message = text

    return resolved_model, token_usage, last_agent_message


class CodexCLIProvider:
    execution_mode = "live_llm_codex_cli"

    def __init__(
        self,
        *,
        model: str | None = None,
        timeout_seconds: float = 60.0,
        codex_bin: str = "codex",
        runner: SubprocessRunner | None = None,
    ) -> None:
        self._model = model.strip() if model and model.strip() else None
        self.model_name = self._model or "codex-cli-default"
        self._timeout_seconds = timeout_seconds
        self._codex_bin = codex_bin
        self._runner: SubprocessRunner = runner or subprocess.run

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        case_id: str,
        task: str,
    ) -> LLMResponse:
        combined_prompt = (
            f"SYSTEM INSTRUCTIONS:\n{system_prompt}\n\n"
            f"USER INPUT:\n{user_prompt}\n\n"
            "Return ONLY a single valid JSON object without markdown fences or extra prose."
        )
        start = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="ia-codex-cli-") as tmpdir:
            tmp_path = Path(tmpdir)
            empty_cwd = tmp_path / "empty_cwd"
            empty_cwd.mkdir()
            out_file = tmp_path / "last_message.json"

            cmd = [
                self._codex_bin,
                "exec",
                "--ephemeral",
                "--ignore-user-config",
                "--skip-git-repo-check",
                "-s",
                "read-only",
                "-C",
                str(empty_cwd),
                "-c",
                'web_search="disabled"',
                "--json",
                "--output-last-message",
                str(out_file),
            ]
            for feature in CODEX_DISABLED_FEATURES:
                cmd.extend(["--disable", feature])
            if self._model:
                cmd.extend(["-m", self._model])
            cmd.append("-")

            try:
                proc = self._runner(
                    cmd,
                    input=combined_prompt,
                    cwd=str(empty_cwd),
                    capture_output=True,
                    text=True,
                    timeout=self._timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise LLMProviderError(
                    f"Timeout ({self._timeout_seconds}s) ao executar Codex CLI para {case_id}:{task}."
                ) from exc
            except OSError as exc:
                raise LLMProviderError(
                    f"Falha ao invocar binario Codex CLI ({type(exc).__name__})."
                ) from exc

            elapsed_ms = (time.perf_counter() - start) * 1000.0
            if proc.returncode != 0:
                raise LLMProviderError(
                    f"Codex CLI retornou codigo {proc.returncode} para {case_id}:{task}."
                )

            resolved_model, token_usage, fallback_msg = _parse_codex_jsonl_events(proc.stdout)
            final_message = (
                out_file.read_text(encoding="utf-8")
                if out_file.exists() and out_file.read_text(encoding="utf-8").strip()
                else (fallback_msg or "")
            )
            if not final_message.strip():
                raise LLMProviderError(
                    f"Codex CLI nao retornou mensagem final para {case_id}:{task}."
                )

            try:
                parsed = _extract_json_object(final_message)
            except (ValueError, TypeError) as exc:
                raise LLMProviderError(
                    f"Saida final do Codex CLI nao e JSON valido para {case_id}:{task}."
                ) from exc

        if resolved_model:
            effective_model = resolved_model
            model_source = "observed_from_jsonl_event"
        elif self._model:
            effective_model = f"{self._model} (solicitado; nao reportado nos eventos JSONL)"
            model_source = "requested_cli_fallback_unobserved"
        else:
            effective_model = "codex-cli-default (nao reportado nos eventos JSONL)"
            model_source = "default_cli_unobserved"

        return LLMResponse(
            raw_json=parsed,
            model=effective_model,
            execution_mode=self.execution_mode,
            latency_ms=elapsed_ms,
            prompt_version=f"{task}-v1.0",
            temperature=None,
            seed=None,
            effective_system_prompt=system_prompt,
            effective_user_prompt=user_prompt,
            token_usage=token_usage,
            reproducibility_note=(
                "Execucao via Codex CLI autenticado por assinatura (sem controle de seed ou "
                "temperatura); sujeita a variabilidade estocastica entre repeticoes e a "
                "atualizacoes do modelo resolvido pelo servico."
            ),
            requested_model=self._model,
            observed_model=resolved_model,
            model_source=model_source,
        )


def _extract_claude_model_usage(
    envelope: dict[str, Any],
) -> tuple[str | None, str, str]:
    model_usage = envelope.get("modelUsage")
    observed_models: list[str] = []
    if isinstance(model_usage, dict):
        for key, info in model_usage.items():
            canonical = (
                info.get("canonicalModel")
                if isinstance(info, dict) and isinstance(info.get("canonicalModel"), str)
                else None
            )
            name = (canonical or str(key)).strip()
            if name and name not in observed_models:
                observed_models.append(name)

    observed_models.sort()
    if len(observed_models) == 1:
        return observed_models[0], observed_models[0], "observed_from_claude_model_usage"
    if len(observed_models) > 1:
        joined = ", ".join(observed_models)
        return (
            joined,
            f"multiplos_modelos_observados ({joined})",
            "observed_multiple_from_claude_model_usage",
        )
    return None, "claude-cli-default (nao reportado em modelUsage)", "claude_model_usage_missing"


class ClaudeCLIProvider:
    execution_mode = "live_llm_claude_cli"

    def __init__(
        self,
        *,
        timeout_seconds: float = 60.0,
        claude_bin: str = "claude",
        runner: SubprocessRunner | None = None,
    ) -> None:
        self.model_name = "claude-cli-auto"
        self._timeout_seconds = timeout_seconds
        self._claude_bin = claude_bin
        self._runner: SubprocessRunner = runner or subprocess.run

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        case_id: str,
        task: str,
    ) -> LLMResponse:
        task_input = (
            f"{user_prompt}\n\n"
            "Return ONLY a single valid JSON object without markdown fences or extra prose."
        )
        start = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="ia-claude-cli-") as tmpdir:
            empty_cwd = Path(tmpdir) / "empty_cwd"
            empty_cwd.mkdir()

            cmd = [
                self._claude_bin,
                "--safe-mode",
                "-p",
                "--tools",
                "",
                "--strict-mcp-config",
                "--mcp-config",
                '{"mcpServers":{}}',
                "--no-session-persistence",
                "--output-format",
                "json",
                "--system-prompt",
                system_prompt,
            ]

            try:
                proc = self._runner(
                    cmd,
                    input=task_input,
                    cwd=str(empty_cwd),
                    capture_output=True,
                    text=True,
                    timeout=self._timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise LLMProviderError(
                    f"Timeout ({self._timeout_seconds}s) ao executar Claude CLI para {case_id}:{task}."
                ) from exc
            except OSError as exc:
                raise LLMProviderError(
                    f"Falha ao invocar binario Claude CLI ({type(exc).__name__})."
                ) from exc

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        if proc.returncode != 0:
            raise LLMProviderError(
                f"Claude CLI retornou codigo {proc.returncode} para {case_id}:{task}."
            )

        try:
            envelope = json.loads(proc.stdout)
        except ValueError as exc:
            raise LLMProviderError(
                f"Envelope JSON invalido retornado pelo Claude CLI para {case_id}:{task}."
            ) from exc

        if not isinstance(envelope, dict):
            raise LLMProviderError(
                f"Envelope do Claude CLI nao e um objeto JSON para {case_id}:{task}."
            )
        if envelope.get("is_error") is True or envelope.get("subtype") not in {None, "success"}:
            raise LLMProviderError(
                f"Claude CLI sinalizou erro na resposta para {case_id}:{task}."
            )

        result_text = envelope.get("result")
        if not isinstance(result_text, str) or not result_text.strip():
            raise LLMProviderError(
                f"Claude CLI nao retornou campo 'result' textual para {case_id}:{task}."
            )

        try:
            parsed = _extract_json_object(result_text)
        except (ValueError, TypeError) as exc:
            raise LLMProviderError(
                f"Campo 'result' do Claude CLI nao contem JSON valido para {case_id}:{task}."
            ) from exc

        observed_model, model_label, model_source = _extract_claude_model_usage(envelope)
        token_usage: dict[str, int] = {}
        usage = envelope.get("usage")
        if isinstance(usage, dict):
            for key in (
                "input_tokens",
                "output_tokens",
                "cache_read_input_tokens",
                "cache_creation_input_tokens",
            ):
                val = usage.get(key)
                if isinstance(val, int) and not isinstance(val, bool):
                    token_usage[key] = val

        return LLMResponse(
            raw_json=parsed,
            model=model_label,
            execution_mode=self.execution_mode,
            latency_ms=elapsed_ms,
            prompt_version=f"{task}-v1.0",
            temperature=None,
            seed=None,
            effective_system_prompt=system_prompt,
            effective_user_prompt=user_prompt,
            token_usage=token_usage,
            reproducibility_note=(
                "Execucao via Claude CLI autenticado por assinatura (--safe-mode --tools '', sem "
                "controle de seed ou temperatura); sujeita a variabilidade estocastica entre "
                "repeticoes. Eventual total_cost_usd no envelope e equivalente de lista, nao gasto pago."
            ),
            requested_model=None,
            observed_model=observed_model,
            model_source=model_source,
        )
