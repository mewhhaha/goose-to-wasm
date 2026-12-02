"""Audit the remaining core arrays needed by a CLI result packet."""
from collections import Counter
import re
import struct

from capture import NODE, changed_rows
from nodes import domains
from tables import SPECS


I32 = struct.Struct("<i")
QWORD = struct.Struct("<q")
TOKEN = struct.Struct("<q5iHBB")
RESULT_PREFIX = b"__goose_result"
FIELDS = {
    # These offsets match the frozen generated C installer.
    "scopes": ((0, "scopes", QWORD), (8, "nodes", QWORD), (24, "nodes", QWORD),
               (32, "scopes", QWORD), (40, "variables", QWORD),
               *((offset, "symbols", I32) for offset in range(62, 78, 4))),
    "roots": ((4, "symbols", I32), (12, "roots", I32)),
    "extras": ((4, "nodes", I32), (8, "nodes", I32), (12, "nodes", I32),
               (16, "types", I32), (20, "nodes", I32)),
    "tokens": ((8, "text", I32),),
}


def map_id(projection, domain, value):
    if value < projection.worker.shared[domain]:
        return value
    return projection.maps[domain].get(value)


def translate(projection, domain, original, spelling=None):
    w = projection.worker
    if domain == "syntax":
        row = NODE.unpack(original)
        refs = domains(w, row)
        # Syntax rows retain the parser's namespace token in the scope
        # slot. It can coexist with a nonnegative checked expression type.
        if row[12] >= w.after[w.tables["scopes"]].length:
            refs[12] = "tokens"
        result = [map_id(projection, reference, value) if reference else value
                  for reference, value in zip(refs, row, strict=True)]
        missing = [i for i, value in enumerate(result) if value is None]
        if missing:
            return original, missing
        return NODE.pack(*result), []

    result = bytearray(original)
    missing = []

    def translate_field(record, offset, reference, bias=0, negative_from=None):
        value, = record.unpack_from(original, offset)
        if negative_from is not None and value <= negative_from:
            resolved = map_id(projection, "symbols" if reference == "roots" else "nodes",
                              negative_from - value)
            resolved = None if resolved is None else negative_from - resolved
        else:
            d = "nodes" if reference == "roots" and offset == 0 else reference
            resolved = map_id(projection, d, value - bias)
            resolved = None if resolved is None else resolved + bias
        if resolved is None:
            missing.append(offset)
            return
        record.pack_into(result, offset, resolved)

    for offset, reference, record in FIELDS[domain]:
        translate_field(record, offset, reference)
    if domain == "scopes":
        for offset in range(78, 94, 4):
            value, = I32.unpack_from(original, offset)
            if value < 0:
                target = map_id(projection, "tokens", -value - 1)
                if target is None:
                    missing.append(offset)
                else:
                    I32.pack_into(result, offset, -target - 1)
    if domain == "tokens":
        if spelling is not None:
            QWORD.pack_into(result, 0, token_hash(spelling))
        end, start = struct.unpack_from("<ii", original, 12)
        if end > 0:
            translate_field(I32, 12, "text", bias=1)
        if original[30] == 1 and start > 0:
            translate_field(I32, 16, "tokens", bias=1)
        else:
            translate_field(I32, 16, "text")
    elif domain == "extras":
        translate_field(I32, 0, "nodes", negative_from=-2)
    elif domain == "roots":
        translate_field(I32, 0, "roots", negative_from=-10)
    return bytes(result), missing


def token_hash(spelling):
    result = 2166136261
    for byte in spelling:
        result = ((result ^ byte) * 16777619) & 0xFFFFFFFF
    return result


def generated_spellings(projection):
    """Use the destination node ID for a generated result binding."""
    worker = projection.worker
    text = worker.after[worker.tables["text"]]
    edits, tokens = {}, {}
    samples = []
    for i in range(worker.count("tokens"), worker.after[worker.tables["tokens"]].length):
        _, begin, end, _, _, _, _, kind, _ = worker.row("tokens", TOKEN, i)
        if kind != 1 or begin < worker.count("text"):
            continue
        spelling = text.data[text.offset + begin:text.offset + end]
        if not spelling.startswith(RESULT_PREFIX):
            continue
        digits = spelling[len(RESULT_PREFIX):]
        assert digits and all(97 <= byte <= 122 for byte in digits)
        source = sum((byte - 97) * 26 ** place for place, byte in enumerate(digits))
        target = map_id(projection, "nodes", source)
        assert target is not None and target >= 0
        out = bytearray()
        remaining = target
        while True:
            remaining, digit = divmod(remaining, 26)
            out.append(97 + digit)
            if not remaining:
                break
        assert len(out) == len(digits), (source, target)
        replacement = RESULT_PREFIX + out
        tokens[i] = replacement
        edits.update((begin + offset, byte) for offset, byte in enumerate(replacement))
        samples.append({"token": i, "worker_node": source, "ordered_node": target,
                        "worker_name": spelling.decode(), "ordered_name": replacement.decode()})
    return edits, tokens, samples


def replay_token_intern(projection, token_spellings):
    """Intern translated tokens against the ordered entry index."""
    w, p = projection.worker, projection.ordered
    old_index = p.before[23]
    size = old_index.length
    assert size > 0 and not size & (size - 1)
    old_tokens, old_text = p.before[p.tables["tokens"]], p.before[p.tables["text"]]
    work_tokens, work_text = w.after[w.tables["tokens"]], w.after[w.tables["text"]]
    index, new_tokens = {}, {}
    inserted = 0

    def bytes_at(table, begin, end):
        assert 0 <= begin <= end <= table.length
        return table.data[table.offset + begin:table.offset + end]

    for src, dst in sorted(projection.maps["tokens"].items(), key=lambda pair: pair[1] or -1):
        if dst is None or dst < old_tokens.length:
            continue
        original = work_tokens.row(src)
        row, missing = translate(projection, "tokens", original, token_spellings.get(src))
        assert not missing, (src, dst, missing)
        _, begin, end, _, _, _, _, kind, _ = TOKEN.unpack(original)
        if kind != 1:
            continue
        name = token_spellings.get(src)
        if name is None:
            name = bytes_at(work_text, begin, end)
        digest = token_hash(name)
        slot = digest & (size - 1)
        while True:
            rep = index.get(slot, old_index.read(I32, slot)[0])
            if rep == 0:
                index[slot] = dst + 1
                rep = dst + 1
                inserted += 1
                break
            if rep - 1 in new_tokens:
                stored_hash, stored_name = new_tokens[rep - 1]
            else:
                stored_hash, begin, end, *_ = old_tokens.read(TOKEN, rep - 1)
                stored_name = bytes_at(old_text, begin, end)
            if stored_hash == digest and stored_name == name:
                break
            slot = (slot + 1) & (size - 1)
        assert (digest, rep) == (QWORD.unpack_from(row)[0], I32.unpack_from(row, 16)[0]), (src, dst)
        new_tokens[dst] = digest, name
    after = p.after[23]
    actual_changes = {i: I32.unpack(new)[0] for i, _, new in changed_rows(old_index, after)}
    return {"new_identifiers": inserted, "new_buckets": len(index), "ordered_changes": len(actual_changes),
            "index_exact": index == actual_changes}


def compare_appends(projection):
    w, p = projection.worker, projection.ordered
    report = {}
    spellings, token_spellings, renamed = generated_spellings(projection)
    for domain in ("text", "tokens", "scopes", "roots", "extras", "syntax"):
        source, target = w.after[w.tables[domain]], p.after[p.tables[domain]]
        start = p.count(domain)
        exact, paired = set(), set()
        missing, different = Counter(), Counter()
        samples = []
        for i, j in projection.maps[domain].items():
            if j is None or j < start or j >= target.length:
                continue
            raw = source.row(i)
            if domain == "text":
                row, absent = (bytes([spellings[i]]) if i in spellings else raw), []
            else:
                row, absent = translate(projection, domain, raw, token_spellings.get(i) if domain == "tokens" else None)
            wanted = target.row(j)
            paired.add(j)
            if not absent and row == wanted:
                exact.add(j)
                continue
            missing.update(absent)
            offsets = [k for k, (a, b) in enumerate(zip(row, wanted, strict=True)) if a != b]
            different.update(offsets)
            if len(samples) < 3:
                samples.append({"worker": i, "ordered": j, "differences": offsets, "missing": absent})
        report[domain] = {"paired": len(paired), "exact": len(exact), "ordered": target.length - start,
                          "missing_fields": missing.most_common(10), "different_bytes": different.most_common(10),
                          "samples": samples}
    report["generated_names"] = renamed
    report["interned_tokens"] = replay_token_intern(projection, token_spellings)
    return report


def table_changes(projection, source_text):
    names = {int(i): name for name, i in re.findall(r"^#define T_([PC]_\w+) (\d+)$", source_text, re.M)}
    w, p = projection.worker, projection.ordered
    result = {}
    for i, (a, b) in enumerate(zip(p.before, p.after, strict=True)):
        c, d = w.before[i], w.after[i]
        p_edits = sum(1 for _ in changed_rows(a, b)) if a.width == b.width and a.length <= b.length else None
        w_edits = sum(1 for _ in changed_rows(c, d)) if c.width == d.width and c.length <= d.length else None
        if a.length == b.length and c.length == d.length and p_edits == w_edits == 0:
            continue
        result[names[i]] = {"ordered_growth": b.length - a.length, "ordered_edits": p_edits,
                            "worker_growth": d.length - c.length, "worker_edits": w_edits}
    return result


def fixed_fields(domain):
    """Cover both references and scalar fields without merging individual bytes."""
    if domain == "scopes":
        return [(i, QWORD) for i in range(0, 56, 8)] + [(56, I32), (60, BYTE), (61, BYTE)] + [
            (i, I32) for i in range(62, 94, 4)]
    if domain == "variables":
        return [(0, QWORD)] + [(i, BYTE) for i in range(8, 12)] + [(i, QWORD) for i in range(12, 84, 8)]
    assert domain == "types"
    return [(i, QWORD) for i in range(0, 144, 8)] + [(144, BYTE), (145, QWORD), (153, I32), (157, I32),
                                                    (161, QWORD), (169, I32)]


BYTE = struct.Struct("<B")


def translate_prefix_record(projection, domain, original):
    if domain == "scopes":
        return translate(projection, domain, original)
    dfields = SPECS[domain]
    if domain == "types":
        kind, = QWORD.unpack_from(original)
        dfields += ((104, "types" if kind in (8, 9) else "symbols"),)
    row = bytearray(original)
    unresolved = set()
    for offset, target in dfields:
        value, = QWORD.unpack_from(original, offset)
        moved = map_id(projection, target, value)
        if moved is None:
            unresolved.add(offset)
        else:
            QWORD.pack_into(row, offset, moved)
    return bytes(row), unresolved


def compare_prefix_mutations(projection, reconstructed=None):
    w, p = projection.worker, projection.ordered
    report = {}
    for domain in ("scopes", "variables", "types"):
        table = p.tables[domain]
        earlier, later = p.before[table], p.after[table]
        patched = {}
        fail = Counter()
        for source, wb, wa in changed_rows(w.before[table], w.after[table]):
            destination = map_id(projection, domain, source)
            if destination is None or not 0 <= destination < earlier.length:
                fail["unmapped_owner"] += 1
                continue
            prior, prior_missing = translate_prefix_record(projection, domain, wb)
            after, after_missing = translate_prefix_record(projection, domain, wa)
            entry = earlier.row(destination)
            next_row = bytearray(entry)
            for offset, record in fixed_fields(domain):
                stop = offset + record.size
                if wb[offset:stop] == wa[offset:stop]:
                    continue
                want = after[offset:stop]
                if offset in after_missing:
                    fail["unmapped_value"] += 1
                    continue
                if want == entry[offset:stop]:
                    continue
                if offset in prior_missing or prior[offset:stop] != entry[offset:stop]:
                    fail["entry_field"] += 1
                    continue
                next_row[offset:stop] = want
            if next_row != entry:
                assert destination not in patched
                patched[destination] = bytes(next_row)
        if reconstructed is not None:
            reconstructed[domain] = patched
        actual = {index: after for index, _, after in changed_rows(earlier, later)}
        expected_keys, proposed_keys = set(actual), set(patched)
        examples = []
        for i in sorted(expected_keys | proposed_keys):
            if actual.get(i) == patched.get(i):
                continue
            left, right = patched.get(i, earlier.row(i)), actual.get(i, earlier.row(i))
            examples.append({"row": i, "fields": [off for off, record in fixed_fields(domain)
                                                  if left[off:off+record.size] != right[off:off+record.size]]})
            if len(examples) == 10:
                break
        report[domain] = {"projected": len(patched), "ordered": len(actual),
                          "exact": sum(actual[i] == patched[i] for i in expected_keys & proposed_keys),
                          "failures": dict(fail), "examples": examples}
    return report
