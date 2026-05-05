# Phase 4 — Optimizer & Bytecode Generator

## What This Phase Covers

Phase 4 takes the TAC list from Phase 3 and does two things:
1. **Optimize** it — reduce redundant or trivially computable instructions.
2. **Lower** it — translate each TAC instruction into bytecode for the stack VM.

At the end of this phase the compiler can generate and print bytecode, and a
basic VM can execute programs that have no function calls. Function call support
is stubbed and is the target of Phase 5.

---

## What Was Implemented

### Optimizer

#### Constant Folding (`constant_folding()`, lines ~435–458)

Iteratively scans the TAC list looking for binary arithmetic or comparison
instructions where **both operands are already literals**.

```
# Before
t0 = 2 + 3     →    t0 = 5
t1 = t0 * 4         (t0 is still a variable; cannot fold until t0 is resolved)
```

The loop repeats until no instruction was folded in a full pass. This handles
chains:
```
t0 = 2 + 3   →  t0 = 5
t1 = t0 * 4  →  (second pass) t1 = 20   (after t0 was replaced by 5)
```

Supported ops: `+ - * / % < <= > >= == !=`  
Division/modulo by zero produces `0` safely instead of crashing.

#### Dead Code Elimination (`dead_code_elim()`, lines ~460–480)

Single-pass scan:
1. Build a `used` set — every variable name that appears as a *source* in any
   instruction.
2. Remove any `assign` instruction whose destination is a **temporary** (`t…`)
   that is not in `used`.

Named variables (user-defined, not starting with `t`) are always kept because
they may carry side-effectful meaning.

Example:
```
t0 = 5        ← removed (t0 never read after constant folding replaced it)
t1 = t0 + 1   ← kept (t1 is read later)
```

---

### Bytecode Generator (`tac_to_bytecode()`, lines ~483–542)

Linear scan: one TAC instruction → one or more bytecode tuples.

#### Bytecode instruction set

| Instruction | Args | Stack effect | Description |
|-------------|------|-------------|-------------|
| `PUSH_CONST` | value | +1 | push literal |
| `LOAD` | name | +1 | push variable value |
| `STORE` | name | −1 | pop → variable |
| `ADD SUB MUL DIV MOD` | — | −1 | pop two, push result |
| `LT LE GT GE EQ NE` | — | −1 | pop two, push 0/1 |
| `AND OR` | — | −1 | logical |
| `NEG NOT` | — | 0 | unary |
| `LABEL` | name | 0 | jump target (no-op at runtime) |
| `JMP` | label | 0 | unconditional jump |
| `JZ` | label | −1 | pop; jump if zero |
| `PRINT` | — | −1 | pop and print |
| `RET` | — | varies | return / exit |
| `CALL` | name, nargs | varies | call function (Phase 5 handles execution) |

#### TAC → Bytecode translation examples

`assign x 10`
```
PUSH_CONST 10
STORE x
```

`+ t0 a b`
```
LOAD a
LOAD b
ADD
STORE t0
```

`ifFalseGoto t0 L3`
```
LOAD t0
JZ L3
```

`param x` (argument push)
```
LOAD x
```

`call t4 fib 1`
```
CALL fib 1
STORE t4
```

---

## All passing tests (after Phase 5)

```
python compiler.py run examples/simple_test.ns      → 1
python compiler.py run examples/fib_simple.ns       → 55
python compiler.py run examples/sum_test.ns         → 15
python compiler.py run examples/constfold_test.ns   → 14
python compiler.py run examples/while_test.ns       → 15
python compiler.py run examples/test_fib.ns         → 55
```

The `CALL` bytecode instruction emitted here is fully handled by the VM added
in Phase 5. See `phase5_virtual_machine.md` for how function calls are executed.

---

## What Comes Next

See `phase5_virtual_machine.md` — the VM is extended with a call stack,
frame-local variable scoping, a working `CALL` handler, and a fixed `RET`.

### Known limitations
- No short-circuit evaluation for `&&` / `||` — both sides are always evaluated.
- No common subexpression elimination (CSE) or loop optimizations beyond what
  constant folding and dead code elimination already handle.
