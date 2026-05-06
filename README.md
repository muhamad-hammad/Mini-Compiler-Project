# NumScript Mini Compiler

A single-file compiler for **NumScript** — a small, statically-typed language that supports variables, arithmetic, control flow, and functions. Built in Python as part of a Compiler Construction course project.

---

## Pipeline

```
Source (.ns)  →  Lexer  →  Parser  →  Semantic Analyzer  →  IR Generator  →  Optimizer  →  Bytecode Generator  →  VM
```

| Phase | Component | Description |
|-------|-----------|-------------|
| 1 | Lexer + Parser | Regex tokenizer → Recursive-descent parser → AST |
| 2 | Semantic Analyzer | Type checking, symbol tables, scope chains |
| 3 | IR Generator | AST → Three-Address Code (TAC) |
| 4 | Optimizer + Codegen | Constant folding, dead code elimination → Bytecode |
| 5 | Virtual Machine | Stack-based VM with call stack for function execution |

All five phases live in a single file: `compiler.py`.

---

## Language Features

- **Types**: `int`, `float`
- **Control flow**: `if / else`, `for`, `while`
- **Functions**: declaration, parameters, return values, recursive calls
- **Operators**: `+`, `-`, `*`, `/`, `%`, `<`, `<=`, `>`, `>=`, `==`, `!=`, `&&`, `||`, unary `-` and `!`
- **Built-in**: `print(expr)`

### Syntax notes

```ns
// Variable assignment (type is inferred)
x = 42;
pi = 3.14;

// Function declaration
func add(a: int, b: int) -> int {
    return a + b;
}

// If / else (no parentheses around condition)
if x > 0 {
    print(x);
} else {
    print(0);
}

// For loop: init; condition; step (all three required)
for i = 0; i < 10; i = i + 1 {
    print(i);
}

// While loop
while x > 0 {
    x = x - 1;
}

// Function call
result = add(3, 4);
print(result);
```

### Recursive example

```ns
func fib(n: int) -> int {
    if n <= 1 { return n; }
    return fib(n - 1) + fib(n - 2);
}

x = 10;
print(fib(x));
```

---

## Requirements

- Python 3.8+
- No external dependencies — standard library only

---

## Usage

The compiler has four sub-commands:

### `run` — compile and execute a source file

```bash
python compiler.py run <file.ns>
```

Runs the full pipeline and prints the Three-Address Code (TAC), bytecode, and final VM output.

```
$ python compiler.py run examples/test_fib.ns
--- TAC ---
000: goto __main__
...
--- Bytecode ---
000: ('JMP', '__main__')
...
--- VM Output ---
55
```

### `compile` — compile to a bytecode file

```bash
python compiler.py compile <file.ns> -o out.byte
```

Saves bytecode as JSON to `out.byte` (default) or a path supplied via `-o`.

```bash
python compiler.py compile examples/sum_test.ns -o sum.byte
```

### `vm` — execute a pre-compiled bytecode file

```bash
python compiler.py vm <file.byte>
```

Runs a `.byte` file produced by `compile` directly in the VM, skipping all front-end phases.

```bash
python compiler.py vm sum.byte
```

### `example` — print a built-in example

```bash
python compiler.py example [name]
```

Prints one of three built-in example programs to stdout. Available names:

| Name | Description |
|------|-------------|
| `fib` | Iterative Fibonacci (default) |
| `constfold` | Constant-folding demo |
| `sumloop` | For-loop sum |

```bash
# Print the fib example then run it directly
python compiler.py example fib > my_fib.ns
python compiler.py run my_fib.ns
```

---

## Project Structure

```
Mini Compiler Project/
├── compiler.py              # Entire compiler pipeline (~660 lines)
├── examples/                # Sample .ns source programs
│   ├── simple_test.ns
│   ├── fib_simple.ns
│   ├── sum_test.ns
│   ├── test_fib.ns
│   ├── while_test.ns
│   └── constfold_test.ns
├── outputs/                 # Expected output for each example
├── onboarding/              # Per-phase documentation
│   ├── phase1_lexer_parser.md
│   ├── phase2_semantic_analyzer.md
│   ├── phase3_ir_generator.md
│   ├── phase4_optimizer_codegen.md
│   └── phase5_virtual_machine.md
├── design_artifacts/        # DFA diagrams, parse trees, symbol table diagrams
└── docs/                    # Project proposal, report, reflection (PDFs)
```

---

## Test Cases

| File | Expected Output |
|------|----------------|
| `simple_test.ns` | `1` |
| `fib_simple.ns` | `55` (loop-based Fibonacci) |
| `sum_test.ns` | `15` (for loop sum) |
| `while_test.ns` | `15` (while loop sum) |
| `test_fib.ns` | `55` (recursive function call) |
| `constfold_test.ns` | `14` (constant folding optimizer) |

### Error Handling

Programs that intentionally fail at each compiler phase. Each file in `examples/errors/` triggers a different error; the expected error message is recorded in `outputs/errors/<name>.txt`.

| File | Phase | Error |
|------|-------|-------|
| `examples/errors/lex_error.ns` | Lexer | `Unexpected '@' at 2:7` |
| `examples/errors/parse_error.ns` | Parser | `Expected ; at 2:1, got PRINT(print)` |
| `examples/errors/undefined_var.ns` | Semantic | `Undeclared variable y` |
| `examples/errors/type_error.ns` | Semantic | `Type mismatch assigning float to int variable x` |
