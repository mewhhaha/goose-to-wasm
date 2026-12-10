#!/usr/bin/env python3
"""Split fixed-layout Direct Wasm regions into independently growing memories."""

import argparse
from pathlib import Path
import re
import struct
import subprocess
import tempfile

PAGE = 65536


def command(*args):
    p = subprocess.run(args, capture_output=True, check=False)
    if p.returncode:
        raise ValueError(p.stderr.decode(errors="replace").strip())
    return p.stdout


def custom_sections(module):
    def leb(at):
        value = shift = 0
        while True:
            byte = module[at]
            at += 1
            value |= (byte & 127) << shift
            if byte < 128:
                return value, at
            shift += 7

    at = 8
    while at < len(module):
        start = at
        kind = module[at]
        length, at = leb(at + 1)
        end = at + length
        if kind == 0:
            name_len, name = leb(at)
            if module[name:name + name_len] not in {b"name", b"branchHints"}:
                yield module[start:end]
        at = end


def data_bytes(wat, addr, size):
    output = bytearray(size)
    pattern = r'^  \(data \(;\d+;\) \(i(?:32|64)\.const (-?\d+)\) "(.*)"\)\)?$'
    for match in re.finditer(pattern, wat, re.M):
        start = int(match[1])
        if start < 0:
            start += 1 << 32
        if start >= addr + size:
            continue
        content = bytearray()
        for byte in re.findall(r'\\[\da-fA-F]{2}|\\.|[^\\]', match[2]):
            if len(byte) == 3:
                content.append(int(byte[1:], 16))
            else:
                content.extend({r'\"': b'"', r'\\': b'\\', r'\n': b'\n', r'\r': b'\r', r'\t': b'\t'}.get(byte, byte.encode()))
        lo, hi = max(start, addr), min(start + len(content), addr + size)
        if lo < hi:
            output[lo - addr:hi - addr] = content[lo - start:hi - start]
    return output


def global_value(wat, name):
    export = re.search(rf'^  \(export "{re.escape(name)}" \(global (\d+)\)\)$', wat, re.M)
    if export is None:
        return None
    definition = re.search(rf'^  \(global \(;{export[1]};\).* \(i(?:32|64)\.const (-?\d+)\)\)$', wat, re.M)
    if definition is None:
        raise ValueError(f"expected an integer initializer for {name}")
    return int(definition[1])


def dispatch(banks, index, arm):
    """An indexed dispatch whose arms all return from their enclosing function."""
    labels = [f"$bank{bank}" for bank in range(banks)]
    body = [f"block {label}" for label in reversed(labels)]
    body += [f"local.get {index}", f"br_table {' '.join(labels)} {labels[-1]}"]
    for bank in range(banks):
        body += ["end", arm(bank), "return"]
    return "\n".join(body)


def helpers(addr, ranges, initial, maximum, pages):
    wide = addr == "i64"
    region_count = len(ranges) - 1
    metadata = region_count + 1
    banks = metadata + 1
    footer = 32 if wide else 16
    scratch = ((region_count * footer + PAGE - 1) // PAGE) * PAGE
    auxiliary_pages = scratch // PAGE + 1
    if initial + auxiliary_pages > pages:
        raise ValueError("page budget is smaller than the initial memory and metadata")
    start = ranges[0]
    stride = ranges[1] - start
    if any(b != start + i * stride for i, b in enumerate(ranges[:-1])):
        raise ValueError("input must use the equal-region layout")
    addr_limit = min(maximum * PAGE, 2 ** (64 if wide else 32) - 1)
    if stride <= footer or ranges[-1] != maximum * PAGE or ranges[-1] - ranges[-2] < footer:
        raise ValueError("invalid Direct Wasm region table")
    extend = "" if wide else "i64.extend_i32_u"
    wrap = "" if wide else "i32.wrap_i64"
    memtype = " i64" if wide else ""
    stack_pages = max(initial, min(pages, (start + PAGE - 1) // PAGE))
    text = [f"(memory{memtype} {initial} {stack_pages})"]
    for bank in range(region_count):
        bank_max = (ranges[bank + 1] - ranges[bank] - footer + PAGE - 1) // PAGE
        text.append(f"(memory{memtype} 0 {min(bank_max, pages)})")
    text.append(f"(memory{memtype} {auxiliary_pages} {auxiliary_pages})")
    for bank in range(1, banks):
        text.append(f'(export "goose.memory.{bank}" (memory {bank}))')
    text.append(f'''
(global $mm_virtual_pages (mut {addr}) ({addr}.const {initial}))
(global $mm_pages (export "goose.memory_pages") (mut i64) (i64.const {initial + auxiliary_pages}))
(func $mm_virtual_grow (param $delta {addr}) (result {addr})
  {addr}.const {maximum} global.get $mm_virtual_pages {addr}.sub local.get $delta {addr}.lt_u
  if {addr}.const -1 return end
  global.get $mm_virtual_pages
  global.get $mm_virtual_pages local.get $delta {addr}.add global.set $mm_virtual_pages)
(func $mm_touch (param $bank i32) (param $end i64)
  (local $old i64) (local $need i64) (local $delta i64)
  local.get $end i64.const 65535 i64.add i64.const 16 i64.shr_u local.set $need
  {dispatch(banks, '$bank', lambda bank: touch(bank, addr, extend, wrap, pages))})
(func $mm_locate (export "goose.memory_locate")
  (param $addr {addr}) (param $size {addr}) (param $imm i64) (result i32 {addr})
  (local $absolute i64) (local $len i64) (local $bound i64)
  (local $region i64) (local $begin i64) (local $end i64) (local $off i64) (local $bank i32)
  global.get $mm_virtual_pages {extend} i64.const 16 i64.shl local.set $bound
  local.get $addr {extend} local.tee $absolute local.get $bound i64.gt_u
  if unreachable end
  local.get $imm local.get $bound local.get $absolute i64.sub i64.gt_u
  if unreachable end
  local.get $absolute local.get $imm i64.add local.set $absolute
  local.get $size {extend} local.tee $len local.get $bound local.get $absolute i64.sub i64.gt_u
  if unreachable end
  local.get $len i64.eqz if i32.const 0 {addr}.const 0 return end
  local.get $absolute i64.const {addr_limit} i64.gt_u if unreachable end
  local.get $absolute i64.const {start} i64.lt_u
  if
    i64.const {start} local.set $end
    local.get $absolute local.set $off
  else
    local.get $absolute i64.const {start} i64.sub i64.const {stride} i64.div_u local.set $region
    local.get $region i64.const {region_count - 1} i64.ge_u
    if
      i64.const {region_count - 1} local.set $region
      i64.const {ranges[-1]} local.set $end
    else
      local.get $region i64.const 1 i64.add i64.const {stride} i64.mul i64.const {start} i64.add local.set $end
    end
    local.get $end i64.const {footer} i64.sub local.set $begin
    local.get $absolute local.get $begin i64.ge_u
    if
      i32.const {metadata} local.set $bank
      local.get $absolute local.get $begin i64.sub local.get $region i64.const {footer} i64.mul i64.add local.set $off
    else
      local.get $region i32.wrap_i64 i32.const 1 i32.add local.set $bank
      local.get $absolute local.get $region i64.const {stride} i64.mul i64.const {start} i64.add i64.sub local.set $off
      local.get $begin local.set $end
    end
  end
  local.get $len local.get $end local.get $absolute i64.sub i64.gt_u if unreachable end
  local.get $bank local.get $off local.get $len i64.add call $mm_touch
  local.get $bank local.get $off {wrap})
''')
    text.append(bulk_helpers(addr, banks, metadata, scratch))
    return banks, "\n".join(text)


def touch(bank, addr, extend, wrap, pages):
    return f'''
  memory.size {bank} {extend} local.tee $old local.get $need i64.ge_u if return end
  local.get $need local.get $old i64.sub local.tee $delta
  i64.const {pages} global.get $mm_pages i64.sub i64.gt_u if unreachable end
  local.get $delta {wrap} memory.grow {bank} {addr}.const -1 {addr}.eq if unreachable end
  global.get $mm_pages local.get $delta i64.add global.set $mm_pages'''


def bulk_helpers(addr, banks, scratch_bank, scratch):
    return f'''
(func $mm_fill (param $dst {addr}) (param $value i32) (param $len {addr})
  (local $bank i32) (local $off {addr})
  local.get $dst local.get $len i64.const 0 call $mm_locate local.set $off local.set $bank
  {dispatch(banks, '$bank', lambda bank: f'local.get $off local.get $value local.get $len memory.fill {bank}')})
(func $mm_same (param $bank i32) (param $dst {addr}) (param $src {addr}) (param $len {addr})
  {dispatch(banks, '$bank', lambda bank: f'local.get $dst local.get $src local.get $len memory.copy {bank} {bank}')})
(func $mm_to_scratch (param $bank i32) (param $off {addr}) (param $len {addr})
  {dispatch(banks, '$bank', lambda bank: f'{addr}.const {scratch} local.get $off local.get $len memory.copy {scratch_bank} {bank}')})
(func $mm_from_scratch (param $bank i32) (param $off {addr}) (param $len {addr})
  {dispatch(banks, '$bank', lambda bank: f'local.get $off {addr}.const {scratch} local.get $len memory.copy {bank} {scratch_bank}')})
(func $mm_copy (param $dst {addr}) (param $src {addr}) (param $len {addr})
  (local $db i32) (local $sb i32) (local $n {addr})
  local.get $dst local.get $len i64.const 0 call $mm_locate local.set $dst local.set $db
  local.get $src local.get $len i64.const 0 call $mm_locate local.set $src local.set $sb
  local.get $db local.get $sb i32.eq if
    local.get $db local.get $dst local.get $src local.get $len call $mm_same return
  end
  loop
    local.get $len {addr}.const {PAGE} local.get $len {addr}.const {PAGE} {addr}.lt_u select local.set $n
    local.get $sb local.get $src local.get $n call $mm_to_scratch
    local.get $db local.get $dst local.get $n call $mm_from_scratch
    local.get $src local.get $n {addr}.add local.set $src
    local.get $dst local.get $n {addr}.add local.set $dst
    local.get $len local.get $n {addr}.sub local.tee $len {addr}.const 0 {addr}.ne br_if 0
  end)
'''


def scalar_helper(name, operation, addr, size, align, lane, banks):
    value = operation.split(".")[0]
    store = ".store" in operation
    vector_lane = lane is not None
    takes_value = store or vector_lane
    param = f"(param $value {value})" if takes_value else ""
    result = f"(result {value})" if not store else ""
    lane_arg = "" if lane is None else f" {lane}"
    body = dispatch(banks, '$bank', lambda bank: (
        'local.get $off ' + ('local.get $value ' if takes_value else '')
        + f'{operation} {bank} align={align}{lane_arg}'
    ))
    return f'''
(func {name} (param $addr {addr}) {param} (param $imm i64) {result}
 (local $bank i32) (local $off {addr})
 local.get $addr {addr}.const {size} local.get $imm call $mm_locate local.set $off local.set $bank
 {body})'''


def rewrite(wat, budget):
    pattern = r'^  \(memory \(;0;\)( i64)? (\d+) (\d+)\)$'
    memory = list(re.finditer(pattern, wat, re.M))
    if len(memory) != 1 or len(re.findall(r'^  \(memory ', wat, re.M)) != 1:
        raise ValueError("expected one locally defined Direct Wasm memory with a maximum")
    memory = memory[0]
    addr = "i64" if memory[1] else "i32"
    width = 8 if memory[1] else 4
    count = global_value(wat, "goose.region_count")
    if count is None:
        raise ValueError("compile a region-using module with --wasm-region-stats")
    if count == 0:
        return None
    table = global_value(wat, "goose.region_table")
    if table is None:
        raise ValueError("missing region table")
    ranges = struct.unpack(f"<{count+1}{'Q' if width == 8 else 'I'}", data_bytes(wat, table, (count + 1) * width))
    banks, extra = helpers(addr, ranges, int(memory[2]), int(memory[3]), budget)
    functions = {}
    memop = re.compile(r'^([ ]*)((?:i32|i64|f32|f64|v128)\.(?:load|store)[^ ]*)(?: (.*))?$')
    replacements = {"memory.copy": "call $mm_copy", "memory.fill": "call $mm_fill",
                    "memory.size": "global.get $mm_virtual_pages", "memory.grow": "call $mm_virtual_grow"}
    body = (wat[:memory.start()] + wat[memory.end():]).rstrip().removesuffix(")")
    for line in body.splitlines():
        instruction = line.lstrip().rstrip(")")
        suffix = ")" * (len(line.lstrip()) - len(instruction))
        if instruction in replacements:
            yield "    " + replacements[instruction] + suffix
            continue
        if instruction.startswith("memory."):
            raise ValueError(f"unsupported memory instruction: {instruction}")
        match = memop.fullmatch(line.removesuffix(suffix) if suffix else line)
        if not match:
            if ".atomic." in instruction.split(" ", 1)[0]:
                raise ValueError(f"unsupported atomic instruction: {instruction}")
            yield line
            continue
        indent, op, args = match.groups()
        value, code = op.split(".")
        width_match = re.search(r'(?:load|store)(8|16|32|64)', code)
        size = int(width_match[1]) // 8 if width_match else int(value[1:]) // 8
        if re.search(r'x[1248]_[su]$', code):
            size *= int(re.search(r'x([1248])', code)[1])
        align, offset, lane = size, 0, None
        for arg in (args or "").split():
            if arg.startswith("offset="):
                offset = int(arg[7:])
            elif arg.startswith("align="):
                align = int(arg[6:])
            elif code.endswith("_lane") and arg.isdecimal() and lane is None:
                lane = int(arg)
            else:
                raise ValueError(f"unsupported memory operand: {instruction}")
        key = (op, size, align, lane)
        name = functions.setdefault(key, f"$mm_access_{len(functions)}")
        yield f"{indent}i64.const {offset}"
        yield f"{indent}call {name}{suffix}"
    yield extra
    for (op, size, align, lane), name in functions.items():
        yield scalar_helper(name, op, addr, size, align, lane, banks)
    yield ")"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pages", type=int, required=True, help="physical page budget per instance")
    args = parser.parse_args()
    if args.pages <= 0:
        parser.error("--pages must be positive")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            text = Path(tmp) / "split.wat"
            output = Path(tmp) / "split.wasm"
            source = args.input.read_bytes()
            wat = command("wasm2wat", str(args.input)).decode()
            with text.open("w") as f:
                for line in rewrite(wat, args.pages):
                    f.write(line + "\n")
            if text.stat().st_size == 0:
                result = source
            else:
                command("wat2wasm", str(text), "-o", str(output))
                result = output.read_bytes() + b"".join(custom_sections(source))
            args.output.write_bytes(result)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
