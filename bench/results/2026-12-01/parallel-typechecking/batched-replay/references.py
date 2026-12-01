"""Find checker ID correspondences in the recorded typed field positions."""
import struct

DOMAINS = ('nodes', 'types', 'symbols', 'scopes', 'tokens', 'text', 'effects',
           'need_frames', 'specializations', 'bindings', 'operators', 'roots',
           'return_roots', 'variables', 'integers', 'binding_work', 'intervals',
           'syntax', 'environments', 'extras', 'need_edges', 'flow')

FIELDS = {
    5: [(8, 8, 1), (112, 8, 1), (24, 8, 0), (32, 8, 0), (128, 8, 0), (136, 8, 0), (48, 8, 4)],
    8: [(0, 4, 0), (4, 4, 0), (8, 4, 0), (12, 4, 0), (16, 4, 1), (20, 4, 0)],
    10: [(0, 8, 4), (8, 8, 1), (16, 8, 0), (24, 8, 3), (48, 8, 2),
         (56, 8, 0), (80, 8, 2), (88, 8, 2), (96, 8, 2), (104, 8, 0)],
    30: [(0, 8, 3), (8, 8, 0), (24, 8, 0), (32, 8, 3), (40, 8, 13)] +
        [(offset, 4, 2) for offset in range(62, 78, 4)],
    31: [(0, 8, 2), (12, 8, 1), (20, 8, 13), (28, 8, 4), (36, 8, 4), (44, 8, 2),
         (52, 8, 4), (60, 8, 21), (68, 8, 21)],
    33: [(0, 4, 0), (4, 4, 2), (12, 4, 11)],
    34: [(0, 4, 11)],
    35: [(0, 4, 11)],
    36: [(0, 8, 0), (8, 8, 2), (24, 8, 6)],
    56: [(0, 8, 0), (16, 8, 2), (32, 8, 12)],
    58: [(0, 8, 0), (8, 8, 2), (16, 8, 9)],  # Links are rebuilt in receiver order.
    61: [(0, 8, 0), (8, 8, 1), (16, 8, 15)],
    64: [(0, 8, 0)],  # The root frame's parent is bound from the receiver's current path.
    65: [(0, 8, 0), (8, 8, 4), (16, 8, 7)],
    71: [(0, 8, 0), (8, 8, 1), (16, 8, 15)],
}


def word(row, offset, width):
    return int.from_bytes(row[offset:offset + width], 'little', signed=True)


def references(left, source, receiver, before, after):
    sender = list(before.spans.values())
    dest = list(after.spans.values())
    inferred = {}
    conflicts = set()

    def add(domain, a, b):
        base, start, end = sender[domain]
        _, target, target_end = dest[domain]
        if start <= a < end or a < base:
            return
        if a >= start or not dest[domain][0] <= b < target:
            return
        if domain == 0 and source != receiver and a >= source:
            return
        key = (domain, a)
        if key in inferred and inferred[key] != b:
            conflicts.add(key)
        inferred[key] = b

    def nodes(a, b, old):
        kind = word(a, 16, 4)
        number = word(a, 60, 4)
        if kind in (17, 38) and number >= 0:
            add(4, word(a, 0, 8), word(b, 0, 8))
        for off in (20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60):
            v, w = word(a, off, 4), word(b, off, 4)
            if off == 56 and old is not None and kind in (17, 38) and word(old, 56, 4) == v:
                continue
            if off == 20:
                add(4, v, w)
            elif off == 48:
                add(1, v, w)
            elif off == 52:
                add(0 if v >= sender[2][2] else 2, v, w)
            elif off == 56:
                add(4 if kind == 17 and number == 1 and word(a, 8, 8) == 0 and word(a, 48, 4) < 0 else 3,
                    v, w)
            elif off == 60 and kind in (18, 19, 30, 32, 43):
                add(1, v, w)
            else:
                add(0, v, w)

    def visit(table, a, b, old=None):
        if table in (4, 46):
            nodes(a, b, old)
        else:
            for off, width, domain in FIELDS.get(table, ()):
                v, w = word(a, off, width), word(b, off, width)
                if table == 8 and off == 0 and v <= -2 and w <= -2:
                    v, w = -2 - v, -2 - w
                elif table == 33 and off == 0 and v <= -10 and w <= -10:
                    domain, v, w = 2, -10 - v, -10 - w
                add(domain, v, w)

    for table in sorted(FIELDS.keys() | {4, 46}):
        a, b = before.tables.get(table), after.tables.get(table)
        if a is None or b is None:
            continue
        if table != 58 and len(a.writes) == len(b.writes):
            for i, j in zip(sorted(a.writes), sorted(b.writes), strict=True):
                x, y = a.writes[i], b.writes[j]
                visit(table, x[1], y[1], x[0])
        if table in (34, 35) and a.resize and b.resize:
            # Their physical tails can have different stretches of default
            # rows before the first matching node or symbol.
            domain, bias = (0, 0) if table == 34 else (2, 9)
            for i in range(a.resize[0], a.resize[1]):
                at = i - bias
                _, start, end = sender[domain]
                if start <= at < end:
                    pos = dest[domain][1] + at - start + bias
                elif domain == 0 and source != receiver and source <= at < start:
                    pos = receiver + at - source + bias
                else:
                    pos = i
                if b.resize[0] <= pos < b.resize[1]:
                    x, y = 4 * (i - a.resize[0]), 4 * (pos - b.resize[0])
                    visit(table, a.appended[x:x + 4], b.appended[y:y + 4])
        elif len(a.appended) == len(b.appended):
            for i in range(0, len(a.appended), a.width):
                visit(table, a.appended[i:i + a.width], b.appended[i:i + b.width])

    stored = {(domain, src): dst for domain, src, dst in left}
    for key in conflicts:
        inferred.pop(key, None)
    for key, value in inferred.items():
        stored.setdefault(key, value)

    def move(domain, source_id):
        _, begin, end = sender[domain]
        if begin <= source_id < end:
            return dest[domain][1] + source_id - begin
        if domain == 0 and source != receiver and source <= source_id < begin:
            return receiver + source_id - source
        return stored.get((domain, source_id), source_id)

    scratch = {}
    a, b = before.tables.get(70), after.tables.get(70)
    if a is not None and b is not None:
        for i, ((v, _), (w, _)) in enumerate(zip(struct.iter_unpack('<qq', a.appended),
                                                 struct.iter_unpack('<qq', b.appended), strict=True)):
            if v == w:
                continue
            matches = [domain for domain in (0, 1, 2, 4, 9, 15) if move(domain, v) == w]
            if not matches and sender[2][0] <= v < sender[2][1] and dest[2][0] <= w < dest[2][1]:
                stored.setdefault((2, v), w)
                matches = [2] if move(2, v) == w else []
            if not matches:
                raise ValueError(f'unknown scratch reference in {receiver} at {i}: {v}, {w}')
            scratch[i] = matches[0]
    return sorted((domain, src, dst) for (domain, src), dst in stored.items()), scratch
