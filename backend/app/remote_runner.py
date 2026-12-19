"""Remote sandboxed code execution relay via Wandbox (never executes code on our server)."""

from __future__ import annotations

import time
from typing import Any

import httpx

WANDBOX_LIST_URL = "https://wandbox.org/api/list.json"
WANDBOX_COMPILE_URL = "https://wandbox.org/api/compile.json"

# Maps normalized L&Q AI language IDs to Wandbox `language` field + preferred compiler prefix
WANDBOX_LANG_MAP: dict[str, tuple[str, list[str]]] = {
    "c": ("C", ["gcc-head-c", "gcc-"]),
    "cpp": ("C++", ["gcc-head", "gcc-"]),
    "java": ("Java", ["openjdk-"]),
    "php": ("PHP", ["php-"]),
    "csharp": ("C#", ["dotnetcore-", "mono-"]),
    "go": ("Go", ["go-"]),
    "rust": ("Rust", ["rust-"]),
    "ruby": ("Ruby", ["ruby-"]),
    "typescript": ("TypeScript", ["typescript-"]),
    "sql": ("SQL", ["sqlite-"]),
    "bash": ("Bash script", ["bash"]),
    "swift": ("Swift", ["swift-"]),
    "scala": ("Scala", ["scala-"]),
    "lua": ("Lua", ["lua-"]),
    "perl": ("Perl", ["perl-"]),
    "r": ("R", ["r-"]),
    "haskell": ("Haskell", ["ghc-"]),
    "elixir": ("Elixir", ["elixir-"]),
    "erlang": ("Erlang", ["erlang-"]),
    "groovy": ("Groovy", ["groovy-"]),
    "julia": ("Julia", ["julia-"]),
    "nim": ("Nim", ["nim-"]),
    "ocaml": ("OCaml", ["ocaml-"]),
    "pascal": ("Pascal", ["fpc-"]),
    "zig": ("Zig", ["zig-"]),
    "python": ("Python", ["cpython-head", "cpython-3"]),
    "javascript": ("JavaScript", ["nodejs-"]),
}

_COMPILER_CACHE: dict[str, str] = {}
_CACHE_AT: float = 0.0


def _refresh_compiler_cache() -> None:
    global _CACHE_AT
    now = time.monotonic()
    if _COMPILER_CACHE and (now - _CACHE_AT) < 3600:
        return
    with httpx.Client(timeout=10.0) as client:
        r = client.get(WANDBOX_LIST_URL)
        r.raise_for_status()
        items = r.json()

    by_lang: dict[str, list[str]] = {}
    for item in items:
        lang = item.get("language")
        name = item.get("name")
        if lang and name:
            by_lang.setdefault(lang, []).append(name)

    resolved: dict[str, str] = {}
    for key, (wb_lang, prefixes) in WANDBOX_LANG_MAP.items():
        candidates = by_lang.get(wb_lang, [])
        chosen = None
        for pref in prefixes:
            chosen = next((c for c in candidates if c.startswith(pref)), None)
            if chosen:
                break
        if not chosen and candidates:
            chosen = candidates[0]
        if chosen:
            resolved[key] = chosen

    _COMPILER_CACHE.clear()
    _COMPILER_CACHE.update(resolved)
    _CACHE_AT = now


def resolve_compiler(language: str) -> str | None:
    lang = language.strip().lower()
    if lang not in WANDBOX_LANG_MAP:
        return None
    try:
        _refresh_compiler_cache()
    except httpx.HTTPError:
        pass
    if lang in _COMPILER_CACHE:
        return _COMPILER_CACHE[lang]
    # Static fallback defaults if list.json fetch failed
    fallback = {
        "c": "gcc-head-c",
        "cpp": "gcc-head",
        "java": "openjdk-jdk-22+36",
        "php": "php-8.3.12",
        "csharp": "dotnetcore-8.0.402",
        "go": "go-1.27.4",
        "rust": "rust-1.100.0",
        "ruby": "ruby-4.0.2",
        "typescript": "typescript-5.6.2",
        "sql": "sqlite-3.46.1",
        "bash": "bash",
        "swift": "swift-6.0.1",
        "scala": "scala-3.5.1",
        "lua": "lua-5.4.7",
        "perl": "perl-5.44.0",
        "r": "r-4.4.1",
        "haskell": "ghc-9.10.1",
        "python": "cpython-head",
        "javascript": "nodejs-20.17.0",
    }
    return fallback.get(lang)


def execute_remote(language: str, source_code: str, stdin: str = "") -> dict[str, Any]:
    lang = language.strip().lower()
    compiler = resolve_compiler(lang)
    if not compiler:
        return {
            "ok": False,
            "stdout": "",
            "stderr": f"Remote sandbox execution is not available for '{language}'. You can still use AI Explain, Error Help, Debug Hints, and Chat for this language.",
            "duration_ms": 0,
            "compiler": None,
        }

    # For Java single-file execution on Wandbox, avoid public class filename mismatch
    code_to_run = source_code
    if lang == "java":
        import re
        code_to_run = re.sub(r"\bpublic\s+class\s+", "class ", code_to_run, count=1)

    payload: dict[str, Any] = {
        "compiler": compiler,
        "code": code_to_run,
    }
    if stdin:
        payload["stdin"] = stdin

    started = time.perf_counter()
    try:
        with httpx.Client(timeout=25.0) as client:
            r = client.post(WANDBOX_COMPILE_URL, json=payload)
            r.raise_for_status()
            data = r.json()
    except httpx.HTTPError as exc:
        return {
            "ok": False,
            "stdout": "",
            "stderr": f"Online sandbox connection error: {exc}",
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "compiler": compiler,
        }

    duration_ms = int((time.perf_counter() - started) * 1000)
    stdout = data.get("program_output") or ""
    comp_err = data.get("compiler_error") or ""
    comp_out = data.get("compiler_output") or ""
    prog_err = data.get("program_error") or ""
    status = str(data.get("status", "0"))

    stderr_parts = [p.strip() for p in (comp_err, prog_err) if p and p.strip()]
    stderr = "\n".join(stderr_parts)
    if comp_out and not stdout and comp_err:
        stderr = (comp_out.strip() + "\n" + stderr).strip()

    ok = status == "0" and not comp_err
    return {
        "ok": ok,
        "stdout": stdout,
        "stderr": stderr,
        "duration_ms": duration_ms,
        "compiler": compiler,
    }
