"""Instrument first entries in each private instance of the frozen Goose guest."""

from pathlib import Path
import sys
import json
from io import BytesIO


def u(n):
    return bytes([n]) if n < 128 else bytes([128 | (n & 127)]) + u(n >> 7)


def read(s):
    h = s.read(1)[0]
    return h if h < 128 else (h & 127) | (read(s) << 7)


def vec(data):
    return u(len(data)) + data


def sections(s):
    while section := s.read(1):
        yield section, s.read(read(s))


def instrument(wasm):
    s = BytesIO(wasm)
    result = s.read(8)
    sec = list(sections(s))
    n = read(BytesIO(dict(sec)[b"\x0a"]))
    for id_, data in sec:
        if id_ == b"\x06":
            f = BytesIO(data)
            globals_ = read(f)
            data = u(globals_ + n) + f.read() + b"\x7f\x01\x41\x00\x0b" * n
        if id_ == b"\x0a":
            f = BytesIO(data)
            assert read(f) == n
            bodies = []
            sizes = []
            for i in range(n):
                body = f.read(read(f))
                sizes.append(len(body))
                b = BytesIO(body)
                for _ in range(read(b)):
                    read(b)
                    b.read(1)
                # Print a fixed-width number once per instance using goose.print_u64.
                # All values are positive three-byte signed LEBs.
                g = u(globals_ + i)
                mark = (
                    b"\x23"
                    + g
                    + b"\x45\x04\x40\x41\x01\x24"
                    + g
                    + b"\x42"
                    + u(20000 + i)
                    + b"\x10\x02\x0b"
                )
                bodies.append(vec(body[: b.tell()] + mark + b.read()))
            data = u(n) + b"".join(bodies)
        result += id_ + vec(data)
    return result, sizes


if __name__ == "__main__":
    source, output, sizes = map(Path, sys.argv[1:])
    wasm, lengths = instrument(source.read_bytes())
    output.write_bytes(wasm)
    sizes.write_text(json.dumps(lengths) + "\n")
