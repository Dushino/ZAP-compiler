#!/usr/bin/env python3
"""opt_audit.py — static audit of ZAP-generated 6502/65C02 assembly for missed optimisations.

Runs a forward value-numbering dataflow (A/X/Y/memory/stack/flags) and a backward
liveness analysis (A/X/Y/N/Z/C/V + memory) over the whole CODE segment, then reports
instructions that are provably redundant or improvable.  ASM blocks are opaque.

Usage:  opt_audit.py [--cpu 6502|65c02] [--detail CAT] file.s [file.s ...]
"""
import argparse
import collections
import re
import sys

# ---------------------------------------------------------------- parsing ----
LABEL_RE = re.compile(r'^([A-Za-z_@][\w$@]*):(.*)$')
EQU_RE = re.compile(r'^([A-Za-z_][\w$]*)\s*=\s*(.+)$')
SYMOFF_RE = re.compile(r'^([A-Za-z_][\w$]*)\s*(?:([+-])\s*(\$[0-9A-Fa-f]+|\d+))?$')
NUM_RE = re.compile(r'^(\$[0-9A-Fa-f]+|%[01]+|\d+)$')

BRANCH_FLAG = {'BEQ': 'Z', 'BNE': 'Z', 'BCC': 'C', 'BCS': 'C',
               'BMI': 'N', 'BPL': 'N', 'BVC': 'V', 'BVS': 'V'}
SCRATCH_PREFIXES = ('__MATH', '__TMP', '__PTR')
REGS = ('A', 'X', 'Y')


def parse_num(s):
    """Parse a ca65 numeric literal, or None."""
    s = s.strip()
    try:
        if s.startswith('$'):
            return int(s[1:], 16)
        if s.startswith('%'):
            return int(s[1:], 2)
        return int(s, 10)
    except ValueError:
        return None


class Ins:
    """One parsed assembly instruction."""
    __slots__ = ('idx', 'lineno', 'op', 'operand', 'mode', 'raw', 'proc', 'key', 'volatile', 'base', 'zp')

    def __init__(self, idx, lineno, op, operand, raw, proc):
        self.idx, self.lineno, self.op, self.operand, self.raw, self.proc = idx, lineno, op, operand, raw, proc
        self.key = None          # canonical byte key for direct (non-indexed) memory operand
        self.volatile = False    # fixed-address (PORT / @addr) operand
        self.base = None         # resolved base symbol (for indexed invalidation)
        self.zp = False
        self.mode = self._mode()

    def _mode(self):
        o = self.operand
        if o is None:
            return 'imp'
        if o.upper() == 'A':
            return 'acc'
        if o.startswith('#'):
            return 'imm'
        u = o.upper().replace(' ', '')
        if u.startswith('('):
            if u.endswith('),Y'):
                return 'indy'
            if u.endswith(',X)'):
                return 'indx'
            return 'ind'
        if u.endswith(',X'):
            return 'absx'
        if u.endswith(',Y'):
            return 'absy'
        return 'abs'

    def __repr__(self):
        return f"{self.lineno}: {self.op} {self.operand or ''}"


class Program:
    """Parsed CODE segment of one .s file with label map and CFG."""

    def __init__(self, path, cpu):
        self.path, self.cpu = path, cpu
        self.ins: list[Ins] = []
        self.labels = {}          # label -> index of next instruction
        self.equ = {}
        self.zp_syms = set()
        self.unknown_entry = set()  # instruction indices reached from unknown contexts
        self.exit_before = set()    # instruction indices preceded by an opaque region
        self.addr_taken = set()
        self._parse()

    def _parse(self):
        lines = open(self.path, encoding='utf-8', errors='replace').read().split('\n')
        seg = None
        in_asm = False
        proc = '?'
        pending_labels = []
        barrier = True
        self.procedures = set()
        for ln, raw in enumerate(lines, 1):
            s = raw.strip()
            mproc = re.match(r'^; -- Procedure (\w+) --', s)
            if mproc:
                self.procedures.add('_' + mproc.group(1))
            if s == '; ASM_BLOCK_BEGIN':
                in_asm = True
                self.exit_before.add(len(self.ins))   # everything live into ASM
                continue
            if s == '; ASM_BLOCK_END':
                in_asm = False
                barrier = True
                continue
            code = s.split(';')[0].strip()
            if not code:
                continue
            if code.lower().startswith('.segment'):
                seg = code.split('"')[1] if '"' in code else code
                barrier = True
                continue
            m = EQU_RE.match(code)
            if m and not code.endswith(':'):
                self.equ[m.group(1)] = m.group(2).strip()
                continue
            m = LABEL_RE.match(code)
            if m:
                lab = m.group(1)
                if seg == 'ZEROPAGE':
                    self.zp_syms.add(lab)
                if seg == 'CODE' or in_asm:
                    pending_labels.append(lab)
                    if not lab.startswith('__ZAP_') and not in_asm:
                        proc = lab
                code = m.group(2).strip()
                if not code:
                    continue
                if code.startswith('.'):
                    continue
            if seg != 'CODE':
                continue
            if code.startswith('.'):
                # data inside CODE: opaque barrier
                for tok in re.findall(r'[A-Za-z_][\w$]*', code):
                    self.addr_taken.add(tok)
                barrier = True
                self.exit_before.add(len(self.ins))
                continue
            if in_asm:
                # record references only
                for tok in re.findall(r'[A-Za-z_][\w$]*', code):
                    self.addr_taken.add(tok)
                continue
            parts = code.split(None, 1)
            op = parts[0].upper()
            operand = parts[1].strip() if len(parts) > 1 else None
            ins = Ins(len(self.ins), ln, op, operand, raw.rstrip(), proc)
            for lab in pending_labels:
                self.labels[lab] = ins.idx
                if not lab.startswith('__ZAP_'):
                    self.unknown_entry.add(ins.idx)
            pending_labels = []
            if barrier:
                self.unknown_entry.add(ins.idx)
                barrier = False
            if operand and ('#<' in operand or '#>' in operand):
                for tok in re.findall(r'[A-Za-z_][\w$]*', operand):
                    self.addr_taken.add(tok)
            self.ins.append(ins)
        for lab in pending_labels:
            self.labels[lab] = len(self.ins)
        for lab in self.addr_taken:
            if lab in self.labels:
                self.unknown_entry.add(self.labels[lab])
        for ins in self.ins:
            self._resolve(ins)
        # Non-static locals of a procedure are dead at its RTS (slot-shared locals only),
        # unless the slot is also reachable through a scratch name (__MATH*/__TMP*).
        scratch = {x.key for x in self.ins if x.key and x.operand and x.operand.upper().startswith(SCRATCH_PREFIXES)}
        lk = collections.defaultdict(set)
        for x in self.ins:
            if (x.key and x.base and x.operand.startswith(x.proc + '$')
                    and str(x.base).startswith(('__LVSLOT', '__BSSSLOT')) and x.key not in scratch):
                lk[x.proc].add(x.key)
        self.local_keys = {k: frozenset(v) for k, v in lk.items()}

    def _resolve_sym(self, sym, off, depth=0):
        """Follow equates; return (base_symbol_or_None, address_or_offset, is_numeric)."""
        if depth > 20:
            return sym, off, False
        if sym in self.equ:
            e = self.equ[sym].replace(' ', '')
            n = parse_num(e)
            if n is not None:
                return None, n + off, True
            m = SYMOFF_RE.match(e)
            if m:
                o2 = parse_num(m.group(3)) if m.group(3) else 0
                if m.group(2) == '-':
                    o2 = -o2
                return self._resolve_sym(m.group(1), off + o2, depth + 1)
            return sym, off, False
        return sym, off, False

    def _resolve(self, ins):
        if ins.mode not in ('abs', 'absx', 'absy', 'indy', 'indx', 'ind') or ins.op in ('JMP', 'JSR') or ins.op in BRANCH_FLAG or ins.op == 'BRA':
            return
        o = ins.operand.replace(' ', '')
        if ins.mode in ('absx', 'absy'):
            o = o[:-2]
        elif ins.mode in ('indy',):
            o = o[1:-3]
        elif ins.mode == 'indx':
            o = o[1:-3]
        elif ins.mode == 'ind':
            o = o[1:-1]
        if o.startswith('<') or o.startswith('>'):
            o = o[1:]
        n = parse_num(o)
        if n is not None:
            ins.volatile = True
            ins.key = ('#addr', n)
            ins.zp = n < 256
            return
        m = SYMOFF_RE.match(o)
        if not m:
            ins.volatile = True   # complex expression: be conservative
            return
        off = parse_num(m.group(3)) if m.group(3) else 0
        if m.group(2) == '-':
            off = -off
        base, off, numeric = self._resolve_sym(m.group(1), off)
        if numeric:
            ins.volatile = True
            ins.key = ('#addr', off)
            ins.zp = off < 256
            return
        ins.base = base
        ins.key = (base, off)
        ins.zp = base in self.zp_syms

    # ------------------------------------------------------------ CFG ----
    def successors(self, i):
        """Return (succ_list, is_exit_with_all_live)."""
        ins = self.ins[i]
        op = ins.op
        nxt = [i + 1] if i + 1 < len(self.ins) and (i + 1) not in self.exit_before else []
        exit_all = (i + 1) in self.exit_before
        if op in BRANCH_FLAG:
            t = self.labels.get(ins.operand)
            succ = list(nxt)
            if t is not None and t < len(self.ins):
                succ.append(t)
            else:
                exit_all = True
            return succ, exit_all
        if op == 'BRA':
            t = self.labels.get(ins.operand)
            if t is not None and t < len(self.ins):
                return [t], False
            return [], True
        if op == 'JMP':
            if ins.operand.startswith('(') or ins.operand == '*':
                return [], True
            t = self.labels.get(ins.operand)
            if t is not None and ins.operand.startswith('__ZAP_') and t < len(self.ins):
                return [t], False
            return [], True           # tail call / far jump: everything live
        if op in ('RTS', 'RTI', 'BRK', 'STP'):
            return [], op != 'RTS'
        return nxt, exit_all


# ------------------------------------------------------- instruction model ----
def reads_writes(ins):
    """Register/flag use & def sets for liveness."""
    op, mode = ins.op, ins.mode
    use, d = set(), set()
    if mode in ('absx', 'indx'):
        use.add('X')
    if mode in ('absy', 'indy'):
        use.add('Y')
    NZ = {'N', 'Z'}
    if op == 'LDA': d |= {'A'} | NZ
    elif op == 'LDX': d |= {'X'} | NZ
    elif op == 'LDY': d |= {'Y'} | NZ
    elif op == 'STA': use.add('A')
    elif op == 'STX': use.add('X')
    elif op == 'STY': use.add('Y')
    elif op == 'STZ': pass
    elif op in ('TAX', 'TAY'): use.add('A'); d |= {op[2]} | NZ
    elif op in ('TXA', 'TYA'): use.add(op[1]); d |= {'A'} | NZ
    elif op == 'TSX': d |= {'X'} | NZ
    elif op == 'TXS': use.add('X')
    elif op in ('ADC', 'SBC'): use |= {'A', 'C'}; d |= {'A', 'C', 'V'} | NZ
    elif op in ('AND', 'ORA', 'EOR'): use.add('A'); d |= {'A'} | NZ
    elif op == 'CMP': use.add('A'); d |= {'C'} | NZ
    elif op == 'CPX': use.add('X'); d |= {'C'} | NZ
    elif op == 'CPY': use.add('Y'); d |= {'C'} | NZ
    elif op == 'BIT': use.add('A'); d |= {'Z'} if mode == 'imm' else {'Z', 'N', 'V'}
    elif op in ('ASL', 'LSR', 'ROL', 'ROR'):
        if mode in ('imp', 'acc'):
            use.add('A'); d.add('A')
        if op in ('ROL', 'ROR'):
            use.add('C')
        d |= {'C'} | NZ
    elif op in ('INC', 'DEC'):
        if mode in ('imp', 'acc'):
            use.add('A'); d.add('A')
        d |= NZ
    elif op in ('INA', 'DEA'): use.add('A'); d |= {'A'} | NZ
    elif op in ('INX', 'DEX'): use.add('X'); d |= {'X'} | NZ
    elif op in ('INY', 'DEY'): use.add('Y'); d |= {'Y'} | NZ
    elif op in ('CLC', 'SEC'): d.add('C')
    elif op == 'CLV': d.add('V')
    elif op in ('PHA',): use.add('A')
    elif op in ('PHX',): use.add('X')
    elif op in ('PHY',): use.add('Y')
    elif op == 'PHP': use |= {'N', 'Z', 'C', 'V'}
    elif op == 'PLA': d |= {'A'} | NZ
    elif op == 'PLX': d |= {'X'} | NZ
    elif op == 'PLY': d |= {'Y'} | NZ
    elif op == 'PLP': d |= {'N', 'Z', 'C', 'V'}
    elif op in BRANCH_FLAG: use.add(BRANCH_FLAG[op])
    elif op in ('TRB', 'TSB'): use.add('A'); d.add('Z')
    elif op == 'JSR': use |= {'A', 'X', 'Y'}; d |= {'A', 'X', 'Y', 'N', 'Z', 'C', 'V'}
    elif op in ('JMP', 'BRA', 'NOP', 'CLD', 'SED', 'CLI', 'SEI', 'RTS', 'RTI'):
        pass
    else:
        use |= {'A', 'X', 'Y', 'N', 'Z', 'C', 'V'}   # unknown: conservative
    return use, d


MEM_READ_OPS = {'LDA', 'LDX', 'LDY', 'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP', 'CPX', 'CPY', 'BIT',
                'ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC', 'TRB', 'TSB'}
MEM_WRITE_OPS = {'STA', 'STX', 'STY', 'STZ', 'ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC', 'TRB', 'TSB'}


def mem_access(ins):
    """Return (reads_mem, writes_mem) for instruction with a memory operand."""
    if ins.mode in ('imp', 'acc', 'imm') or ins.op in ('JMP', 'JSR', 'BRA') or ins.op in BRANCH_FLAG:
        return False, False
    return ins.op in MEM_READ_OPS, ins.op in MEM_WRITE_OPS


# --------------------------------------------------------- size / cycles ----
def ins_size(ins):
    """Approximate encoded size in bytes."""
    m = ins.mode
    if ins.op in BRANCH_FLAG or ins.op == 'BRA':
        return 2
    if ins.op in ('JMP', 'JSR'):
        return 3
    if m in ('imp', 'acc'):
        return 1
    if m in ('imm', 'indy', 'indx'):
        return 2
    if m == 'ind':
        return 2 if ins.zp else 3
    return 2 if ins.zp else 3


def ins_cycles(ins):
    """Approximate base cycle count."""
    op, m = ins.op, ins.mode
    if op in BRANCH_FLAG or op == 'BRA':
        return 3
    if op == 'JMP':
        return 3
    if op == 'JSR' or op == 'RTS':
        return 6
    if op in ('PHA', 'PHX', 'PHY', 'PHP'):
        return 3
    if op in ('PLA', 'PLX', 'PLY', 'PLP'):
        return 4
    rmw = op in ('ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC', 'TRB', 'TSB') and m not in ('imp', 'acc')
    if m in ('imp', 'acc', 'imm'):
        return 2
    base = {'abs': 3 if ins.zp else 4, 'absx': 4 if ins.zp else 4, 'absy': 4,
            'indy': 5, 'indx': 6, 'ind': 5}[m]
    if rmw:
        return base + 2
    return base


# ------------------------------------------------------------- dataflow ----
class State:
    """Forward abstract state: register/memory value numbers, stack, flags."""
    __slots__ = ('reg', 'mem', 'stack', 'nz', 'c')

    def __init__(self):
        self.reg = {}
        self.mem = {}
        self.stack = ()
        self.nz = None
        self.c = None

    def copy(self):
        s = State()
        s.reg, s.mem, s.stack, s.nz, s.c = dict(self.reg), dict(self.mem), self.stack, self.nz, self.c
        return s

    def meet(self, o):
        s = State()
        s.reg = {k: v for k, v in self.reg.items() if o.reg.get(k) == v}
        s.mem = {k: v for k, v in self.mem.items() if o.mem.get(k) == v}
        a, b = self.stack, o.stack
        k = 0
        while k < min(len(a), len(b)) and a[len(a) - 1 - k] == b[len(b) - 1 - k]:
            k += 1
        s.stack = a[len(a) - k:] if k else ()
        s.nz = self.nz if self.nz == o.nz else None
        s.c = self.c if self.c == o.c else None
        return s

    def __eq__(self, o):
        return (self.reg == o.reg and self.mem == o.mem and self.stack == o.stack
                and self.nz == o.nz and self.c == o.c)


def imm_val(operand):
    """Value-number of an immediate operand, or a symbolic constant id."""
    v = operand[1:].strip()
    n = parse_num(v)
    if n is not None:
        return ('imm', n & 0xFF)
    return ('sym', v.upper())


def is_imm(v):
    return isinstance(v, tuple) and v[0] == 'imm'


def ind_key(ins, st):
    """Pseudo memory key for an indirect access (ptr, Y value) or None."""
    if ins.mode not in ('ind', 'indy') or ins.key is None or ins.volatile:
        return None
    yv = ('imm', 0) if ins.mode == 'ind' else st.reg.get('Y')
    if yv is None:
        return None
    return ('*ind', ins.key, yv)


def transfer(prog, i, st):
    """Apply instruction i to state copy; returns new state."""
    ins = prog.ins[i]
    st = st.copy()
    op, mode = ins.op, ins.mode
    fresh = lambda tag='v': ('v', i, tag)

    def src_val():
        if mode == 'imm':
            return imm_val(ins.operand)
        k = ins.key if (mode == 'abs' and ins.key is not None and not ins.volatile) else ind_key(ins, st)
        if k is not None:
            v = st.mem.get(k)
            if v is None:
                v = fresh('m')
                st.mem[k] = v
            return v
        return fresh('m')

    def reg_val(r):
        v = st.reg.get(r)
        if v is None:
            v = fresh('r' + r)
            st.reg[r] = v
        return v

    def store(v):
        if ins.volatile:
            st.mem = {k: x for k, x in st.mem.items() if k[0] != '*ind'}
            return
        if mode == 'abs' and ins.key is not None:
            st.mem = {k: x for k, x in st.mem.items() if k[0] != '*ind'}
            st.mem[ins.key] = v
        elif mode in ('absx', 'absy') and ins.base is not None:
            st.mem = {k: x for k, x in st.mem.items() if k[0] != ins.base and k[0] != '*ind'}
        else:
            ik = ind_key(ins, st)
            st.mem = {}
            if ik is not None:
                st.mem[ik] = v

    def fold(a, b, fn):
        if is_imm(a) and is_imm(b):
            return ('imm', fn(a[1], b[1]) & 0xFF)
        return None

    if op in ('LDA', 'LDX', 'LDY'):
        v = src_val()
        st.reg[op[2]] = v
        st.nz = v
    elif op in ('STA', 'STX', 'STY'):
        store(reg_val(op[2]))
    elif op == 'STZ':
        store(('imm', 0))
    elif op in ('TAX', 'TAY', 'TXA', 'TYA'):
        v = reg_val(op[1])
        st.reg[op[2]] = v
        st.nz = v
    elif op == 'TSX':
        st.reg['X'] = fresh(); st.nz = st.reg['X']
    elif op == 'TXS':
        st.stack = ()
    elif op in ('INX', 'DEX', 'INY', 'DEY', 'INA', 'DEA') or (op in ('INC', 'DEC') and mode in ('imp', 'acc')):
        r = op[2] if op[2] in 'XY' else 'A'
        if op in ('INC', 'DEC'):
            r = 'A'
        cur = st.reg.get(r)
        delta = 1 if op.startswith('IN') else -1
        v = ('imm', (cur[1] + delta) & 0xFF) if is_imm(cur) else fresh()
        st.reg[r] = v; st.nz = v
    elif op in ('INC', 'DEC', 'ASL', 'LSR', 'ROL', 'ROR', 'TRB', 'TSB') and mode not in ('imp', 'acc'):
        cur = st.mem.get(ins.key) if (mode == 'abs' and ins.key and not ins.volatile) else None
        nv = None
        if op in ('INC', 'DEC') and is_imm(cur):
            nv = ('imm', (cur[1] + (1 if op == 'INC' else -1)) & 0xFF)
        nv = nv or fresh()
        store(nv)
        st.nz = nv if op not in ('TRB', 'TSB') else fresh('z')
        if op in ('ASL', 'LSR', 'ROL', 'ROR'):
            st.c = None
    elif op in ('ASL', 'LSR', 'ROL', 'ROR'):
        cur = st.reg.get('A')
        nv, nc = None, None
        if is_imm(cur):
            x = cur[1]
            if op == 'ASL': nv, nc = (x << 1) & 0xFF, x >> 7
            elif op == 'LSR': nv, nc = x >> 1, x & 1
            elif op == 'ROL' and st.c is not None: nv, nc = ((x << 1) | st.c) & 0xFF, x >> 7
            elif op == 'ROR' and st.c is not None: nv, nc = (x >> 1) | (st.c << 7), x & 1
        v = ('imm', nv) if nv is not None else fresh()
        st.reg['A'] = v; st.nz = v; st.c = nc
    elif op in ('AND', 'ORA', 'EOR'):
        a = st.reg.get('A')
        b = src_val()
        fn = {'AND': lambda x, y: x & y, 'ORA': lambda x, y: x | y, 'EOR': lambda x, y: x ^ y}[op]
        v = fold(a, b, fn) or fresh()
        st.reg['A'] = v; st.nz = v
    elif op in ('ADC', 'SBC'):
        a = st.reg.get('A')
        b = src_val()
        v, nc = None, None
        if is_imm(a) and is_imm(b) and st.c is not None:
            if op == 'ADC':
                r = a[1] + b[1] + st.c
                v, nc = ('imm', r & 0xFF), int(r > 0xFF)
            else:
                r = a[1] - b[1] - (1 - st.c)
                v, nc = ('imm', r & 0xFF), int(r >= 0)
        st.reg['A'] = v or fresh(); st.nz = st.reg['A']; st.c = nc
    elif op in ('CMP', 'CPX', 'CPY'):
        r = {'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}[op]
        a = st.reg.get(r)
        b = src_val()
        if mode == 'imm' and is_imm(b) and b[1] == 0 and a is not None:
            st.nz = a          # CMP #0 reflects register
            st.c = 1
        else:
            st.nz = fresh('cmp')
            st.c = (int(a[1] >= b[1]) if (is_imm(a) and is_imm(b)) else None)
    elif op == 'BIT':
        st.nz = fresh('bit')
    elif op == 'CLC':
        st.c = 0
    elif op == 'SEC':
        st.c = 1
    elif op in ('PHA', 'PHX', 'PHY'):
        v = reg_val(op[2] if op != 'PHA' else 'A')
        st.stack = st.stack + (v,)
    elif op == 'PHP':
        st.stack = st.stack + (fresh('p'),)
    elif op in ('PLA', 'PLX', 'PLY'):
        r = 'A' if op == 'PLA' else op[2]
        if st.stack:
            v = st.stack[-1]
            st.stack = st.stack[:-1]
        else:
            v = fresh()
        st.reg[r] = v; st.nz = v
    elif op == 'PLP':
        if st.stack:
            st.stack = st.stack[:-1]
        st.nz, st.c = None, None
    elif op == 'JSR':
        st.reg, st.mem, st.nz, st.c = {}, {}, None, None
    elif op in BRANCH_FLAG or op in ('JMP', 'BRA', 'NOP', 'CLD', 'SED', 'CLI', 'SEI', 'CLV', 'RTS', 'RTI'):
        pass
    else:
        st = State()
    return st


def forward(prog):
    """Worklist forward dataflow; returns list of in-states."""
    n = len(prog.ins)
    preds = collections.defaultdict(list)
    for i in range(n):
        for s in prog.successors(i)[0]:
            preds[s].append(i)
    out = [None] * n
    inn = [None] * n
    work = collections.deque(range(n))
    inq = set(range(n))
    while work:
        i = work.popleft(); inq.discard(i)
        if i in prog.unknown_entry:
            st = State()
        else:
            st = None
            for p in preds[i]:
                if out[p] is None:
                    continue
                st = out[p] if st is None else st.meet(out[p])
            if st is None:
                if not preds[i]:
                    st = State()  # unreachable / dead code: unknown
                else:
                    continue
        if i in prog.unknown_entry:
            st = State()
        inn[i] = st
        o = transfer(prog, i, st)
        if out[i] is None or not (out[i] == o):
            out[i] = o
            for s in prog.successors(i)[0]:
                if s not in inq:
                    work.append(s); inq.add(s)
    return inn, out, preds


ALL_FLAGS_REGS = frozenset({'A', 'X', 'Y', 'N', 'Z', 'C', 'V'})


def backward(prog):
    """Register/flag liveness and memory liveness (live-out per instruction)."""
    n = len(prog.ins)
    succs = [prog.successors(i) for i in range(n)]
    live_out = [frozenset()] * n
    mem_out = [(False, frozenset())] * n
    preds = collections.defaultdict(list)
    for i in range(n):
        for s in succs[i][0]:
            preds[s].append(i)
    live_in = [frozenset()] * n
    mem_in = [(False, frozenset())] * n

    def mem_union(a, b):
        if a[0] and b[0]:
            return (True, a[1] & b[1])
        if a[0]:
            return (True, a[1] - b[1])
        if b[0]:
            return (True, b[1] - a[1])
        return (False, a[1] | b[1])

    work = collections.deque(reversed(range(n)))
    inq = set(range(n))
    while work:
        i = work.pop(); inq.discard(i)
        ins = prog.ins[i]
        succ, exit_all = succs[i]
        lo = frozenset()
        mo = (False, frozenset())
        for s in succ:
            lo |= live_in[s]
            mo = mem_union(mo, mem_in[s])
        is_exit = exit_all or (not succ)
        if is_exit:
            if ins.op == 'RTS':
                if ins.proc not in prog.procedures:
                    lo |= {'A', 'X', 'Y', 'N', 'Z', 'C'}
                mo = (True, prog.local_keys.get(ins.proc, frozenset()))
            else:
                lo |= ALL_FLAGS_REGS
                mo = (True, frozenset())
        if ins.op == 'JMP' and not succ:
            lo |= ALL_FLAGS_REGS
        live_out[i] = lo
        mem_out[i] = mo
        use, d = reads_writes(ins)
        li = (lo - d) | use
        # memory
        r, w = mem_access(ins)
        mi = mo
        if ins.op == 'JSR':
            mi = (True, frozenset())
        else:
            if w and ins.mode == 'abs' and ins.key is not None and not ins.volatile and ins.op in ('STA', 'STX', 'STY', 'STZ'):
                k = ins.key
                mi = (True, mi[1] | {k}) if mi[0] else (False, mi[1] - {k})
            if r:
                if ins.mode == 'abs' and ins.key is not None and not ins.volatile:
                    k = ins.key
                    mi = (True, mi[1] - {k}) if mi[0] else (False, mi[1] | {k})
                else:
                    mi = (True, frozenset())
        if li != live_in[i] or mi != mem_in[i]:
            live_in[i] = li
            mem_in[i] = mi
            for p in preds[i]:
                if p not in inq:
                    work.append(p); inq.add(p)
    return live_out, mem_out


def mem_is_live(mo, key):
    return (key not in mo[1]) if mo[0] else (key in mo[1])


# ------------------------------------------------------------- findings ----
Finding = collections.namedtuple('Finding', 'cat path ins bytes cycles note')


def is_scratch(ins):
    return ins.key is not None and ins.base is not None and any(
        ins.operand.upper().startswith(p) for p in SCRATCH_PREFIXES)


def is_user(proc):
    """User procedure (not a runtime routine)."""
    return proc.startswith('_') and not proc.startswith('__')


def analyse(prog):
    inn, out, preds = forward(prog)
    live_out, mem_out = backward(prog)
    F = []
    n = len(prog.ins)
    cpu = prog.cpu
    scratch_keys = {x.key for x in prog.ins if is_scratch(x)}

    def add(cat, i, b, c, note=''):
        F.append(Finding(cat, prog.path, prog.ins[i], b, c, note))

    def nz_ok(i, v):
        """True if dropping an NZ-setting instruction at i is flag-safe."""
        lo = live_out[i]
        if not ({'N', 'Z'} & lo):
            return True
        st = inn[i]
        return st is not None and st.nz == v

    for i, ins in enumerate(prog.ins):
        st = inn[i]
        if st is None:
            continue
        op, mode = ins.op, ins.mode
        lo = live_out[i]
        sz, cy = ins_size(ins), ins_cycles(ins)

        # --- redundant loads / transfers ---
        if op in ('LDA', 'LDX', 'LDY') and not ins.volatile:
            r = op[2]
            v = None
            if mode == 'imm':
                v = imm_val(ins.operand)
            elif mode == 'abs' and ins.key is not None:
                v = st.mem.get(ins.key)
            elif mode in ('ind', 'indy'):
                k = ind_key(ins, st)
                v = st.mem.get(k) if k else None
            if v is not None and r not in lo and st.nz == v:
                add('NZ_ALREADY_SET', i, sz, cy, 'load only re-creates flags')
                continue
            if v is not None and st.reg.get(r) == v:
                if nz_ok(i, v):
                    add('RL_IMM' if mode == 'imm' else ('RL_REG_HOLDS' if not is_imm(v) else 'RL_CONST_PROP'), i, sz, cy)
                else:
                    add('RL_FLAGS_ONLY', i, 0, 0, 'load needed only for N/Z')
                continue
            if v is not None:
                others = [o for o in REGS if o != r and st.reg.get(o) == v]
                if others and r in 'AXY' and not (r in 'XY' and others == [('Y' if r == 'X' else 'X')]):
                    # TXA/TYA/TAX/TAY exist; no TXY/TYX on 6502/65C02
                    add('LD_TO_TRANSFER', i, sz - 1, cy - 2, f'T{others[0]}{r}')
            # value present in memory? (imm known in other mem cell irrelevant)
        if op in ('TAX', 'TAY', 'TXA', 'TYA'):
            v = st.reg.get(op[1])
            if v is not None and st.reg.get(op[2]) == v and nz_ok(i, v):
                add('RL_TRANSFER', i, 1, 2)
                continue

        # --- redundant stores (memory already holds value) ---
        if op in ('STA', 'STX', 'STY', 'STZ') and mode == 'abs' and ins.key and not ins.volatile:
            v = ('imm', 0) if op == 'STZ' else st.reg.get(op[2])
            if v is not None and st.mem.get(ins.key) == v:
                add('RS_SAME_CONST' if is_imm(v) else 'RS_SAME_COPY', i, sz, cy)
                continue
            if not mem_is_live(mem_out[i], ins.key):
                add('DEAD_STORE_SCRATCH' if is_scratch(ins) else 'DEAD_STORE', i, sz, cy)
                continue

        # --- dead register-only instructions ---
        use, d = reads_writes(ins)
        rmem, wmem = mem_access(ins)
        if (d and not wmem and not ins.volatile and op not in ('JSR', 'PLA', 'PLX', 'PLY', 'PLP')
                and op not in BRANCH_FLAG and not (d & lo)):
            add('DEAD_REG', i, sz, cy)
            continue

        # --- redundant CMP #0 ---
        if op in ('CMP', 'CPX', 'CPY') and mode == 'imm' and imm_val(ins.operand) == ('imm', 0):
            r = {'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}[op]
            if st.nz is not None and st.nz == st.reg.get(r) and ('C' not in lo or st.c == 1):
                add('CMP0', i, 2, 2)
                continue

        # --- constant conditional branch ---
        if op in BRANCH_FLAG:
            f = BRANCH_FLAG[op]
            known = None
            if f in 'NZ' and is_imm(st.nz):
                val = st.nz[1]
                known = (val == 0) if f == 'Z' else bool(val & 0x80)
            elif f == 'C' and st.c is not None:
                known = bool(st.c)
            if known is not None:
                taken = {'BEQ': known, 'BNE': not known, 'BCS': known, 'BCC': not known,
                         'BMI': known, 'BPL': not known}.get(op)
                if taken is not None:
                    add('CONST_BRANCH_TAKEN' if taken else 'CONST_BRANCH_NEVER', i, 2 if not taken else 0, 2)

        # --- stack spill that could be a rematerialisation ---
        if op in ('PLA', 'PLX', 'PLY') and st.stack:
            v = st.stack[-1]
            r = 'A' if op == 'PLA' else op[2]
            holders = [o for o in REGS if st.reg.get(o) == v]
            in_mem = [k for k, x in st.mem.items() if x == v]
            if is_imm(v):
                add('STACK_REMAT_IMM', i, 0, 3, 'PHA/PLA of a constant')
            elif holders:
                add('STACK_REMAT_REG', i, 0, 3, f'value still in {holders}')
            elif in_mem:
                add('STACK_REMAT_MEM', i, 0, 2, f'value still in {in_mem[0]}')

        # --- scratch reload of a value that lives in a non-scratch cell ---
        if op in ('LDA', 'LDX', 'LDY') and mode == 'abs' and is_scratch(ins):
            v = st.mem.get(ins.key)
            if v is not None and not is_imm(v):
                srcs = [k for k, x in st.mem.items() if x == v and k not in scratch_keys]
                if srcs:
                    add('SCRATCH_COPY', i, 0, 0, f'value also in {srcs[0]}')

        # --- 65C02: STA of zero where STZ possible and A load only feeds stores ---
        if cpu == '65c02' and op == 'LDA' and mode == 'imm' and imm_val(ins.operand) == ('imm', 0):
            # forward scan straight-line: all uses of A until redefinition are STZ-able stores
            j, ok, uses = i + 1, True, 0
            while j < n:
                if j in prog.unknown_entry and j != i + 1:
                    ok = False; break
                u, dd = reads_writes(prog.ins[j])
                ij = prog.ins[j]
                if 'A' in u:
                    if ij.op == 'STA' and ij.mode in ('abs', 'absx'):
                        uses += 1
                    else:
                        ok = False; break
                if 'A' in dd or ij.op in ('RTS', 'JMP', 'BRA') or ij.op in BRANCH_FLAG:
                    if ij.op in BRANCH_FLAG or ij.op in ('RTS', 'JMP', 'BRA'):
                        ok = ok and 'A' not in live_out[j] and 'A' not in reads_writes(ij)[0]
                    break
                if ('N' in u or 'Z' in u):
                    ok = False; break
                j += 1
            if ok and uses and nz_ok(i, ('imm', 0)) and not ({'N', 'Z'} & live_out[i]):
                add('STZ_INSTEAD', i, 2, 2, f'{uses} store(s)')

        # --- INC/DEC opportunities: LDA m; CLC; ADC #1; STA m ---
        if op == 'LDA' and mode == 'abs' and i + 3 < n:
            a, b, c = prog.ins[i + 1], prog.ins[i + 2], prog.ins[i + 3]
            if ((a.op, b.op) in (('CLC', 'ADC'), ('SEC', 'SBC')) and b.mode == 'imm'
                    and imm_val(b.operand) == ('imm', 1) and c.op == 'STA' and c.key == ins.key
                    and not any(k in prog.unknown_entry for k in (i + 1, i + 2, i + 3))):
                carry_dead = 'C' not in live_out[i + 3]
                a_dead = 'A' not in live_out[i + 3]
                if carry_dead and a_dead:
                    add('INC_DEC_MEM', i, 7 - 2, 4, '')  # rough
                else:
                    add('INC_DEC_MEM_WORD' if not carry_dead else 'INC_DEC_MEM_ALIVE', i, 0, 0, '')

    return F, inn, out, live_out, mem_out


# --------------------------------------------------------- reordering ----
def reorder_opportunities(prog, inn):
    """Find move-groups (LDA src / STA dst...) where moving a later group up
    next to an earlier one with the same source would save a load."""
    res = []
    n = len(prog.ins)
    i = 0
    while i < n:
        groups = []
        j = i
        while j < n:
            ins = prog.ins[j]
            if ins.op not in ('LDA',) or ins.mode not in ('imm', 'abs') or ins.volatile:
                break
            if j != i and j in prog.unknown_entry:
                break
            src = imm_val(ins.operand) if ins.mode == 'imm' else ins.key
            if src is None:
                break
            k = j + 1
            dsts = []
            while k < n and prog.ins[k].op in ('STA',) and prog.ins[k].mode == 'abs' and not prog.ins[k].volatile \
                    and prog.ins[k].key is not None and k not in prog.unknown_entry:
                dsts.append(prog.ins[k].key)
                k += 1
            if not dsts:
                break
            groups.append((j, src, ins.mode == 'imm', set(dsts)))
            j = k
        if len(groups) >= 3:
            used = set()
            for a in range(len(groups)):
                for b in range(a + 2, len(groups)):
                    if b in used:
                        continue
                    ga, gb = groups[a], groups[b]
                    if ga[1] != gb[1]:
                        continue
                    if any(groups[m][1] == gb[1] for m in range(a + 1, b)):
                        continue
                    if not ga[2] and ga[1] in set().union(*[groups[m][3] for m in range(a, b)]):
                        continue  # source rewritten in between
                    ok = True
                    for m in range(a + 1, b):
                        gm = groups[m]
                        msrc = set() if gm[2] else {gm[1]}
                        if gb[3] & (msrc | gm[3]):
                            ok = False; break
                    if ok:
                        used.add(b)
                        res.append((prog.ins[groups[b][0]], 'imm' if gb[2] else 'mem', b - a - 1))
            i = j if j > i else i + 1
        else:
            i = (j if j > i else i + 1)
    return res


def altreg_opportunities(prog, inn, live_out):
    """Reload of a value that was in A earlier in a straight-line region while X or Y stayed idle."""
    res = []
    n = len(prog.ins)
    for i, ins in enumerate(prog.ins):
        if ins.op != 'LDA' or ins.mode not in ('imm', 'abs') or ins.volatile or inn[i] is None:
            continue
        st = inn[i]
        v = imm_val(ins.operand) if ins.mode == 'imm' else (st.mem.get(ins.key) if ins.key else None)
        if v is None or st.reg.get('A') == v or any(st.reg.get(r) == v for r in 'XY'):
            continue
        # walk backwards within straight-line code looking for when A held v
        j = i - 1
        idle = {'X': True, 'Y': True}
        stores_between = 0
        found = False
        while j >= 0 and i - j < 40:
            if (j + 1) in prog.unknown_entry or prog.ins[j].op in ('JSR', 'RTS', 'JMP', 'BRA') or prog.ins[j].op in BRANCH_FLAG:
                break
            sj = inn[j]
            u, d = reads_writes(prog.ins[j])
            if sj is not None and sj.reg.get('A') == v and prog.ins[j].op != 'LDA':
                found = True
                break
            if prog.ins[j].op == 'LDA' and out_val(prog, j, inn) == v:
                found = True
                break
            for r in 'XY':
                if r in u or r in d:
                    idle[r] = False
            j -= 1
        if found and (idle['X'] or idle['Y']):
            res.append((ins, 'X' if idle['X'] else 'Y', i - j))
    return res


def out_val(prog, j, inn):
    ins = prog.ins[j]
    st = inn[j]
    if st is None:
        return None
    if ins.mode == 'imm':
        return imm_val(ins.operand)
    if ins.mode == 'abs' and ins.key and not ins.volatile:
        return st.mem.get(ins.key)
    return None


# ----------------------------------------------------------------- main ----
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cpu', default=None)
    ap.add_argument('--detail', default=None, help='print every finding of this category')
    ap.add_argument('--include-runtime', action='store_true')
    ap.add_argument('--max', type=int, default=40)
    ap.add_argument('files', nargs='+')
    a = ap.parse_args()
    cats = collections.Counter()
    cat_b = collections.Counter()
    cat_c = collections.Counter()
    cat_files = collections.defaultdict(set)
    details = []
    reorders = collections.Counter()
    altreg = collections.Counter()
    tot_ins = tot_bytes = 0
    for f in a.files:
        cpu = a.cpu or ('6502' if '_6502' in f else '65c02')
        try:
            prog = Program(f, cpu)
        except Exception as e:  # pragma: no cover
            print('parse error', f, e, file=sys.stderr)
            continue
        F, inn, out, lo, mo = analyse(prog)
        for ins in prog.ins:
            if a.include_runtime or is_user(ins.proc):
                tot_ins += 1
                tot_bytes += ins_size(ins)
        for x in F:
            if not a.include_runtime and not is_user(x.ins.proc):
                continue
            cats[x.cat] += 1
            cat_b[x.cat] += x.bytes
            cat_c[x.cat] += x.cycles
            cat_files[x.cat].add(f)
            if a.detail and x.cat == a.detail:
                details.append(x)
        for ins, kind, dist in reorder_opportunities(prog, inn):
            if not is_user(ins.proc):
                continue
            reorders[kind] += 1
            if a.detail == 'REORDER':
                details.append(Finding('REORDER', f, ins, 2, 2, f'{kind} over {dist} groups'))
        for ins, r, dist in altreg_opportunities(prog, inn, lo):
            if not is_user(ins.proc):
                continue
            altreg[ins.mode] += 1
            if a.detail == 'ALTREG':
                details.append(Finding('ALTREG', f, ins, 0, 0, f'keep in {r}, dist {dist}'))
    print(f'files: {len(a.files)}  instructions (user code): {tot_ins}  ~bytes: {tot_bytes}')
    print(f'{"category":24s} {"count":>6s} {"~bytes":>7s} {"~cyc(static)":>12s} {"files":>6s}')
    for c, k in cats.most_common():
        print(f'{c:24s} {k:6d} {cat_b[c]:7d} {cat_c[c]:12d} {len(cat_files[c]):6d}')
    print(f'REORDER(imm/mem)         {reorders["imm"]:6d}/{reorders["mem"]}')
    print(f'ALTREG reload(imm/mem)   {altreg["imm"]:6d}/{altreg["abs"]}')
    for x in details[:a.max]:
        print(f'  {x.path}:{x.ins.lineno}  [{x.ins.proc}]  {x.ins.op} {x.ins.operand or ""}   {x.note}')


if __name__ == '__main__':
    main()
