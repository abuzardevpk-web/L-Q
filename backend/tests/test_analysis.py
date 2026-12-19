import time

from app.analysis import analyze_code


def test_python_syntax_error():
    result = analyze_code("def add(a, b)\n    return a + b\n", "python")
    assert result.syntax_ok is False
    assert any(f.rule == "SyntaxError" for f in result.findings)


def test_python_ok():
    result = analyze_code("def add(a, b):\n    return a + b\n", "python")
    assert result.syntax_ok is True


def test_js_unclosed():
    result = analyze_code("function add(a, b) { return a + b;", "javascript")
    assert result.syntax_ok is False


def test_unsupported_language():
    result = analyze_code("print(1)", "")
    assert result.syntax_ok is False


def test_multilang_analysis():
    # PHP missing tag + unclosed brace
    php_res = analyze_code("echo 1; if ($a) {", "php")
    assert php_res.syntax_ok is False
    assert any(f.rule == "php-tag" for f in php_res.findings)

    # Java valid braces inside strings + string == warning
    java_res = analyze_code('class Main { public static void main(String[] a) { if (x == "hi}") {} } }', "java")
    assert java_res.syntax_ok is True
    assert any(f.rule == "equality" for f in java_res.findings)

    # C unsafe gets() + assignment inside if()
    c_res = analyze_code('#include <stdio.h>\nint main(){ char b[10]; gets(b); if (x = 1) {} }', "c")
    assert c_res.syntax_ok is True
    assert any(f.rule == "security" for f in c_res.findings)
    assert any(f.rule == "conditionals" for f in c_res.findings)

    # SQL unsafe DELETE without WHERE
    sql_res = analyze_code("DELETE FROM users;", "sql")
    assert sql_res.syntax_ok is True
    assert any(f.rule == "sql-safety" for f in sql_res.findings)


def test_python_ast_checks():
    # 1. Swallowed exception
    r1 = analyze_code("try:\n    x = 1\nexcept Exception:\n    pass\n", "python")
    assert any(f.rule == "exceptions-swallowed" for f in r1.findings)

    # 2. Index with len
    r2 = analyze_code("items = [1, 2]\nx = items[len(items)]\n", "python")
    assert any(f.rule == "arrays-lists-index" for f in r2.findings)

    # 3. Arg count mismatch
    r3 = analyze_code("def add(a, b):\n    return a + b\nadd(1)\n", "python")
    assert any(f.rule == "functions-arg-count" for f in r3.findings)

    # 4. Infinite loop risk
    r4 = analyze_code("def count(n):\n    while n > 0:\n        print(n)\n", "python")
    assert any(f.rule == "loop-conditions-infinite" for f in r4.findings)


def test_js_deep_property_access():
    t0 = time.perf_counter()
    r = analyze_code("function get(u) { return u.profile.name; }", "javascript")
    elapsed = time.perf_counter() - t0
    assert any(f.rule == "null-handling" for f in r.findings)
    assert elapsed < 1.5
