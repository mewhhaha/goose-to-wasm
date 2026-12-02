"""Read the compiler's observational CLI snapshots and allocation events."""
from dataclasses import dataclass, field
import mmap
import struct


DOMAINS = (
    "nodes", "types", "symbols", "scopes", "tokens", "text", "effects", "frames",
    "specializations", "bindings", "operations", "roots", "returns", "variables",
    "integer_work", "binding_work", "interval_work", "syntax", "environments",
    "extras", "edges", "flow",
)
NODE = struct.Struct("<qq12i")
SPEC = struct.Struct("<qqqQQqq")
SYMBOL = struct.Struct("<14q")


@dataclass(frozen=True)
class Table:
    data: mmap.mmap
    offset: int
    width: int
    length: int

    def row(self, index):
        assert 0 <= index < self.length, (index, self.length)
        pos = self.offset + index * self.width
        return self.data[pos:pos + self.width]

    def read(self, record, index):
        assert 0 <= index < self.length and record.size == self.width
        return record.unpack_from(self.data, self.offset + index * self.width)


def snapshot(path):
    with path.open("rb") as stream:
        data = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
    assert data[:8] == b"GOOSECLI", path
    count, = struct.unpack_from("<q", data, 8)
    tables = []
    offset = 16
    for _ in range(count):
        width, length = struct.unpack_from("<qq", data, offset)
        offset += 16
        assert width >= 0 and length >= 0 and (width or not length), (path, width, length)
        tables.append(Table(data, offset, width, length))
        offset += width * length
    assert offset == len(data), path
    return tables


@dataclass
class Event:
    tag: int
    entry: int
    begin: tuple
    exit: int = -1
    end: tuple = ()
    children: list = field(default_factory=list)


@dataclass
class Capture:
    before: list
    after: list
    tables: dict
    shared: dict
    events: list
    calls: list
    context: dict

    def count(self, domain):
        return self.before[self.tables[domain]].length

    def row(self, domain, record, index):
        return self.after[self.tables[domain]].read(record, index)


def load(prefix, role):
    before, after = (snapshot(prefix.with_suffix(f".{role}.{stage}")) for stage in ("before", "after"))
    rows = prefix.with_suffix(f".{role}.events").read_text().splitlines()
    shared, tables = [line.split()[1:] for line in rows[:2]]
    assert len(shared) == len(tables) == len(DOMAINS)
    roots, stack, calls = [], [], []
    context = {}
    for line in rows[2:]:
        tag, *nums = line.split()
        nums = list(map(int, nums))
        if tag in ("entry", "exit"):
            assert len(nums) == 5 and tag not in context, line
            context[tag] = dict(zip(("path", "owner", "scope", "flow", "expansion"), nums, strict=True))
            continue
        if tag == "call":
            calls.append(nums)
            continue
        assert tag == "event", line
        category, node, *coords = nums
        assert len(coords) == len(DOMAINS)
        if category % 2:
            event = Event(category, node, tuple(coords))
            (stack[-1].children if stack else roots).append(event)
            stack.append(event)
        else:
            assert stack and stack[-1].tag + 1 == category, line
            event = stack.pop()
            event.exit = node
            event.end = tuple(coords)
    assert roots and not stack
    return Capture(before, after, dict(zip(DOMAINS, map(int, tables), strict=True)),
                   dict(zip(DOMAINS, map(int, shared), strict=True)), roots, calls, context)


def accepted_imports(path):
    data = path.read_bytes()
    assert data[:8] == b"GOOSEMAP", path
    offset = 8
    for domain in DOMAINS:
        first, count, plen = struct.unpack_from("<3q", data, offset)
        offset += 24
        assert first >= 0 and count >= 0 and plen >= 0
        values = struct.unpack_from(f"<{count}q", data, offset)
        offset += count * 8
        yield domain, first, plen, values
    assert offset == len(data), path


def changed_rows(before, after):
    """Yield the existing rows whose source bytes actually changed."""
    assert before.width == after.width and before.length <= after.length
    width = before.width
    for first in range(0, before.length, 256):
        count = min(256, before.length - first)
        early = before.offset + first * width
        late = after.offset + first * width
        if before.data[early:early + count * width] == after.data[late:late + count * width]:
            continue
        for index in range(first, first + count):
            a, b = before.row(index), after.row(index)
            if a != b:
                yield index, a, b
