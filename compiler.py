#!/usr/bin/env python3
"""
CalcScript / NumScript mini-compiler (single-file)
- Lexer (regex-based)
- Recursive-descent parser -> AST
- Semantic analysis (symbol tables, type checking)
- IR (three-address code) generation
- Optimizations: constant folding, dead code elimination
- Bytecode generation (stack VM)
- Tiny VM to execute bytecode

Usage:
    python compiler.py run examples/fib.ns
    python compiler.py compile examples/fib.ns -o out.byte
    python compiler.py vm out.byte
"""

import re, sys, argparse, textwrap, json, io, contextlib
from collections import namedtuple, deque

# ------------------ LEXER ------------------
Token = namedtuple('Token', ['type', 'value', 'line', 'col'])

TOKEN_SPEC = [
    ('FLOAT',   r'\d+\.\d+'),
    ('INT',     r'\d+'),
    ('ID',      r'[A-Za-z_][A-Za-z0-9_]*'),
    ('ARROW',   r'->'),
    ('OP',      r'==|!=|<=|>=|\|\||&&|[+\-*/%<>=!:]'),
    ('SKIP',    r'[ \t]+'),
    ('NEWLINE', r'\n'),
    ('COMMENT', r'//[^\n]*'),
    ('SYMBOL',  r'[(),;{}]'),
    ('MISMATCH',r'.'),
]

master_pat = re.compile('|'.join('(?P<%s>%s)' % pair for pair in TOKEN_SPEC))
KEYWORDS = {'func', 'return', 'if', 'else', 'for', 'while', 'print', 'int', 'float'}

def lex(code):
    line_num = 1
    line_start = 0
    for mo in master_pat.finditer(code):
        kind = mo.lastgroup
        value = mo.group()
        col = mo.start() - line_start + 1
        if kind == 'NEWLINE':
            line_num += 1
            line_start = mo.end()
            continue
        elif kind == 'SKIP' or kind == 'COMMENT':
            continue
        elif kind == 'ID' and value in KEYWORDS:
            yield Token(value.upper(), value, line_num, col)
        elif kind == 'ID':
            yield Token('ID', value, line_num, col)
        elif kind == 'INT':
            yield Token('INT', int(value), line_num, col)
        elif kind == 'FLOAT':
            yield Token('FLOAT', float(value), line_num, col)
        elif kind == 'SYMBOL':
            yield Token(value, value, line_num, col)
        elif kind == 'ARROW':
            yield Token('ARROW', '->', line_num, col)
        elif kind == 'OP':
            yield Token('OP', value, line_num, col)
        elif kind == 'MISMATCH':
            raise SyntaxError(f'Unexpected {value!r} at {line_num}:{col}')
    yield Token('EOF', '', line_num, 0)

# ------------------ AST NODES ------------------
class Node: pass
class Program(Node):
    def __init__(self, decls): self.decls = decls
class FuncDecl(Node):
    def __init__(self, name, params, ret_type, body):
        self.name = name; self.params = params; self.ret_type = ret_type; self.body = body
class VarAssign(Node):
    def __init__(self, name, expr): self.name = name; self.expr = expr
class IfStmt(Node):
    def __init__(self, cond, then_stmts, else_stmts): self.cond = cond; self.then_stmts = then_stmts; self.else_stmts = else_stmts
class ForStmt(Node):
    def __init__(self, init_var, init_expr, cond, step_assign, body):
        self.init_var = init_var; self.init_expr = init_expr; self.cond = cond; self.step_assign = step_assign; self.body = body
class WhileStmt(Node):
    def __init__(self, cond, body): self.cond = cond; self.body = body
class ReturnStmt(Node):
    def __init__(self, expr): self.expr = expr
class ExprStmt(Node):
    def __init__(self, expr): self.expr = expr
class PrintStmt(Node):
    def __init__(self, expr): self.expr = expr
class BinaryOp(Node):
    def __init__(self, op, left, right): self.op = op; self.left = left; self.right = right
class UnaryOp(Node):
    def __init__(self, op, expr): self.op = op; self.expr = expr
class IntLiteral(Node):
    def __init__(self, value): self.value = int(value)
class FloatLiteral(Node):
    def __init__(self, value): self.value = float(value)
class VarRef(Node):
    def __init__(self, name): self.name = name
class FuncCall(Node):
    def __init__(self, name, args): self.name = name; self.args = args

# ------------------ PARSER ------------------
class Parser:
    def __init__(self, tokens):
        self.tokens = deque(tokens); self._advance()
    def _advance(self):
        self.cur = self.tokens.popleft()
    def _accept(self, typ, val=None):
        if self.cur.type == typ or (val is not None and self.cur.value == val):
            v = self.cur; self._advance(); return v
        return None
    def _expect(self, typ, val=None):
        tok = self._accept(typ, val)
        if not tok:
            raise SyntaxError(f'Expected {typ}{" "+str(val) if val else ""} at {self.cur.line}:{self.cur.col}, got {self.cur.type}({self.cur.value})')
        return tok
    def parse(self):
        decls = []
        while self.cur.type != 'EOF':
            if self.cur.type == 'FUNC':
                decls.append(self.parse_func())
            else:
                decls.append(self.parse_stmt())
        return Program(decls)
    def parse_func(self):
        self._expect('FUNC')
        name = self._expect('ID').value
        self._expect('(')
        params = []
        if self.cur.type != ')':
            while True:
                pid = self._expect('ID').value
                self._expect('OP', ':')
                if self.cur.type in ('INT', 'FLOAT'):  # Accept type keywords
                    ptype = self.cur.value
                    self._advance()
                else:
                    ptype = self._expect('ID').value
                params.append((pid, ptype))
                if not self._accept(','): break
        self._expect(')')
        ret_type = None
        if self._accept('ARROW'):
            if self.cur.type in ('INT', 'FLOAT'):  # Accept type keywords
                ret_type = self.cur.value
                self._advance()
            else:
                ret_type = self._expect('ID').value
        self._expect('{')
        body = []
        while self.cur.type != '}':
            body.append(self.parse_stmt())
        self._expect('}')
        return FuncDecl(name, params, ret_type, body)
    def parse_stmt(self):
        if self.cur.type == 'ID':
            name = self._expect('ID').value
            if self._accept('OP', '='):
                expr = self.parse_expr(); self._expect(';'); return VarAssign(name, expr)
            elif self._accept('('):
                args = []
                if self.cur.type != ')':
                    args.append(self.parse_expr())
                    while self._accept(','): args.append(self.parse_expr())
                self._expect(')'); self._expect(';'); return ExprStmt(FuncCall(name,args))
            else:
                raise SyntaxError(f'Invalid statement starting with ID at {self.cur.line}:{self.cur.col}')
        elif self.cur.type == 'IF': return self.parse_if()
        elif self.cur.type == 'FOR': return self.parse_for()
        elif self.cur.type == 'WHILE': return self.parse_while()
        elif self.cur.type == 'RETURN':
            self._expect('RETURN'); expr=None
            if self.cur.type != ';': expr=self.parse_expr()
            self._expect(';'); return ReturnStmt(expr)
        elif self.cur.type == 'PRINT':
            self._expect('PRINT'); self._expect('('); expr=self.parse_expr(); self._expect(')'); self._expect(';'); return PrintStmt(expr)
        elif self.cur.type == ';':
            self._expect(';'); return ExprStmt(IntLiteral(0))
        else:
            expr = self.parse_expr(); self._expect(';'); return ExprStmt(expr)
    def parse_if(self):
        self._expect('IF'); cond = self.parse_expr(); self._expect('{')
        then_stmts=[]; 
        while self.cur.type!= '}': then_stmts.append(self.parse_stmt())
        self._expect('}')
        else_stmts=[]
        if self._accept('ELSE'): 
            self._expect('{')
            while self.cur.type!='}': else_stmts.append(self.parse_stmt())
            self._expect('}')
        return IfStmt(cond, then_stmts, else_stmts)
    def parse_for(self):
        self._expect('FOR'); init_name=self._expect('ID').value; self._expect('OP','=')
        init_expr=self.parse_expr(); self._expect(';'); cond=self.parse_expr(); self._expect(';')
        step_name=self._expect('ID').value; self._expect('OP','='); step_expr=self.parse_expr()
        self._expect('{'); body=[]
        while self.cur.type!='}': body.append(self.parse_stmt())
        self._expect('}'); return ForStmt(init_name, init_expr, cond, VarAssign(step_name, step_expr), body)
    def parse_while(self):
        self._expect('WHILE'); cond=self.parse_expr(); self._expect('{'); body=[]
        while self.cur.type!='}': body.append(self.parse_stmt())
        self._expect('}'); return WhileStmt(cond, body)
    def parse_expr(self): return self.parse_logical_or()
    def parse_logical_or(self):
        node=self.parse_logical_and()
        while self.cur.type=='OP' and self.cur.value=='||':
            op=self.cur.value; self._advance(); right=self.parse_logical_and(); node=BinaryOp(op,node,right)
        return node
    def parse_logical_and(self):
        node=self.parse_equality()
        while self.cur.type=='OP' and self.cur.value=='&&':
            op=self.cur.value; self._advance(); right=self.parse_equality(); node=BinaryOp(op,node,right)
        return node
    def parse_equality(self):
        node=self.parse_relational()
        while self.cur.type=='OP' and self.cur.value in ('==','!='):
            op=self.cur.value; self._advance(); right=self.parse_relational(); node=BinaryOp(op,node,right)
        return node
    def parse_relational(self):
        node=self.parse_additive()
        while self.cur.type=='OP' and self.cur.value in ('<','<=','>','>='):
            op=self.cur.value; self._advance(); right=self.parse_additive(); node=BinaryOp(op,node,right)
        return node
    def parse_additive(self):
        node=self.parse_multiplicative()
        while self.cur.type=='OP' and self.cur.value in ('+','-'):
            op=self.cur.value; self._advance(); right=self.parse_multiplicative(); node=BinaryOp(op,node,right)
        return node
    def parse_multiplicative(self):
        node=self.parse_unary()
        while self.cur.type=='OP' and self.cur.value in ('*','/','%'):
            op=self.cur.value; self._advance(); right=self.parse_unary(); node=BinaryOp(op,node,right)
        return node
    def parse_unary(self):
        if self.cur.type=='OP' and self.cur.value in ('-','!'):
            op=self.cur.value; self._advance(); expr=self.parse_unary(); return UnaryOp(op,expr)
        return self.parse_primary()
    def parse_primary(self):
        if self.cur.type=='INT': val=self.cur.value; self._advance(); return IntLiteral(val)
        if self.cur.type=='FLOAT': val=self.cur.value; self._advance(); return FloatLiteral(val)
        if self.cur.type=='ID':
            name=self._expect('ID').value
            if self._accept('('):
                args=[]
                if self.cur.type!=')':
                    args.append(self.parse_expr())
                    while self._accept(','): args.append(self.parse_expr())
                self._expect(')'); return FuncCall(name,args)
            return VarRef(name)
        if self._accept('('):
            expr=self.parse_expr(); self._expect(')'); return expr
        raise SyntaxError(f'Unexpected token {self.cur.type}({self.cur.value}) at parse_primary')

# ------------------ SEMANTICS ------------------
class SymbolTable:
    def __init__(self, parent=None):
        self.parent = parent; self.table = {}
    def declare(self, name, kind, typ=None, attrs=None):
        if name in self.table: raise Exception(f'Redeclaration of {name}')
        self.table[name]=(kind,typ,attrs or {}); return self.table[name]
    def lookup(self,name):
        if name in self.table: return self.table[name]
        if self.parent: return self.parent.lookup(name)
        return None

class SemanticAnalyzer:
    def __init__(self, ast):
        self.ast = ast; self.global_sym = SymbolTable()
        self.global_sym.declare('print','func',('void',['any']),{'builtin':True})
    def analyze(self):
        for d in self.ast.decls:
            if isinstance(d, FuncDecl):
                if self.global_sym.lookup(d.name): raise Exception(f'Function {d.name} already declared')
                param_types=[ptype for (_,ptype) in d.params]; ret=d.ret_type or 'void'
                self.global_sym.declare(d.name,'func',(ret,param_types),{})
        for d in self.ast.decls:
            if isinstance(d, FuncDecl): self.analyze_func(d)
            else: self.analyze_stmt(d,self.global_sym)
    def analyze_func(self,func):
        sym=SymbolTable(parent=self.global_sym)
        for (pname,ptype) in func.params: sym.declare(pname,'var',ptype)
        for s in func.body: self.analyze_stmt(s,sym)
    def analyze_stmt(self,stmt,sym):
        if isinstance(stmt,VarAssign):
            typ=self.analyze_expr(stmt.expr,sym)
            existing=sym.lookup(stmt.name)
            if existing is None:
                sym.declare(stmt.name,'var',typ)
            else:
                kind,declared_type,attrs=sym.lookup(stmt.name)
                if declared_type!=typ:
                    if declared_type=='float' and typ=='int': pass
                    else: raise Exception(f'Type mismatch assigning {typ} to {declared_type} variable {stmt.name}')
        elif isinstance(stmt,IfStmt):
            t=self.analyze_expr(stmt.cond,sym)
            for s in stmt.then_stmts: self.analyze_stmt(s,SymbolTable(parent=sym))
            for s in stmt.else_stmts: self.analyze_stmt(s,SymbolTable(parent=sym))
        elif isinstance(stmt,ForStmt):
            tinit=self.analyze_expr(stmt.init_expr,sym)
            sym.declare(stmt.init_var,'var',tinit)
            tcond=self.analyze_expr(stmt.cond,sym)
            if tcond not in ('int','float'): raise Exception('Loop condition must be numeric')
            body_scope=SymbolTable(parent=sym)
            self.analyze_stmt(stmt.step_assign,body_scope)
            for s in stmt.body: self.analyze_stmt(s,body_scope)
        elif isinstance(stmt,WhileStmt):
            tcond=self.analyze_expr(stmt.cond,sym)
            for s in stmt.body: self.analyze_stmt(s,SymbolTable(parent=sym))
        elif isinstance(stmt,ReturnStmt):
            if stmt.expr: self.analyze_expr(stmt.expr,sym)
        elif isinstance(stmt,ExprStmt):
            self.analyze_expr(stmt.expr,sym)
        elif isinstance(stmt,PrintStmt):
            self.analyze_expr(stmt.expr,sym)
        else:
            raise Exception(f'Unhandled stmt type in semantic analysis: {type(stmt)}')
    def analyze_expr(self,expr,sym):
        if isinstance(expr,IntLiteral): return 'int'
        if isinstance(expr,FloatLiteral): return 'float'
        if isinstance(expr,VarRef):
            res=sym.lookup(expr.name)
            if not res: raise Exception(f'Undeclared variable {expr.name}')
            return res[1]
        if isinstance(expr,UnaryOp):
            t=self.analyze_expr(expr.expr,sym)
            if expr.op=='-' and t in ('int','float'): return t
            if expr.op=='!' and t in ('int',): return 'int'
            raise Exception(f'Invalid unary op {expr.op} for type {t}')
        if isinstance(expr,BinaryOp):
            lt=self.analyze_expr(expr.left,sym); rt=self.analyze_expr(expr.right,sym)
            if expr.op in ('+','-','*','/','%'):
                if lt=='float' or rt=='float': return 'float'
                return 'int'
            if expr.op in ('<','<=','>','>=','==','!='): return 'int'
            if expr.op in ('&&','||'): return 'int'
            raise Exception(f'Unknown binary op {expr.op}')
        if isinstance(expr,FuncCall):
            entry=self.global_sym.lookup(expr.name) or sym.lookup(expr.name)
            if not entry: raise Exception(f'Undefined function {expr.name}')
            kind,typ,attrs=entry
            if kind!='func': raise Exception(f'{expr.name} is not a function')
            expected_ret, expected_params = typ
            if len(expected_params)!=len(expr.args):
                if expr.name=='print': return 'void'
                raise Exception(f'Function {expr.name} expects {len(expected_params)} args, got {len(expr.args)}')
            for arg_expr in expr.args: self.analyze_expr(arg_expr,sym)
            return expected_ret
        raise Exception(f'Unhandled expr type in semantic analysis: {type(expr)}')

# ------------------ IR (TAC) ------------------
class TACInstr:
    def __init__(self, op, a=None, b=None, c=None): self.op=op; self.a=a; self.b=b; self.c=c
    def __repr__(self):
        parts=[self.op, str(self.a) if self.a is not None else '', str(self.b) if self.b is not None else '', str(self.c) if self.c is not None else '']
        return ' '.join([p for p in parts if p!=''])

class IRGenerator:
    def __init__(self): self.temp_count=0; self.label_count=0; self.code=[]; self.current_func=None
    def new_temp(self): t=f't{self.temp_count}'; self.temp_count+=1; return t
    def new_label(self): l=f'L{self.label_count}'; self.label_count+=1; return l
    def gen(self,node):
        if isinstance(node, Program):
            func_decls = [d for d in node.decls if isinstance(d, FuncDecl)]
            main_stmts = [d for d in node.decls if not isinstance(d, FuncDecl)]

            if func_decls:
                self.emit(TACInstr('goto', '__main__'))

            for d in func_decls:
                self.current_func = d.name
                self.emit(TACInstr('label', d.name))
                for stmt in d.body:
                    self.gen(stmt)
                self.emit(TACInstr('ret', None))

            if func_decls:
                self.emit(TACInstr('label', '__main__'))
            for stmt in main_stmts:
                self.gen(stmt)
        elif isinstance(node,VarAssign):
            rhs=self.gen(node.expr); self.emit(TACInstr('assign',node.name,rhs)); return node.name
        elif isinstance(node,ExprStmt):
            return self.gen(node.expr)
        elif isinstance(node,PrintStmt):
            val=self.gen(node.expr); self.emit(TACInstr('print',val))
        elif isinstance(node,ReturnStmt):
            val=None
            if node.expr: val=self.gen(node.expr)
            self.emit(TACInstr('ret',val))
        elif isinstance(node,IfStmt):
            lelse=self.new_label(); lend=self.new_label(); cond=self.gen(node.cond)
            self.emit(TACInstr('ifFalseGoto',cond,lelse))
            for s in node.then_stmts: self.gen(s)
            self.emit(TACInstr('goto',lend)); self.emit(TACInstr('label',lelse))
            for s in node.else_stmts: self.gen(s)
            self.emit(TACInstr('label',lend))
        elif isinstance(node,ForStmt):
            self.emit(TACInstr('assign',node.init_var,self.gen(node.init_expr)))
            start=self.new_label(); body=self.new_label(); end=self.new_label()
            self.emit(TACInstr('label',start))
            condtemp=self.gen(node.cond); self.emit(TACInstr('ifFalseGoto',condtemp,end))
            self.emit(TACInstr('label',body))
            for s in node.body: self.gen(s)
            self.gen(node.step_assign); self.emit(TACInstr('goto',start)); self.emit(TACInstr('label',end))
        elif isinstance(node, WhileStmt):
            start = self.new_label()
            end = self.new_label()
            self.emit(TACInstr('label', start))
            cond = self.gen(node.cond)
            self.emit(TACInstr('ifFalseGoto', cond, end))
            for s in node.body:
                self.gen(s)
            self.emit(TACInstr('goto', start))
            self.emit(TACInstr('label', end))
        elif isinstance(node,BinaryOp):
            left=self.gen(node.left); right=self.gen(node.right)
            t=self.new_temp(); self.emit(TACInstr(node.op,t,left,right)); return t
        elif isinstance(node,UnaryOp):
            v=self.gen(node.expr); t=self.new_temp(); self.emit(TACInstr('unary'+node.op,t,v)); return t
        elif isinstance(node,IntLiteral): return node.value
        elif isinstance(node,FloatLiteral): return node.value
        elif isinstance(node,VarRef): return node.name
        elif isinstance(node,FuncCall):
            for arg in node.args:
                av=self.gen(arg); self.emit(TACInstr('param',av))
            r=self.new_temp(); self.emit(TACInstr('call',r,node.name,len(node.args))); return r
        else: raise Exception(f'IR gen: unhandled node {type(node)}')
    def emit(self,instr): self.code.append(instr)

# ------------------ OPTS ------------------
def constant_folding(tac):
    changed=True
    while changed:
        changed=False
        new_code=[]
        for instr in tac:
            if instr.op in ('+','-','*','/','%','<','<=','>','>=','==','!='):
                a=instr.b; b=instr.c
                if isinstance(a,(int,float)) and isinstance(b,(int,float)):
                    if instr.op=='+': val=a+b
                    elif instr.op=='-': val=a-b
                    elif instr.op=='*': val=a*b
                    elif instr.op=='/': val=a/b if b != 0 else 0
                    elif instr.op=='%': val=a%b if b != 0 else 0
                    elif instr.op=='<': val=1 if a<b else 0
                    elif instr.op=='<=': val=1 if a<=b else 0
                    elif instr.op=='>': val=1 if a>b else 0
                    elif instr.op=='>=': val=1 if a>=b else 0
                    elif instr.op=='==': val=1 if a==b else 0
                    elif instr.op=='!=': val=1 if a!=b else 0
                    new_code.append(TACInstr('assign',instr.a,val)); changed=True; continue
            new_code.append(instr)
        tac=new_code
    return tac

def dead_code_elim(tac):
    used=set()
    for instr in tac:
        if instr.op in ('assign',):
            if isinstance(instr.b,str): used.add(instr.b)
            if isinstance(instr.c,str): used.add(instr.c)
        elif instr.op in ('+','-','*','/','%','<','<=','>','>=','==','!=','&&','||','unary-','unary!'):
            if isinstance(instr.b,str): used.add(instr.b)
            if isinstance(instr.c,str): used.add(instr.c)
        elif instr.op=='print':
            if isinstance(instr.a,str): used.add(instr.a)
        elif instr.op=='call':
            if isinstance(instr.a,str): used.add(instr.a)
    new=[]
    for instr in tac:
        if instr.op=='assign':
            target=instr.a
            if isinstance(target,str) and target.startswith('t') and target not in used:
                continue
        new.append(instr)
    return new

# ------------------ CODEGEN (bytecode) & VM ------------------
def tac_to_bytecode(tac):
    bytecode=[]
    for instr in tac:
        if instr.op=='label': bytecode.append(('LABEL',instr.a))
        elif instr.op=='assign':
            b=instr.b
            if isinstance(b,(int,float)): bytecode.append(('PUSH_CONST',b))
            else: bytecode.append(('LOAD',b))
            bytecode.append(('STORE',instr.a))
        elif instr.op in ('+','-','*','/','%','<','<=','>','>=','==','!=','&&','||'):
            left=instr.b; right=instr.c
            if isinstance(left,(int,float)): bytecode.append(('PUSH_CONST',left))
            else: bytecode.append(('LOAD',left))
            if isinstance(right,(int,float)): bytecode.append(('PUSH_CONST',right))
            else: bytecode.append(('LOAD',right))
            opmap={'+':'ADD','-':'SUB','*':'MUL','/':'DIV','%':'MOD',
                   '<':'LT','<=':'LE','>':'GT','>=':'GE','==':'EQ','!=':'NE',
                   '&&':'AND','||':'OR'}
            bytecode.append((opmap[instr.op],))
            bytecode.append(('STORE',instr.a))
        elif instr.op.startswith('unary'):
            op=instr.op[len('unary'):]
            v=instr.b
            if isinstance(v,(int,float)): bytecode.append(('PUSH_CONST',v))
            else: bytecode.append(('LOAD',v))
            if op=='-': bytecode.append(('NEG',))
            elif op=='!': bytecode.append(('NOT',))
            bytecode.append(('STORE',instr.a))
        elif instr.op=='ifFalseGoto':
            cond=instr.a; label=instr.b
            if isinstance(cond,(int,float)): bytecode.append(('PUSH_CONST',cond))
            else: bytecode.append(('LOAD',cond))
            bytecode.append(('JZ',label))
        elif instr.op=='goto': bytecode.append(('JMP',instr.a))
        elif instr.op=='print':
            v=instr.a
            if isinstance(v,(int,float)): bytecode.append(('PUSH_CONST',v))
            else: bytecode.append(('LOAD',v))
            bytecode.append(('PRINT',))
        elif instr.op == 'param':
            v = instr.a
            if isinstance(v, (int, float)):
                bytecode.append(('PUSH_CONST', v))
            else:
                bytecode.append(('LOAD', v))

        elif instr.op == 'call':
            rtemp = instr.a; name = instr.b; nargs = instr.c
            if name == 'print':
                bytecode.append(('PRINT',))
            else:
                bytecode.append(('CALL', name, nargs))
                bytecode.append(('STORE', rtemp))
        elif instr.op=='ret':
            if instr.a is not None:
                if isinstance(instr.a,(int,float)): bytecode.append(('PUSH_CONST',instr.a))
                else: bytecode.append(('LOAD',instr.a))
            bytecode.append(('RET',))
        else: pass
    return bytecode

class VMFrame:
    def __init__(self, func_name, return_addr, param_names, param_vals):
        self.func_name = func_name
        self.return_addr = return_addr
        self.locals = dict(zip(param_names, param_vals))


class VM:
    def __init__(self, bytecode, func_params=None):
        self.bytecode = bytecode
        self.labels = {}
        self.ip = 0
        self.stack = []
        self.vars = {}
        self.call_stack = []
        self.func_params = func_params or {}
        self._index_labels()
    def _index_labels(self):
        for i,instr in enumerate(self.bytecode):
            if instr[0]=='LABEL': self.labels[instr[1]]=i
    def run(self):
        while self.ip < len(self.bytecode):
            instr=self.bytecode[self.ip]; self.ip+=1; op=instr[0]
            if op=='PUSH_CONST': self.stack.append(instr[1])
            elif op == 'LOAD':
                name = instr[1]
                if self.call_stack and name in self.call_stack[-1].locals:
                    self.stack.append(self.call_stack[-1].locals[name])
                else:
                    self.stack.append(self.vars.get(name, 0))
            elif op == 'STORE':
                name = instr[1]
                val = self.stack.pop()
                if self.call_stack:
                    self.call_stack[-1].locals[name] = val
                else:
                    self.vars[name] = val
            elif op=='ADD': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(a+b)
            elif op=='SUB': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(a-b)
            elif op=='MUL': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(a*b)
            elif op=='DIV': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(a/b)
            elif op=='MOD': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(a%b)
            elif op=='LT': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(1 if a<b else 0)
            elif op=='LE': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(1 if a<=b else 0)
            elif op=='GT': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(1 if a>b else 0)
            elif op=='GE': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(1 if a>=b else 0)
            elif op=='EQ': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(1 if a==b else 0)
            elif op=='NE': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(1 if a!=b else 0)
            elif op=='AND': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(1 if a and b else 0)
            elif op=='OR': b=self.stack.pop(); a=self.stack.pop(); self.stack.append(1 if a or b else 0)
            elif op == 'CALL':
                func_name = instr[1]
                nargs = instr[2]
                args = []
                for _ in range(nargs):
                    args.append(self.stack.pop())
                args.reverse()
                param_names = self.func_params.get(func_name, [])
                frame = VMFrame(func_name, self.ip, param_names, args)
                self.call_stack.append(frame)
                self.ip = self.labels[func_name]
            elif op=='NEG': a=self.stack.pop(); self.stack.append(-a)
            elif op=='NOT': a=self.stack.pop(); self.stack.append(0 if a else 1)
            elif op=='JMP': self.ip=self.labels[instr[1]]
            elif op=='JZ': 
                v=self.stack.pop()
                if not v: self.ip=self.labels[instr[1]]
            elif op=='PRINT': v=self.stack.pop(); print(v)
            elif op == 'RET':
                if self.call_stack:
                    frame = self.call_stack.pop()
                    return_val = self.stack.pop() if self.stack else 0
                    self.ip = frame.return_addr
                    self.stack.append(return_val)
                else:
                    return
            elif op=='LABEL': pass
            else: raise Exception(f'Unknown bytecode op {op}')

# ------------------ UTIL ------------------
def print_tac(tac):
    for i,instr in enumerate(tac): print(f'{i:03}: {instr}')
def print_bytecode(bc):
    for i,instr in enumerate(bc): print(f'{i:03}: {instr}')

# ------------------ COMPILE PIPELINE ------------------
def compile_source(source):
    tokens=list(lex(source)); parser=Parser(tokens); ast=parser.parse()
    sem=SemanticAnalyzer(ast); sem.analyze()
    irgen=IRGenerator(); irgen.gen(ast); tac=irgen.code
    tac=constant_folding(tac); tac=dead_code_elim(tac)
    bytecode=tac_to_bytecode(tac)
    func_params = {}
    for decl in ast.decls:
        if isinstance(decl, FuncDecl):
            func_params[decl.name] = [pname for pname, ptype in decl.params]
    return {'ast': ast, 'tac': tac, 'bytecode': bytecode, 'func_params': func_params}

# ------------------ EXAMPLES ------------------
EXAMPLES = {
    'fib': textwrap.dedent("""
        func fib(n:int) -> int {
          if n <= 1 { return n; }
          a = 0;
          b = 1;
          for i = 2; i <= n; i = i + 1 {
            t = a + b;
            a = b;
            b = t;
          }
          return b;
        }
        x = 10;
        y = fib(x);
        print(y);
    """),
    'constfold': textwrap.dedent("""
        func main() {
          x = 2 * (3 + 4);
          y = x + 0;
          print(y);
        }
    """),
    'sumloop': textwrap.dedent("""
        func main() {
          sum = 0;
          for i = 1; i <= 5; i = i + 1 {
            sum = sum + i;
          }
          print(sum);
        }
    """)
}

# ------------------ CLI ------------------
KNOWN_ACTIONS = {'run','compile','vm','example'}

def _run_with_dumps(compiled):
    print('--- TAC ---'); print_tac(compiled['tac'])
    print('--- Bytecode ---'); print_bytecode(compiled['bytecode'])
    print('--- VM Output ---'); VM(compiled['bytecode'], compiled.get('func_params', {})).run()

def _run_silent(compiled):
    VM(compiled['bytecode'], compiled.get('func_params', {})).run()

def _compile_to_file(compiled, out_path):
    with open(out_path,'w') as f: json.dump(compiled['bytecode'], f)
    print('Wrote bytecode to', out_path)

def repl():
    # Strategy: accumulate source and recompile+rerun each turn; suppress prior turns' output.
    print('NumScript REPL  --  :help for commands')
    accumulated = ''
    prev_output_lines = 0
    while True:
        try:
            buf = input('numscript> ')
        except (EOFError, KeyboardInterrupt):
            print(); return
        s = buf.strip()
        if s in (':quit', ':exit'): return
        if s == ':help':
            print('Commands: :quit/:exit  |  :tac (dump TAC of accumulated source)  |  :help')
            print('Multi-line: open a `{` and the prompt becomes `... ` until braces balance.')
            continue
        if s == ':tac':
            if not accumulated.strip(): print('(no code yet)'); continue
            try: print_tac(compile_source(accumulated)['tac'])
            except Exception as e: print(f'Error: {e}')
            continue
        if not s: continue
        # Multi-line: keep reading until braces balance
        depth = buf.count('{') - buf.count('}')
        while depth > 0:
            try: more = input('... ')
            except (EOFError, KeyboardInterrupt): print(); return
            buf += '\n' + more
            depth = buf.count('{') - buf.count('}')
        candidate = accumulated + '\n' + buf
        try:
            compiled = compile_source(candidate)
            cap = io.StringIO()
            with contextlib.redirect_stdout(cap):
                VM(compiled['bytecode'], compiled.get('func_params', {})).run()
            out_lines = cap.getvalue().splitlines()
            for line in out_lines[prev_output_lines:]:
                print(line)
            prev_output_lines = len(out_lines)
            accumulated = candidate
        except Exception as e:
            print(f'Error: {e}')

def main(argv):
    ap=argparse.ArgumentParser(
        usage='compiler.py [action|source.ns] [path] [-o OUT] [--debug] [--interactive]')
    ap.add_argument('first', nargs='?', default=None,
        help='subcommand (run/compile/vm/example) or path to a .ns source file')
    ap.add_argument('path', nargs='?', default=None,
        help='source file when using a subcommand')
    ap.add_argument('-o','--out', default=None, help='output bytecode file')
    ap.add_argument('--debug', action='store_true',
        help='dump TAC and bytecode before running (direct-path form only)')
    ap.add_argument('--interactive', action='store_true',
        help='launch the NumScript REPL')
    args=ap.parse_args(argv)

    if args.interactive:
        repl(); return

    if args.first is None:
        ap.print_help(); return

    # Direct-path form: `compiler.py input.ns [-o out] [--debug]`
    if args.first not in KNOWN_ACTIONS:
        src_path = args.first
        with open(src_path,'r') as f: src=f.read()
        compiled = compile_source(src)
        if args.out:
            _compile_to_file(compiled, args.out)
        elif args.debug:
            _run_with_dumps(compiled)
        else:
            _run_silent(compiled)
        return

    # Subcommand form (back-compat)
    action, path = args.first, args.path
    if action=='example':
        name=path or 'fib'
        if name not in EXAMPLES: print('Available examples:',','.join(EXAMPLES.keys())); return
        print(EXAMPLES[name]); return
    if action=='run':
        if not path: print('Provide source file'); return
        with open(path,'r') as f: src=f.read()
        _run_with_dumps(compile_source(src))
    elif action=='compile':
        if not path: print('Provide source file'); return
        with open(path,'r') as f: src=f.read()
        _compile_to_file(compile_source(src), args.out or 'out.byte')
    elif action=='vm':
        if not path: print('Provide bytecode file'); return
        with open(path,'r') as f: bc=json.load(f)
        VM(bc).run()

if __name__=='__main__':
    main(sys.argv[1:])
