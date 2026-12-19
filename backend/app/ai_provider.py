"""AI provider interface for Online LLM / Agent APIs (Ollama Cloud, OpenAI-compatible, Gemini, Anthropic)."""

from __future__ import annotations

import ipaddress
import json
import re
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ValidationError

from app.config import settings


class AIProvider(Protocol):
    model_name: str

    def generate_json(self, prompt: str, schema_model: type[BaseModel]) -> tuple[dict[str, Any], str]:
        """Return (parsed dict, status) where status is ok|retry|fallback."""
        ...


def validate_online_url(url: str) -> str:
    """Ensure URL is a valid public HTTPS endpoint (Online LLM only; prevents local/SSRF targets)."""
    cleaned = (url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Online AI URL must start with https://")
    host = parsed.hostname.lower()
    if host in ("localhost", "ip6-localhost") or host.endswith(".local"):
        raise ValueError("Localhost URLs are not permitted; only Online LLMs are supported")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError("Private or loopback IP addresses are not permitted")
    except ValueError as exc:
        # Hostname is not an IP literal (normal domain name like api.openai.com)
        if "not permitted" in str(exc):
            raise
    return cleaned


def _extract_json(text: str) -> dict[str, Any] | None:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None


def _validate(data: dict[str, Any], schema_model: type[BaseModel]) -> dict[str, Any] | None:
    try:
        return schema_model.model_validate(data).model_dump()
    except ValidationError:
        return None


class OnlineAgentProvider:
    """Universal Online LLM / Agent API provider supporting Ollama Cloud, OpenAI-compatible, Gemini, and Anthropic."""

    def __init__(
        self,
        provider_type: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
    ):
        self.provider_type = (provider_type or settings.ai_provider_type or "ollama").lower()
        default_urls = {
            "ollama": settings.online_ollama_base_url or "https://ollama.com",
            "openai": "https://api.openai.com/v1",
            "gemini": "https://generativelanguage.googleapis.com/v1beta",
            "anthropic": "https://api.anthropic.com/v1",
        }
        raw_url = (base_url or default_urls.get(self.provider_type, settings.online_ollama_base_url)).strip().rstrip("/")
        self.base_url = raw_url
        self.model_name = (model or settings.online_ollama_model).strip()
        self.api_key = (api_key if api_key is not None else settings.online_ollama_api_key).strip()

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.provider_type in ("ollama", "openai") and self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        elif self.provider_type == "gemini" and self.api_key:
            headers["x-goog-api-key"] = self.api_key
        elif self.provider_type == "anthropic" and self.api_key:
            headers["x-api-key"] = self.api_key
            headers["anthropic-version"] = "2023-06-01"
        return headers

    def _openai_chat_url(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return f"{self.base_url}/chat/completions"

    def _chat(self, prompt: str) -> str:
        timeout = httpx.Timeout(45.0, connect=8.0)
        with httpx.Client(timeout=timeout) as client:
            if self.provider_type == "ollama":
                response = client.post(
                    f"{self.base_url}/api/chat",
                    headers=self._headers(),
                    json={
                        "model": self.model_name,
                        "stream": False,
                        "format": "json",
                        "messages": [
                            {"role": "system", "content": "Return only valid JSON."},
                            {"role": "user", "content": prompt},
                        ],
                        "options": {"temperature": 0.2, "num_predict": 900},
                    },
                )
                response.raise_for_status()
                return response.json().get("message", {}).get("content", "")

            if self.provider_type == "openai":
                url = self._openai_chat_url()
                payload: dict[str, Any] = {
                    "model": self.model_name,
                    "temperature": 0.2,
                    "max_tokens": 1100,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": "Return only valid JSON matching the requested schema."},
                        {"role": "user", "content": prompt},
                    ],
                }
                response = client.post(url, headers=self._headers(), json=payload)
                if response.status_code == 400 and "response_format" in response.text.lower():
                    payload.pop("response_format", None)
                    response = client.post(url, headers=self._headers(), json=payload)
                response.raise_for_status()
                choices = response.json().get("choices") or []
                return choices[0].get("message", {}).get("content", "") if choices else ""

            if self.provider_type == "gemini":
                url = f"{self.base_url}/models/{self.model_name}:generateContent"
                response = client.post(
                    url,
                    headers=self._headers(),
                    json={
                        "systemInstruction": {"parts": [{"text": "Return only valid JSON."}]},
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": 0.2,
                            "responseMimeType": "application/json",
                            "maxOutputTokens": 1200,
                        },
                    },
                )
                response.raise_for_status()
                cands = response.json().get("candidates") or []
                if not cands:
                    return ""
                parts = cands[0].get("content", {}).get("parts") or []
                return "".join(p.get("text", "") for p in parts)

            if self.provider_type == "anthropic":
                url = self.base_url if self.base_url.endswith("/messages") else f"{self.base_url}/messages"
                response = client.post(
                    url,
                    headers=self._headers(),
                    json={
                        "model": self.model_name,
                        "max_tokens": 1200,
                        "temperature": 0.2,
                        "system": "Return only valid JSON matching the requested schema. No markdown fences.",
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                response.raise_for_status()
                blocks = response.json().get("content") or []
                return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")

            raise ValueError(f"Unsupported provider_type: {self.provider_type}")

    def probe(self) -> tuple[bool, list[str], bool, str]:
        """Return (reachable, models, auth_ok, message)."""
        try:
            validate_online_url(self.base_url)
        except ValueError as exc:
            return False, [], False, str(exc)

        if not self.api_key:
            return False, [], False, "API key is required for online LLM providers"

        timeout = httpx.Timeout(8.0, connect=4.0)
        try:
            with httpx.Client(timeout=timeout) as client:
                if self.provider_type == "ollama":
                    r = client.get(f"{self.base_url}/api/tags", headers=self._headers())
                    if r.status_code in (401, 403):
                        return True, [], False, "Invalid API key (401/403)"
                    if r.status_code == 200:
                        models = [
                            m.get("name") or m.get("model")
                            for m in r.json().get("models", [])
                            if (m.get("name") or m.get("model"))
                        ]
                        return True, models, True, "Connected"
                    if r.status_code == 404:
                        return True, [self.model_name] if self.model_name else [], True, "Endpoint reachable"
                    return False, [], False, f"HTTP {r.status_code}"

                if self.provider_type == "openai":
                    models_url = self.base_url.replace("/chat/completions", "") + "/models"
                    r = client.get(models_url, headers=self._headers())
                    if r.status_code in (401, 403):
                        return True, [], False, "Invalid API key (401/403)"
                    if r.status_code == 200:
                        data = r.json().get("data") or []
                        names = [m.get("id") for m in data if isinstance(m, dict) and m.get("id")]
                        return True, names[:30], True, "Connected"
                    # Some OpenAI-compatible gateways only implement POST /chat/completions
                    raw = self._chat('Reply with {"ok": true}')
                    if raw:
                        return True, [self.model_name], True, "Connected"
                    return False, [], False, f"HTTP {r.status_code}"

                if self.provider_type == "gemini":
                    r = client.get(f"{self.base_url}/models", headers=self._headers())
                    if r.status_code in (400, 401, 403):
                        return True, [], False, "Invalid Gemini API key"
                    if r.status_code == 200:
                        names = [
                            m.get("name", "").replace("models/", "")
                            for m in r.json().get("models", [])
                            if m.get("name")
                        ]
                        return True, names[:30], True, "Connected"
                    return False, [], False, f"HTTP {r.status_code}"

                if self.provider_type == "anthropic":
                    r = client.get(f"{self.base_url}/models", headers=self._headers())
                    if r.status_code in (401, 403):
                        return True, [], False, "Invalid Anthropic API key"
                    if r.status_code == 200:
                        names = [m.get("id") for m in r.json().get("data", []) if m.get("id")]
                        return True, names[:30], True, "Connected"
                    return False, [], False, f"HTTP {r.status_code}"

                return False, [], False, f"Unknown provider: {self.provider_type}"
        except httpx.HTTPError as exc:
            return False, [], False, str(exc)

    def available(self) -> bool:
        try:
            validate_online_url(self.base_url)
        except ValueError:
            return False
        return bool(self.api_key and self.model_name)

    def generate_json(self, prompt: str, schema_model: type[BaseModel]) -> tuple[dict[str, Any], str]:
        last_error = "empty"
        for attempt in range(2):
            extra = "" if attempt == 0 else "\nPrevious output was invalid JSON. Reply with JSON only."
            try:
                raw = self._chat(prompt + extra)
            except (httpx.HTTPError, ValueError) as exc:
                last_error = str(exc)
                break
            parsed = _extract_json(raw)
            if not parsed:
                last_error = "malformed-json"
                continue
            valid = _validate(parsed, schema_model)
            if valid:
                return valid, "ok" if attempt == 0 else "retry"
            last_error = "schema-mismatch"
        return fallback_for(schema_model, last_error, prompt), "fallback"


# Keep alias for backwards compatibility
OllamaProvider = OnlineAgentProvider


class HeuristicProvider:
    """Used when no online API key is configured or the online endpoint fails."""

    model_name = "heuristic-fallback"

    def __init__(self, reason: str = "online-llm-not-configured"):
        self.reason = reason

    def generate_json(self, prompt: str, schema_model: type[BaseModel]) -> tuple[dict[str, Any], str]:
        return fallback_for(schema_model, self.reason, prompt), "fallback"


def fallback_for(schema_model: type[BaseModel], reason: str, prompt: str = "") -> dict[str, Any]:
    name = schema_model.__name__
    findings = _prompt_findings(prompt)
    concepts = _guess_concepts(prompt, findings)
    if name == "ExplainOut":
        return {
            "summary": "No active Online AI Agent responded. Below is an instant reading from rule-based static checks.",
            "line_explanations": _line_explanations_from_prompt(prompt),
            "concepts": concepts,
            "notes": f"Fallback used ({reason}). Add or select an Online AI Agent API key in the top bar.",
        }
    if name == "ErrorOut":
        return {
            "meaning": "The error could not be fully interpreted because no Online AI Agent responded.",
            "likely_cause": findings or "Check the reported line, unmatched brackets, undefined names, and off-by-one loop bounds.",
            "line": None,
            "how_to_avoid": "Read the traceback from the top, confirm names exist before use, and re-run in the IDE after each small change.",
            "concepts": concepts or ["syntax-error"],
        }
    if name == "DebugOut":
        level = 1
        if "hint level: 2" in prompt.lower() or '"hint_level": 2' in prompt:
            level = 2
        if "hint level: 3" in prompt.lower() or '"hint_level": 3' in prompt:
            level = 3
        hint = findings or "Start at the first syntax or lint finding and inspect nearby conditions and indexes."
        if level == 1:
            hint = "Look near the first reported finding. Something around a loop, comparison, or missing name is likely."
        elif level == 2:
            hint = findings or "A specific issue was flagged by the analyzer. Compare loop bounds with list length and confirm every variable is assigned."
        return {
            "hint_level": level,
            "hint": hint,
            "problem_area": findings[:240] if findings else "See analyzer findings",
            "corrected_code": None if level < 3 else None,
            "before_after": None if level < 3 else "Online AI Agent unavailable; compare your code against the analyzer notes and test in the IDE.",
            "concepts": concepts,
        }
    if name == "ChatOut":
        return {
            "answer": "No Online AI Agent is connected right now. Click '+ Add Agent' or the AI status pill in the navbar to add your API key.",
            "example": None,
            "concepts": concepts,
        }
    if name == "ExerciseOutModel":
        return {
            "title": "Practice: loop bounds",
            "description": "Fix the function so it visits every item exactly once.",
            "starter_code": "def total(nums):\n    s = 0\n    for i in range(1, len(nums)):\n        s += nums[i]\n    return s\n",
            "solution": "def total(nums):\n    s = 0\n    for i in range(len(nums)):\n        s += nums[i]\n    return s\n",
            "concept": "off-by-one",
        }
    return {"notes": f"fallback ({reason})"}


def _prompt_findings(prompt: str) -> str:
    if "Verified findings:" not in prompt:
        return ""
    part = prompt.split("Verified findings:", 1)[1]
    part = part.split("CODE", 1)[0]
    return part.strip()[:500]


def _line_explanations_from_prompt(prompt: str) -> list[dict[str, Any]]:
    if "CODE:" not in prompt:
        return [{"line": 1, "explanation": "No code was provided."}]
    code = prompt.split("CODE:", 1)[1]
    code = code.split("JSON schema", 1)[0].strip()
    lines = code.splitlines()[:40]
    out = []
    for i, line in enumerate(lines, start=1):
        text = line.strip() or "(blank line)"
        out.append({"line": i, "explanation": f"This line contains: {text[:160]}"})
    return out or [{"line": 1, "explanation": "Empty file."}]


def _guess_concepts(prompt: str, findings: str) -> list[str]:
    blob = (prompt + findings).lower()
    mapping = [
        ("off-by-one", ["off-by-one", "range(len", ".length", "range(1, len"]),
        ("variable-scope", ["variable-scope", "scope", "var ", "function-scope"]),
        ("null-handling", ["null-handling", "null", "none", "undefined checks", "nested property"]),
        ("loop-conditions", ["infinite loop", "never updated inside the loop", "loop condition", "while "]),
        ("type-mismatch", ["type-mismatch", "str() conversion", "cannot concatenate", "type mismatch"]),
        ("syntax-error", ["syntaxerror", "syntax check: failed", "unmatched closing", "unclosed '"]),
        ("undefined-variable", ["undefined name", "not defined", "undefined variable"]),
        ("equality", ["loose equality", "==", "eqeqeq"]),
        ("recursion", ["recursion", "recursive", "base case"]),
        ("conditionals", ["conditional", "if/else", "excludes the boundary", "branch"]),
        ("functions", ["argument", "parameter", "arg-count", "expected"]),
        ("arrays-lists", ["indexerror", "index out of range", "valid indices are 0 to len", "indexing with len", "arrays-lists"]),
        ("strings", ["string", "slice", "first_three"]),
        ("exceptions", ["exception", "swallowed with 'pass'", "traceback"]),
    ]
    found = [slug for slug, keys in mapping if any(k in blob for k in keys)]
    return found[:4]


def get_provider(
    provider_type: str | None = None,
    online_base_url: str | None = None,
    online_model: str | None = None,
    online_api_key: str | None = None,
) -> AIProvider:
    provider = OnlineAgentProvider(
        provider_type=provider_type,
        base_url=online_base_url,
        model=online_model,
        api_key=online_api_key,
    )
    if provider.available():
        return provider
    return HeuristicProvider(reason="online-agent-not-configured")
