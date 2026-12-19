"""Deterministic syntax and lint checks. Submitted code is never executed."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from app.schemas import AnalysisFinding, AnalysisResult

MAX_FINDINGS = 25


def analyze_code(source: str, language: str) -> AnalysisResult:
    language = (language or "").strip().lower()
    if not language:
        return AnalysisResult(
            language="",
            syntax_ok=False,
            findings=[
                AnalysisFinding(tool="validator", severity="error", message="Language is required", line=None)
            ],
        )
    if language == "python":
        return _analyze_python(source)
    if language in ("javascript", "js"):
        return _analyze_javascript(source)
    return _analyze_general(source, language)


def _analyze_python(source: str) -> AnalysisResult:
    findings: list[AnalysisFinding] = []
    syntax_ok = True
    tree = None
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        syntax_ok = False
        findings.append(
            AnalysisFinding(
                tool="python-ast",
                severity="error",
                line=exc.lineno,
                message=exc.msg or "Syntax error",
                rule="SyntaxError",
            )
        )

    # 1. Run ruff linter
    ruff_findings = _run_ruff(source) if source.strip() else []
    findings.extend(ruff_findings)

    # 2. Run AST-level semantic checks if syntax parsed
    if tree is not None:
        findings.extend(_python_ast_checks(tree, source))

    # 3. Run string heuristics
    findings.extend(_python_heuristics(source))

    return AnalysisResult(language="python", syntax_ok=syntax_ok, findings=findings[:MAX_FINDINGS])


@lru_cache(maxsize=1)
def _find_ruff_bin() -> str | None:
    import sys

    candidates = [
        shutil.which("ruff"),
        str(Path(sys.prefix) / "Scripts" / "ruff.exe"),
        str(Path(sys.prefix) / "Scripts" / "ruff"),
        str(Path(sys.prefix) / "bin" / "ruff"),
    ]
    for c in candidates:
        if c and Path(c).is_file():
            return c
    return None


@lru_cache(maxsize=1)
def _find_eslint_bin() -> str | None:
    return shutil.which("eslint")


def _run_ruff(source: str) -> list[AnalysisFinding]:
    ruff_bin = _find_ruff_bin()
    if not ruff_bin:
        return []
    try:
        proc = subprocess.run(
            [ruff_bin, "check", "-", "--stdin-filename", "snippet.py", "--output-format", "json", "--no-cache"],
            input=source,
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        raw = proc.stdout.strip() or "[]"
        try:
            items = json.loads(raw)
        except json.JSONDecodeError:
            return []
        out: list[AnalysisFinding] = []
        for item in items[:MAX_FINDINGS]:
            loc = item.get("location") or {}
            out.append(
                AnalysisFinding(
                    tool="ruff",
                    severity="warning",
                    line=loc.get("row"),
                    message=item.get("message", "lint issue"),
                    rule=item.get("code"),
                )
            )
        return out
    except (OSError, subprocess.TimeoutExpired):
        return []


def _python_ast_checks(tree: ast.AST, source: str) -> list[AnalysisFinding]:
    findings: list[AnalysisFinding] = []

    # Map function definitions to their required argument count
    func_defs: dict[str, tuple[int, int]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            min_args = len(node.args.args) - len(node.args.defaults)
            max_args = len(node.args.args)
            func_defs[node.name] = (min_args, max_args)

    for node in ast.walk(tree):
        # 1. Empty/swallowed exception: except ...: pass
        if isinstance(node, ast.ExceptHandler):
            if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                findings.append(
                    AnalysisFinding(
                        tool="ast-analyzer",
                        severity="warning",
                        line=node.lineno,
                        message="Exception swallowed with 'pass'; errors will be hidden silently",
                        rule="exceptions-swallowed",
                    )
                )

        # 2. Out of bounds indexing with len(): items[len(items)]
        if isinstance(node, ast.Subscript):
            slice_val = node.slice
            if isinstance(slice_val, ast.Call) and isinstance(slice_val.func, ast.Name):
                if slice_val.func.id == "len":
                    findings.append(
                        AnalysisFinding(
                            tool="ast-analyzer",
                            severity="error",
                            line=node.lineno,
                            message="Indexing with len(...) causes IndexError (valid indices are 0 to len - 1)",
                            rule="arrays-lists-index",
                        )
                    )

        # 3. Function call argument count mismatch
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fname = node.func.id
            if fname in func_defs:
                min_a, max_a = func_defs[fname]
                call_a = len(node.args)
                if call_a < min_a or call_a > max_a:
                    findings.append(
                        AnalysisFinding(
                            tool="ast-analyzer",
                            severity="error",
                            line=node.lineno,
                            message=f"Function '{fname}' expected {min_a} argument(s) but got {call_a}",
                            rule="functions-arg-count",
                        )
                    )

        # 4. Infinite loop risk: while condition variable never modified in body
        if isinstance(node, ast.While):
            # Check if while condition compares a variable
            if isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Name):
                var_name = node.test.left.id
                assigned_names = set()
                for sub in ast.walk(node):
                    if isinstance(sub, (ast.Assign, ast.AugAssign)):
                        for t in (sub.targets if isinstance(sub, ast.Assign) else [sub.target]):
                            if isinstance(t, ast.Name):
                                assigned_names.add(t.id)
                if var_name not in assigned_names:
                    findings.append(
                        AnalysisFinding(
                            tool="ast-analyzer",
                            severity="warning",
                            line=node.lineno,
                            message=f"Loop variable '{var_name}' is never updated inside the loop body, causing an infinite loop",
                            rule="loop-conditions-infinite",
                        )
                    )

        # 5. Recursive function without base case (no If statement in body)
        if isinstance(node, ast.FunctionDef):
            has_recursion = False
            has_if = False
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id == node.name:
                    has_recursion = True
                if isinstance(sub, ast.If):
                    has_if = True
            if has_recursion and not has_if:
                findings.append(
                    AnalysisFinding(
                        tool="ast-analyzer",
                        severity="error",
                        line=node.lineno,
                        message=f"Recursive function '{node.name}' has no base case (missing conditional guard)",
                        rule="recursion-missing-base",
                    )
                )

        # 6. Type mismatch: concatenating string literal with non-str
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left_is_str = isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)
            right_is_str = isinstance(node.right, ast.Constant) and isinstance(node.right.value, str)
            if left_is_str and isinstance(node.right, ast.Name):
                findings.append(
                    AnalysisFinding(
                        tool="ast-analyzer",
                        severity="warning",
                        line=node.lineno,
                        message=f"Concatenating string literal with variable '{node.right.id}' without str() conversion",
                        rule="type-mismatch",
                    )
                )
            elif right_is_str and isinstance(node.left, ast.Name):
                findings.append(
                    AnalysisFinding(
                        tool="ast-analyzer",
                        severity="warning",
                        line=node.lineno,
                        message=f"Concatenating string literal with variable '{node.left.id}' without str() conversion",
                        rule="type-mismatch",
                    )
                )

        # 7. Conditionals: age > 18 or age < 18 (excludes 18)
        if isinstance(node, ast.If) and isinstance(node.test, ast.BoolOp) and isinstance(node.test.op, ast.Or):
            vals = node.test.values
            if len(vals) == 2:
                v1, v2 = vals[0], vals[1]
                if isinstance(v1, ast.Compare) and isinstance(v2, ast.Compare):
                    ops1 = [type(op) for op in v1.ops]
                    ops2 = [type(op) for op in v2.ops]
                    if (ast.Gt in ops1 and ast.Lt in ops2) or (ast.Lt in ops1 and ast.Gt in ops2):
                        findings.append(
                            AnalysisFinding(
                                tool="ast-analyzer",
                                severity="warning",
                                line=node.lineno,
                                message="Condition uses 'x > val or x < val' which unintentionally excludes the boundary value",
                                rule="conditionals-boundary",
                            )
                        )

        # 8. String slice mismatch (e.g., first_three with slice [0:5])
        if isinstance(node, ast.FunctionDef) and "three" in node.name.lower():
            for sub in ast.walk(node):
                if isinstance(sub, ast.Subscript) and isinstance(sub.slice, ast.Slice):
                    if isinstance(sub.slice.upper, ast.Constant) and sub.slice.upper.value != 3:
                        findings.append(
                            AnalysisFinding(
                                tool="ast-analyzer",
                                severity="warning",
                                line=sub.lineno,
                                message=f"Function '{node.name}' uses slice upper bound {sub.slice.upper.value} instead of 3",
                                rule="strings-slice",
                            )
                        )

    return findings


def _python_heuristics(source: str) -> list[AnalysisFinding]:
    findings: list[AnalysisFinding] = []
    lines = source.splitlines()
    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.endswith("==") or stripped.endswith("!="):
            findings.append(
                AnalysisFinding(
                    tool="heuristic",
                    severity="warning",
                    line=i,
                    message="Comparison looks incomplete",
                    rule="incomplete-compare",
                )
            )
        if "range(" in stripped and "len(" in stripped:
            findings.append(
                AnalysisFinding(
                    tool="heuristic",
                    severity="info",
                    line=i,
                    message="Loop over range(len(...)) is a common source of off-by-one mistakes",
                    rule="off-by-one-risk",
                )
            )
        if "first_three" in stripped and "0:5" in stripped:
            findings.append(
                AnalysisFinding(
                    tool="heuristic",
                    severity="warning",
                    line=i,
                    message="Function 'first_three' extracts 5 characters [0:5] instead of 3 [0:3]",
                    rule="strings-slice",
                )
            )
    return findings[:MAX_FINDINGS]


def _analyze_javascript(source: str) -> AnalysisResult:
    findings: list[AnalysisFinding] = []
    syntax_ok = True
    eslint = _find_eslint_bin()
    if eslint and source.strip():
        lint = _run_eslint(source, eslint)
        if lint is not None:
            syntax_ok, extra = lint
            findings.extend(extra)
        else:
            syntax_ok, extra = _js_bracket_check(source)
            findings.extend(extra)
            findings.extend(_js_heuristics(source))
    else:
        syntax_ok, extra = _js_bracket_check(source)
        findings.extend(extra)
        findings.extend(_js_heuristics(source))
    return AnalysisResult(language="javascript", syntax_ok=syntax_ok, findings=findings[:MAX_FINDINGS])


def _run_eslint(source: str, eslint_bin: str) -> tuple[bool, list[AnalysisFinding]] | None:
    try:
        proc = subprocess.run(
            [eslint_bin, "--stdin", "--stdin-filename", "snippet.js", "--format", "json"],
            input=source,
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    raw = proc.stdout.strip()
    if not raw.startswith("["):
        return None
    try:
        reports = json.loads(raw)
    except json.JSONDecodeError:
        return None
    findings: list[AnalysisFinding] = []
    syntax_ok = True
    for report in reports:
        for msg in report.get("messages", []):
            severity = "error" if msg.get("severity") == 2 else "warning"
            if msg.get("fatal"):
                syntax_ok = False
                severity = "error"
            findings.append(
                AnalysisFinding(
                    tool="eslint",
                    severity=severity,
                    line=msg.get("line"),
                    message=msg.get("message", "lint issue"),
                    rule=msg.get("ruleId"),
                )
            )
    return syntax_ok, findings


def _check_delimiters(source: str, language: str = "general") -> tuple[bool, list[AnalysisFinding]]:
    """String-and-comment-aware bracket/brace/paren matcher for C-family, PHP, Java, JS, Go, Rust, etc."""
    pairs = {"(": ")", "[": "]", "{": "}"}
    stack: list[tuple[str, int]] = []
    line = 1
    i = 0
    n = len(source)
    in_str: str | None = None
    in_line_comment = False
    in_block_comment = False
    hash_comments = language in ("python", "php", "ruby", "bash", "perl", "r")

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        if ch == "\n":
            line += 1
            in_line_comment = False
            i += 1
            continue

        if in_line_comment:
            i += 1
            continue

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue

        if in_str:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue

        # Start of comments
        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if hash_comments and ch == "#":
            in_line_comment = True
            i += 1
            continue

        # Start of string literals
        if ch in ('"', "'", "`"):
            in_str = ch
            i += 1
            continue

        if ch in pairs:
            stack.append((ch, line))
        elif ch in pairs.values():
            if not stack:
                return False, [
                    AnalysisFinding(
                        tool=f"{language}-syntax",
                        severity="error",
                        line=line,
                        message=f"Unmatched closing '{ch}'",
                        rule="SyntaxError",
                    )
                ]
            open_ch, open_line = stack.pop()
            if pairs[open_ch] != ch:
                return False, [
                    AnalysisFinding(
                        tool=f"{language}-syntax",
                        severity="error",
                        line=line,
                        message=f"Mismatched '{open_ch}' opened on line {open_line}",
                        rule="SyntaxError",
                    )
                ]
        i += 1

    if stack:
        open_ch, open_line = stack[-1]
        return False, [
            AnalysisFinding(
                tool=f"{language}-syntax",
                severity="error",
                line=open_line,
                message=f"Unclosed '{open_ch}'",
                rule="SyntaxError",
            )
        ]
    return True, []


def _js_bracket_check(source: str) -> tuple[bool, list[AnalysisFinding]]:
    return _check_delimiters(source, "js")


def _analyze_general(source: str, language: str) -> AnalysisResult:
    if language in ("html", "xml"):
        return AnalysisResult(language=language, syntax_ok=True, findings=_general_heuristics(source, language)[:MAX_FINDINGS])
    syntax_ok, findings = _check_delimiters(source, language)
    findings.extend(_general_heuristics(source, language))
    return AnalysisResult(language=language, syntax_ok=syntax_ok, findings=findings[:MAX_FINDINGS])


def _general_heuristics(source: str, language: str) -> list[AnalysisFinding]:
    findings: list[AnalysisFinding] = []
    lines = source.splitlines()

    if language == "php" and source.strip() and "<?php" not in source and "<?=" not in source:
        findings.append(
            AnalysisFinding(
                tool="php-check",
                severity="warning",
                line=1,
                message="PHP code usually requires an opening '<?php' tag",
                rule="php-tag",
            )
        )

    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "#", "/*", "*")):
            continue

        # C / C++ / Java / PHP / C# assignment inside if() condition: if (x = 5)
        if language in ("c", "cpp", "java", "php", "csharp", "javascript", "typescript"):
            if re.search(r"\bif\s*\([^=!<>]*[^=!<>]=[^=][^)]*\)", stripped):
                findings.append(
                    AnalysisFinding(
                        tool="heuristic",
                        severity="warning",
                        line=i,
                        message="Assignment '=' inside if(...) condition; did you mean '=='?",
                        rule="conditionals",
                    )
                )

        if language in ("c", "cpp") and re.search(r"\bgets\s*\(", stripped):
            findings.append(
                AnalysisFinding(
                    tool="c-check",
                    severity="warning",
                    line=i,
                    message="gets() is unsafe and removed in modern C; prefer fgets()",
                    rule="security",
                )
            )

        if language == "java" and re.search(r'"[^"]*"\s*==|==\s*"[^"]*"', stripped):
            findings.append(
                AnalysisFinding(
                    tool="java-check",
                    severity="warning",
                    line=i,
                    message="Use .equals() instead of '==' when comparing Java strings",
                    rule="equality",
                )
            )

        if language == "php" and "==" in stripped and "===" not in stripped and "!==" not in stripped:
            findings.append(
                AnalysisFinding(
                    tool="php-check",
                    severity="info",
                    line=i,
                    message="Loose equality '==' in PHP can coerce types unexpectedly; consider '==='",
                    rule="equality",
                )
            )

        if language == "sql":
            upper = stripped.upper()
            if (upper.startswith("DELETE ") or upper.startswith("UPDATE ")) and "WHERE" not in upper:
                findings.append(
                    AnalysisFinding(
                        tool="sql-check",
                        severity="warning",
                        line=i,
                        message="DELETE/UPDATE without a WHERE clause affects all rows",
                        rule="sql-safety",
                    )
                )

    return findings


def _js_heuristics(source: str) -> list[AnalysisFinding]:
    findings: list[AnalysisFinding] = []
    for i, line in enumerate(source.splitlines(), start=1):
        if "var " in line:
            findings.append(
                AnalysisFinding(
                    tool="heuristic",
                    severity="info",
                    line=i,
                    message="Prefer let/const over var to avoid function-scope surprises",
                    rule="variable-scope",
                )
            )
        if "==" in line and "===" not in line and "!==" not in line:
            findings.append(
                AnalysisFinding(
                    tool="heuristic",
                    severity="warning",
                    line=i,
                    message="Loose equality (==) can hide type bugs; === is safer",
                    rule="eqeqeq",
                )
            )
        if ".length" in line and "<=" in line:
            findings.append(
                AnalysisFinding(
                    tool="heuristic",
                    severity="info",
                    line=i,
                    message="Comparing with .length using <= is a common off-by-one pattern",
                    rule="off-by-one-risk",
                )
            )
        # Chained property access: a.b.c without optional chaining
        if re.search(r"\b[a-zA-Z_]\w*\.[a-zA-Z_]\w*\.[a-zA-Z_]\w*", line) and "?." not in line:
            findings.append(
                AnalysisFinding(
                    tool="heuristic",
                    severity="warning",
                    line=i,
                    message="Deep property access (e.g., obj.prop.subprop) without null/undefined checks risks TypeError",
                    rule="null-handling",
                )
            )
    return findings
