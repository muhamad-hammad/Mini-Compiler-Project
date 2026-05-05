# Phase 2 — Semantic Analyzer

## What This Phase Covers

Phase 2 adds a semantic analysis pass that runs on the AST produced by Phase 1.
It catches errors that a parser cannot (wrong types, undeclared variables, duplicate
declarations, arity mismatches) before any code is generated.

---

## What Was Implemented

### Symbol Table (`SymbolTable` class, lines ~259–268)

A chained-scope symbol table. Each scope is a `SymbolTable` that holds a `table`
dict and a pointer to its `parent` scope.

- `declare(name, kind, typ, attrs)` — registers a new symbol; raises on redeclaration.
- `lookup(name)` — walks up the parent chain until it finds the name or returns `None`.

Every symbol is stored as a tuple `(kind, type, attrs)`:
- `kind` — `'var'` or `'func'`
- `type` — `'int'`, `'float'`, `'void'`, or `(ret_type, [param_types])` for functions
- `attrs` — dict of extra metadata (`{'builtin': True}` for `print`)

### SemanticAnalyzer (`SemanticAnalyzer` class, lines ~270–352)

Two-pass analysis:

**Pass 1 — collect function signatures**  
All `FuncDecl` nodes in the top-level `decls` list are registered in the global
symbol table before any body is analyzed. This allows mutual recursion.

**Pass 2 — analyze bodies**  
`analyze_func(func)` creates a fresh function-level scope (child of global),
declares each parameter, then calls `analyze_stmt` on every statement in the body.

#### Statement analysis (`analyze_stmt`)

| Statement | Check performed |
|-----------|----------------|
| `VarAssign` | evaluates RHS type; declares var on first assignment; checks type compatibility on reassignment |
| `IfStmt` | validates condition is numeric; analyzes both branches in new child scopes |
| `ForStmt` | declares loop variable; validates numeric condition; analyzes body in a child scope |
| `WhileStmt` | validates condition; analyzes body in a child scope |
| `ReturnStmt` | checks return expression type |
| `ExprStmt` | analyzes the expression for side-effects / errors |
| `PrintStmt` | validates the printed expression |

#### Expression type inference (`analyze_expr`)

Returns the inferred type string (`'int'` or `'float'`):

- Literals → `'int'` / `'float'`
- `VarRef` → looks up name; raises if undeclared
- `UnaryOp` → propagates operand type; validates op is legal for that type
- `BinaryOp`:
  - arithmetic (`+−*/% `) → `'float'` if either operand is float, else `'int'`
  - comparison (`< <= > >= == !=`) → always `'int'` (boolean result)
  - logical (`&& ||`) → `'int'`
- `FuncCall` → looks up function; checks arity; returns declared return type

#### Type coercion rule
`int` can be assigned to a `float` variable (widening). Any other mismatch raises.

### Built-in: `print`
Pre-declared in the global scope as `('func', ('void', ['any']), {'builtin': True})`.
Arity check for `print` is intentionally skipped to allow `print(expr)` with any type.

---

## How to Run (Phase 2 smoke test)

```bash
python compiler.py run examples/simple_test.ns   # should pass silently
```

To trigger a semantic error, try:

```ns
// undeclared.ns
print(z);
```
```
Exception: Undeclared variable z
```

---

## What Comes Next

See `phase3_ir_generator.md` — the semantic analyzer hands its validated AST
directly to the IR generator.

### Intentional limitations (by design, not bugs)
- `if`/`for`/`while` bodies create child scopes for analysis, but variables
  declared inside them are visible in the parent scope at runtime (no block-level
  isolation).
- `void` return type is declared but not enforced — a `void` function may contain
  `return expr;` without a type error.
- No all-paths-return check: a non-void function with a missing `return` is not
  detected at compile time.
- `float` arithmetic result silently assigned to an `int` variable is not flagged.
