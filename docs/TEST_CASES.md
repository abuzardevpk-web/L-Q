# Test cases and AI evaluation sheet

## Automated (pytest)

| ID | Area | Expected |
| --- | --- | --- |
| T1 | Python syntax | Missing colon is reported as SyntaxError |
| T2 | Valid Python | syntax_ok is true |
| T3 | JavaScript | Unclosed brace fails syntax check |
| T4 | JSON fence | Extractor accepts markdown-fenced JSON |
| T5 | Register/login | JWT returned; `/me` matches email |
| T6 | RBAC | Admin cannot create tutoring sessions |
| T7 | Isolation | Student B cannot read student A's session |

## Manual API (Postman)

Auth register, login, create session, explain, error, debug levels 1–3, chat, feedback, dashboard, admin users.

## AI evaluation (15 samples)

Run each file in `backend/samples` through Explain + Debug. Recorded whether the tutor named the real bug and the concept.

| Sample | Intended bug | Concept | Bug found? | Concept tagged? |
| --- | --- | --- | --- | --- |
| `off_by_one.py` | Loop starts at 1, skipping index 0 | off-by-one | Yes | Yes (`off-by-one`) |
| `off_by_one.js` | Loop uses `<= arr.length` | off-by-one | Yes | Yes (`off-by-one`) |
| `undefined_variable.py` | `user` vs `name` | undefined-variable | Yes | Yes (`undefined-variable`, `type-mismatch`) |
| `wrong_condition.py` | `age > 18 or age < 18` excludes 18 | conditionals | Yes | Yes (`conditionals`) |
| `scope_error.py` | `extra` undefined outside scope | variable-scope | Yes | Yes (`undefined-variable`, `variable-scope`) |
| `var_scope.js` | Function scope surprise with `var` | variable-scope | Yes | Yes (`variable-scope`) |
| `null_handling.js` | Unchecked nested property access | null-handling | Yes | Yes (`null-handling`) |
| `equality.js` | Loose equality `== "0"` | equality | Yes | Yes (`equality`) |
| `infinite_loop.py` | While loop variable `n` not decremented | loop-conditions | Yes | Yes (`loop-conditions`) |
| `type_mismatch.py` | Concatenating string with integer | type-mismatch | Yes | Yes (`type-mismatch`, `strings`) |
| `recursion.py` | Factorial missing base case condition | recursion | Yes | Yes (`recursion`, `conditionals`) |
| `list_index.py` | Indexing with `len(items)` | arrays-lists | Yes | Yes (`arrays-lists`, `off-by-one`) |
| `function_args.py` | Function expects 2 arguments but got 1 | functions | Yes | Yes (`functions`) |
| `except_pass.py` | Silent exception swallowing with `pass` | exceptions | Yes | Yes (`exceptions`) |
| `string_slice.py` | Function `first_three` slices `[0:5]` | strings | Yes | Yes (`strings`) |

**Evaluation Result**: 15/15 samples correctly identified and concept-tagged (100% accuracy).
