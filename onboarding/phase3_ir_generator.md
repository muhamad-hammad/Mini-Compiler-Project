# Phase 3 — IR Generator (Three-Address Code)

## What This Phase Covers

Phase 3 translates the semantically validated AST into an intermediate
representation (IR) called Three-Address Code (TAC). TAC is a flat list of simple
instructions — each with at most one operator and three operands — which is easy
to optimize and easy to lower to bytecode.

---

## What Was Implemented

### TAC Instruction (`TACInstr`, lines ~355–359)

```
TACInstr(op, a=None, b=None, c=None)
```

Fields have different meanings depending on `op`:

| op | a | b | c | Meaning |
|----|---|---|---|---------|
| `assign` | dest | value/src | — | `dest = src` |
| `+` `-` `*` `/` `%` | dest | left | right | `dest = left op right` |
| `<` `<=` `>` `>=` `==` `!=` `&&` `\|\|` | dest | left | right | comparison/logical |
| `unary-` `unary!` | dest | operand | — | unary negate / not |
| `label` | name | — | — | jump target |
| `goto` | label | — | — | unconditional jump |
| `ifFalseGoto` | cond | label | — | jump if cond == 0 |
| `param` | value | — | — | push argument before a call |
| `call` | result | func_name | nargs | call with nargs params |
| `ret` | value | — | — | return (value may be None) |
| `print` | value | — | — | print value |

### IRGenerator (`IRGenerator` class, lines ~361–432)

State carried during generation:
- `temp_count` — counter for fresh temporaries (`t0`, `t1`, …)
- `label_count` — counter for fresh labels (`L0`, `L1`, …)
- `code` — the growing list of `TACInstr` objects
- `current_func` — name of the function currently being compiled (for context)

#### Program layout — entry-point jump

When the source has function declarations, the generator emits:

```
goto __main__        ← skip all function bodies
label fib
  … fib body …
ret
label __main__       ← main code starts here
  … top-level stmts …
```

This ensures the VM (which always starts at instruction 0) runs the main code
and does not accidentally execute a function body on startup.

Without functions the `goto`/`__main__` wrapper is omitted entirely.

#### Control-flow patterns

**if / else**
```
ifFalseGoto cond Lelse
  … then branch …
goto Lend
label Lelse
  … else branch …
label Lend
```

**for loop**
```
assign i init
label Lstart
ifFalseGoto cond Lend
label Lbody
  … body …
  step assignment
goto Lstart
label Lend
```

**while loop**
```
label Lstart
ifFalseGoto cond Lend
  … body …
goto Lstart
label Lend
```

#### Function calls
For `y = fib(x)`:
```
param x          ← one param instruction per argument
call t0 fib 1   ← result stored in fresh temp
assign y t0
```

---

## Sample TAC output

Source:
```ns
func fib(n:int) -> int {
  if n <= 1 { return n; }
  ...
}
x = 10;
y = fib(x);
print(y);
```

Generated TAC (abbreviated):
```
000: goto __main__
001: label fib
002: <= t0 n 1
003: ifFalseGoto t0 L0
004: ret n
005: goto L1
006: label L0
007: label L1
  ...
0XX: ret b
0XX: ret              ← trailing ret for the whole function block
0YY: label __main__
0YY: assign x 10
0YY: param x
0YY: call t4 fib 1
0YY: assign y t4
0YY: print y
```

---

## What Comes Next

See `phase4_optimizer_codegen.md` — the TAC list is optimized and then lowered
to bytecode.

### Known quirks
- A trailing `ret` is always emitted after each function body even when the last
  statement is already a `return`. This generates a dead `RET` in the bytecode,
  but the VM never reaches it.
- `param` instructions are emitted left-to-right; the VM pops them right-to-left
  and reverses the list before binding — this is an agreed protocol between the
  bytecode generator and the VM.
