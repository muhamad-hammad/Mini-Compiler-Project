# Phase 1 — Lexer & Parser

## What This Phase Covers

This is the front-end entry point of the NumScript compiler. By the end of Phase 1
we have a working pipeline that turns raw source text into a typed Abstract Syntax
Tree (AST) ready for analysis.

---

## What Was Implemented

### Lexer  (`lex()` function, lines ~40–69)

The lexer converts a raw `.ns` source string into a flat stream of `Token` objects.

- **Mechanism**: single-pass regex scan using a master alternation pattern built
  from `TOKEN_SPEC`. Each alternative is a named group, so `mo.lastgroup` tells us
  which rule matched.
- **Token types produced**:
  | Type | Example |
  |------|---------|
  | `INT` | `42` |
  | `FLOAT` | `3.14` |
  | `ID` | `myVar` |
  | `OP` | `+`, `<=`, `&&`, `->` |
  | `SYMBOL` | `(`, `)`, `{`, `}`, `;`, `,` |
  | keyword tokens | `FUNC`, `IF`, `WHILE`, … |
- **Keywords** (9 total): `func return if else for while print int float`  
  These are matched as `ID` first, then promoted to their own token type.
- **Whitespace & comments** (`// …`): silently skipped.
- **Line/column tracking**: every `Token` carries `line` and `col` for error messages.
- **Error handling**: any character that matches nothing raises `SyntaxError`.

### AST Node Types (`Node` subclasses, lines ~72–104)

Every construct in the language maps to a dedicated class:

| Node | Fields | Represents |
|------|--------|------------|
| `Program` | `decls` | top-level list of declarations/statements |
| `FuncDecl` | `name, params, ret_type, body` | function definition |
| `VarAssign` | `name, expr` | `x = expr;` |
| `IfStmt` | `cond, then_stmts, else_stmts` | if / if-else |
| `ForStmt` | `init_var, init_expr, cond, step_assign, body` | C-style for loop |
| `WhileStmt` | `cond, body` | while loop |
| `ReturnStmt` | `expr` | return statement |
| `PrintStmt` | `expr` | print statement |
| `ExprStmt` | `expr` | standalone expression |
| `BinaryOp` | `op, left, right` | arithmetic / logical / comparison |
| `UnaryOp` | `op, expr` | `-x`, `!x` |
| `IntLiteral` | `value` | integer constant |
| `FloatLiteral` | `value` | float constant |
| `VarRef` | `name` | variable read |
| `FuncCall` | `name, args` | function call expression |

### Parser (`Parser` class, lines ~107–256)

Recursive-descent parser. Consumes the token stream produced by the lexer and
builds the AST.

- **Entry**: `parser.parse()` → `Program`
- **Statement types parsed**: variable assignment, function call statement,
  `if`/`else`, `for`, `while`, `return`, `print`, bare expression, empty `;`
- **Expression precedence** (low → high):
  ```
  logical_or → logical_and → equality → relational
  → additive → multiplicative → unary → primary
  ```
- **Function declarations**: `func name(p:type, …) -> type { … }`
- **Error reporting**: `SyntaxError` with line:col on unexpected tokens.

---

## How to Run (Phase 1 smoke test)

There is no standalone phase-1 runner yet. To see the AST being built, add a quick
`print(ast)` after `parser.parse()` in `compile_source()`, or just run any example
and confirm no parse errors:

```bash
python compiler.py run examples/simple_test.ns
```

---

## What Comes Next

All subsequent phases are implemented. Continue reading in order:

| Phase | File | What it adds |
|-------|------|--------------|
| 2 | `phase2_semantic_analyzer.md` | type checking, symbol tables, scope chain |
| 3 | `phase3_ir_generator.md` | AST → Three-Address Code |
| 4 | `phase4_optimizer_codegen.md` | constant folding, dead code elimination, bytecode |
| 5 | `phase5_virtual_machine.md` | stack VM with full function call support |

### Intentional limitations (by design, not bugs)
- Strings are not a supported type — the lexer has no string token.
- The `for`-loop step must re-assign the same variable used in `init_var`; there
  is no parser-level check enforcing this.
- Block-level variable scoping is not enforced at runtime (variables declared
  inside an `if`/`for`/`while` body are visible outside it).
