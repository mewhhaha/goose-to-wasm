#!/usr/bin/env python3
"""Random Wasm modules that leave several values waiting on the stack, for the clean-up pass in selfhost/tidy.goose.

Usage: tidy_fuzz.py FIRST COUNT [--steps 20,60,160] [--functions 12] [--keep DIR]
Compiles tests/tidy_module.goose with GOOSE_COMPILER, applies the pass to each module and runs both in Node.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get('GOOSE_COMPILER', ROOT / 'build/bin/goosew')).resolve()
I32, I64, F64 = 0x7F, 0x7E, 0x7C
ALL = (I32, I64, F64)
GLOBAL = {I32: 0, I64: 1, F64: 2}
LETTER = {I32: 'i', I64: 'l', F64: 'd'}


def unsigned(value):
    out = bytearray()
    while value > 127:
        out.append(value & 127 | 128)
        value >>= 7
    return bytes(out) + bytes([value])


def signed(value):
    out = bytearray()
    while not -64 <= value < 64:
        out.append(value & 127 | 128)
        value >>= 7
    return bytes(out) + bytes([value & 127])


class Function:
    """One function. `stack` holds the types on the operand stack, `labels` what each branch target takes."""

    def __init__(self, r, callable_functions, steps):
        self.r, self.callable = r, callable_functions
        self.params = [r.choice(ALL) for _ in range(r.randrange(4))]
        self.types = self.params + [r.choice((I32, I32, I64, I64, F64)) for _ in range(r.randrange(2, 9))]
        self.result = r.choice(ALL)
        self.steps, self.loops, self.stack, self.labels, self.out = r.choice(steps), 0, [], [], bytearray()

    def emit(self, *parts):
        for part in parts:
            self.out += bytes([part]) if isinstance(part, int) else part

    def locals_of(self, type_):
        return [index for index, other in enumerate(self.types) if other == type_]

    def constant(self, type_):
        r = self.r
        if type_ == I32:
            self.emit(0x41, signed(r.choice((0, 0, 1, -1, 2, 7, 8, 63, 64, 100, 65528, -2**31, r.getrandbits(31)))))
        elif type_ == I64:
            self.emit(0x42, signed(r.choice((0, 0, 1, -1, 5, 32, 63, -2**63, r.getrandbits(62)))))
        else:
            self.emit(0x44, struct.pack('<d', r.choice((0.0, 1.0, -1.5, 1e300, 3.25, float('inf')))))

    def push(self, type_):
        choices, k = self.locals_of(type_), self.r.random()
        if choices and k < .7:
            self.emit(0x20, unsigned(self.r.choice(choices)))
        elif k < .75:
            self.emit(0x23, GLOBAL[type_])
        else:
            self.constant(type_)
        self.stack.append(type_)

    def pop(self, count=1):
        del self.stack[len(self.stack) - count:]

    def binary(self, type_):
        often, all_ = {I32: ((0x6A, 0x6B, 0x6C, 0x71, 0x73, 0x74), range(0x6A, 0x79)),
                       I64: ((0x7C, 0x7D, 0x7E, 0x83, 0x85), range(0x7C, 0x8B)),
                       F64: ((0xA0, 0xA1, 0xA2), (0xA4, 0xA5))}[type_]
        self.emit(self.r.choice(all_ if self.r.random() < .3 else often))
        self.pop()

    def unary(self):
        r, type_ = self.r, self.stack[-1]
        op, result = r.choice({
            I32: (((0x45,), I32), ((0x67,), I32), ((0xAC,), I64), ((0xAD,), I64), ((0xB7,), F64), ((0xC0,), I32)),
            I64: (((0x50,), I32), ((0xA7,), I32), ((0x79,), I64), ((0xB9,), F64)),
            F64: (((0x99,), F64), ((0x9F,), F64), ((0xBD,), I64), ((0xFC, 2), I32), ((0xAA,), I32)),
        }[type_])
        self.emit(*op)
        self.stack[-1] = result

    def write(self):
        """Store the top of the stack in a local, or keep it there as well."""
        choices = self.locals_of(self.stack[-1])
        if not choices:
            self.emit(0x1A)
        elif self.r.random() < .28:
            self.emit(0x22, unsigned(self.r.choice(choices)))
            return
        else:
            self.emit(0x21, unsigned(self.r.choice(choices)))
        self.pop()

    def write_several(self):
        """All values first, then all writes, like a call that was inlined."""
        chosen = [self.r.randrange(len(self.types)) for _ in range(self.r.randrange(2, 5))]
        for index in chosen:
            self.push(self.types[index])
        for index in reversed(chosen):
            if self.r.random() < .2:
                self.emit(0x22, unsigned(index))
                index = self.r.choice(self.locals_of(self.types[index]))
            self.emit(0x21, unsigned(index))
            self.pop()

    def address(self):
        self.push(I32)
        if self.r.random() < .85:
            self.emit(0x41, signed(0x7FF8), 0x71)

    def branch(self):
        """Returns False when nothing after it runs."""
        r = self.r
        depth, k = r.randrange(len(self.labels)), r.random()
        takes = self.labels[-1 - depth]
        if takes is None:  # a loop, which only its own counter repeats
            return True
        for type_ in takes:
            self.push(type_)
        if k < .75:
            self.push(I32)
            self.emit(0x0D, unsigned(depth))
            self.pop()
            return True
        if k < .83:
            same = [d for d in range(len(self.labels)) if self.labels[-1 - d] == takes]
            self.push(I32)
            self.emit(0x0E, 2, *(unsigned(r.choice(same)) for _ in range(3)))
        elif k < .93:
            self.emit(0x0C, unsigned(depth))
        elif k < .98:
            self.push(self.result)
            self.emit(0x0F)
        else:
            self.emit(0x00)
        return False

    def step(self, depth, base):
        r, k = self.r, self.r.random()
        waiting = len(self.stack) - base
        if k < .22:
            self.push(r.choice((I32, I32, I64, I64, F64)))
        elif k < .36:
            if not waiting:
                self.push(r.choice(ALL))
            self.write()
        elif k < .42:
            self.write_several()
        elif k < .58:
            if waiting < 2 or self.stack[-1] != self.stack[-2]:
                if not waiting:
                    self.push(r.choice(ALL))
                self.push(self.stack[-1])
            self.binary(self.stack[-1])
        elif k < .66:
            if not waiting:
                self.push(r.choice(ALL))
            self.unary()
        elif k < .71:
            type_ = r.choice(ALL)
            self.address()
            self.emit({I32: 0x28, I64: 0x29, F64: 0x2B}[type_], r.randrange(3), unsigned(r.choice((0, 8, 100))))
            self.stack[-1] = type_
        elif k < .76:
            type_ = r.choice(ALL)
            self.address()
            self.push(type_)
            self.emit({I32: 0x36, I64: 0x37, F64: 0x39}[type_], 0, unsigned(r.choice((0, 8, 100))))
            self.pop(2)
        elif k < .79:
            type_ = r.choice(ALL)
            self.push(type_)
            self.emit(0x24, GLOBAL[type_])
            self.pop()
        elif k < .82:
            self.push(I64)
            self.emit(0x10, 0)  # the import, which logs its argument
            self.stack[-1] = I32
        elif k < .84 and self.callable:
            index, params, result = r.choice(self.callable)
            for type_ in params:
                self.push(type_)
            self.emit(0x10, unsigned(index))
            self.pop(len(params))
            self.stack.append(result)
        elif k < .86 and waiting:
            self.emit(0x1A)
            self.pop()
        elif k < .88:
            type_ = r.choice(ALL)
            self.push(type_)
            self.push(type_)
            self.push(I32)
            self.emit(0x1B)
            self.pop(2)
        elif k < .95 and depth < 5:
            self.nest(depth)
        elif self.labels:
            return self.branch()
        return True

    def body(self, depth, base):
        """Emit some steps. Returns False when the end cannot be reached."""
        for _ in range(self.r.randrange(1, 14)):
            if self.steps <= 0:
                break
            self.steps -= 1
            if not self.step(depth, base):
                return False
        return True

    def finish(self, types, base):
        """Leave exactly these types above base."""
        if self.stack[base:] == types:
            return
        while len(self.stack) > base:
            choices = self.locals_of(self.stack[-1])
            if choices and self.r.random() < .5:
                self.emit(0x21, unsigned(self.r.choice(choices)))
            else:
                self.emit(0x1A)
            self.pop()
        for type_ in types:
            self.push(type_)

    def nest(self, depth):
        r, k = self.r, self.r.random()
        types = [] if r.random() < .6 else [r.choice(ALL)]
        block_type = types[0] if types else 0x40
        if k >= .75:
            if self.loops < 2:
                self.loop(depth, types, block_type)
            return
        if k < .45:
            self.emit(0x02, block_type)
        else:
            self.push(I32)
            self.emit(0x04, block_type)
            self.pop()
        self.labels.append(types)
        base = len(self.stack)
        arms = 2 if k >= .45 and (types or r.random() < .5) else 1
        for arm in range(arms):
            if arm:
                self.emit(0x05)
            if self.body(depth + 1, base):
                self.finish(types, base)
            del self.stack[base:]
        self.emit(0x0B)
        self.labels.pop()
        self.stack += types

    def loop(self, depth, types, block_type):
        counter = unsigned(len(self.types) + self.loops)
        self.loops += 1
        self.emit(0x41, signed(self.r.randrange(1, 5)), 0x21, counter, 0x03, block_type)
        self.labels.append(None)
        base = len(self.stack)
        if self.body(depth + 1, base):
            self.finish([], base)
            self.emit(0x20, counter, 0x41, 1, 0x6B, 0x22, counter, 0x0D, 0)
            for type_ in types:
                self.push(type_)
        self.emit(0x0B)
        self.labels.pop()
        self.loops -= 1
        del self.stack[base:]
        self.stack += types

    def code(self):
        self.labels.append([self.result])
        reached = True
        while self.steps > 0 and reached:
            reached = self.body(0, 0)
        if reached:
            for index, type_ in enumerate(self.types):
                if self.r.random() < .4:
                    self.emit(0x20, unsigned(index), {I32: b'\xAD', I64: b'', F64: b'\xBD'}[type_], 0x10, 0, 0x1A)
            self.finish([self.result], 0)
        self.emit(0x0B)
        declared = self.types[len(self.params):] + [I32, I32]
        body = unsigned(len(declared)) + b''.join(bytes([1, type_]) for type_ in declared) + bytes(self.out)
        return unsigned(len(body)) + body


def vector(items):
    items = list(items)
    return unsigned(len(items)) + b''.join(items)


def section(kind, body):
    return bytes([kind]) + unsigned(len(body)) + body


def random_module(seed, steps, count):
    """A module, and the parameter types of its functions as letters."""
    r = random.Random(seed)
    functions, codes, known = [], [], []
    for index in range(count):
        function = Function(r, known[-4:], steps)
        codes.append(function.code())
        functions.append(function)
        known.append((index + 1, function.params, function.result))
    types = [b'\x60\x01\x7E\x01\x7F'] + [b'\x60' + vector(bytes([p]) for p in f.params) + b'\x01' + bytes([f.result]) for f in functions]
    exports = [(b'memory', b'\2\0'), (b'i', b'\3\0'), (b'l', b'\3\1'), (b'd', b'\3\2')]
    exports += [(b'f%d' % index, b'\0' + unsigned(index + 1)) for index in range(count)]
    module = b'\0asm\1\0\0\0' + section(1, vector(types)) + section(2, b'\1\1e\1l\0\0')
    module += section(3, vector(unsigned(index + 1) for index in range(count))) + section(5, b'\1\0\1')
    module += section(6, b'\3\x7F\1\x41\5\x0B\x7E\1\x42\6\x0B\x7C\1\x44' + struct.pack('<d', 2.5) + b'\x0B')
    module += section(7, vector(unsigned(len(name)) + name + value for name, value in exports)) + section(10, vector(codes))
    return module, [''.join(LETTER[type_] for type_ in function.params) for function in functions]


def build(work):
    """Compile the pass by itself and return the module."""
    for source in (ROOT / 'selfhost').glob('*.goose'):
        shutil.copy(source, work)
    shutil.copy(ROOT / 'tests/tidy_module.goose', work)
    subprocess.run([COMPILER, work / 'tidy_module.goose', '--target', 'wasm-direct', '-O2', '--wasm-max-pages', '32768',
                    '-o', work / 'tidy.wasm'], check=True, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return work / 'tidy.wasm'


def compare(tidy, work, seeds, steps, functions):
    """Run every module before and after the pass. Returns Node's report."""
    signatures, modules = [], []
    for seed in seeds:
        module, signature = random_module(seed, steps, functions)
        modules.append(module)
        signatures.append([seed, len(module), signature])
    (work / 'before').write_bytes(b''.join(unsigned(len(module)) + module for module in modules))
    with (work / 'before').open('rb') as source, (work / 'after').open('wb') as target:
        subprocess.run(['node', ROOT / 'scripts/run_wasm.mjs', tidy], stdin=source, stdout=target, check=True, timeout=300)
    (work / 'modules.json').write_text(json.dumps(signatures))
    result = subprocess.run(['node', ROOT / 'tests/tidy_fuzz.mjs', work], capture_output=True, text=True, timeout=300)
    if result.returncode:
        raise RuntimeError(result.stderr)
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('first', type=int)
    parser.add_argument('count', type=int)
    parser.add_argument('--steps', default='20,60,160', help='lengths of a function to choose from')
    parser.add_argument('--functions', type=int, default=12, help='functions in a module')
    parser.add_argument('--keep', type=Path, help='directory for the modules that differ')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        steps = [int(step) for step in args.steps.split(',')]
        report = compare(build(work), work, range(args.first, args.first + args.count), steps, args.functions)
        print(json.dumps(report, indent=1))
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            for seed, *_ in report['different']:
                (args.keep / f'{seed}.wasm').write_bytes(random_module(seed, steps, args.functions)[0])
    return 1 if report['different'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
