# Phase 5 — Virtual Machine (Call Stack & Function Execution)

## What This Phase Covers

Phase 5 completes the compiler by making the VM actually execute function calls.
It also fixes a while-loop IR bug discovered during testing. After this phase
every language feature works end-to-end.

---

## What Was Implemented

### VMFrame (`VMFrame` class, lines ~544–548)

Represents one activation record on the call stack.

```python
class VMFrame:
    func_name   # name of the called function (for debugging)
    return_addr # bytecode index to resume after RET
    locals      # dict: param_name → value, plus any temps/vars written inside the function
```

Locals are pre-populated from parameter names and argument values:
```python
self.locals = dict(zip(param_names, param_vals))
```

### VM updates (`VM` class, lines ~551–621)

#### New state
- `call_stack` — list of `VMFrame`; empty means we're in top-level code.
- `func_params` — dict mapping `func_name → [param_name, …]`, passed in at
  construction time from `compile_source()`.

#### LOAD — checks locals first
```
if call_stack is non-empty and name is in top frame's locals:
    push frame.locals[name]
else:
    push self.vars.get(name, 0)   ← global fallback
```

#### STORE — writes to locals inside a function
```
if call_stack is non-empty:
    frame.locals[name] = value    ← stays in this frame, never leaks to globals
else:
    self.vars[name] = value
```

#### CALL handler
```
1. Pop nargs values off the stack (they were pushed by LOAD from param instructions).
2. Reverse the list (they were pushed left-to-right, must bind left-to-right).
3. Look up param_names = func_params[func_name].
4. Create VMFrame(func_name, current_ip, param_names, args).
5. Push frame onto call_stack.
6. Set ip = labels[func_name].   ← jump into function body
```

#### RET handler (fixed)
```
if call_stack is non-empty:
    frame = call_stack.pop()
    return_val = stack.pop()      ← function's return value (top of stack)
    ip = frame.return_addr        ← resume after the CALL instruction
    stack.append(return_val)      ← leave result for STORE to consume
else:
    return                        ← top-level exit
```

#### func_params extraction in `compile_source()`
After bytecode generation, `compile_source()` walks the AST one more time to
collect every `FuncDecl`'s parameter names in order:
```python
func_params[decl.name] = [pname for pname, ptype in decl.params]
# Example: {'fib': ['n']}
```
This dict is stored in the compiled result and passed to `VM(bytecode, func_params)`.

---

### While-loop IR bug fix (`IRGenerator.gen()`, lines ~409–418)

The old code had `goto` and `label` chained with semicolons on the same line as
`for s in node.body:`, making Python treat them as part of the loop body. They
were emitted once per statement instead of once after all statements.

Fixed by breaking onto separate lines with proper indentation:
```python
for s in node.body:
    self.gen(s)
self.emit(TACInstr('goto', start))
self.emit(TACInstr('label', end))
```

---

## All passing tests after Phase 5

```
python compiler.py run examples/simple_test.ns      → 1
python compiler.py run examples/fib_simple.ns       → 55   (loop, no functions)
python compiler.py run examples/sum_test.ns         → 15   (for loop)
python compiler.py run examples/while_test.ns       → 15   (while loop)
python compiler.py run examples/test_fib.ns         → 55   (function call)
python compiler.py run examples/constfold_test.ns   → 14   (optimizer)
```

---

## What Is Yet to Be Implemented

The compiler is functionally complete for the current language subset. The items
below are enhancements for future versions:

### Language features
| Feature | Notes |
|---------|-------|
| Recursion depth limit | Deep recursion grows `call_stack` unboundedly; add a max-depth check |
| Arrays | `int[]` type, index expressions, `arr[i]` in LOAD/STORE |
| String literals | Lexer and VM would need string support |
| Input (`read`) | Counterpart to `print`; read a value from stdin |
| Multiple return values | Would require tuple support or out-parameters |

### Compiler quality
| Feature | Notes |
|---------|-------|
| Error recovery | Parser stops at first error; could collect and continue |
| Better error messages | Include function name in semantic errors |
| All-paths-return check | Warn when a non-void function may not return |
| Short-circuit `&&` / `\|\|` | Currently always evaluates both sides |
| Common subexpression elimination (CSE) | More advanced optimizer pass |
| Loop unrolling | For constant-bound loops |

### Tooling
| Feature | Notes |
|---------|-------|
| REPL | Interactive read-eval-print loop |
| Debugger | Step through bytecode, inspect stack/variables |
| Module system | `import` another `.ns` file |
| Better CLI output | `--quiet` flag to suppress TAC/bytecode dumps |
