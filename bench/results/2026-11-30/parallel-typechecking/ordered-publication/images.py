"""Read the native checker image rows emitted by capture.c."""
from pathlib import Path
import re
import struct

import numpy as np


STAGES = ("fork", "worker", "ordered-in", "ordered-out")
MAGIC = 0x31474F4C445255


class Image:
    def __init__(self, path, names):
        self.data = np.memmap(path, mode="r", dtype="u1")
        magic, count, p_size, c_size = struct.unpack_from("<QQQQ", self.data)
        assert (magic, count) == (MAGIC, len(names)), path
        self.program = self.data[32:32 + p_size]
        self.checker = self.data[32 + p_size:32 + p_size + c_size]
        cursor = 32 + p_size + c_size
        self.tables = {}
        for name in names:
            length, width = struct.unpack_from("<QQ", self.data, cursor)
            cursor += 16
            limit = cursor + length * width
            assert limit <= len(self.data), (name, path)
            self.tables[name] = self.data[cursor:limit].reshape(length, width)
            cursor = limit
        assert cursor == len(self.data), (path, cursor, len(self.data))

    def __getitem__(self, table):
        return self.tables[table]


def load_images(directory, layout, stages=STAGES):
    labels = re.findall(r"offsetof\(Delta(Program|Checker),f\d+\), /\* (\w+) \*/", layout.read_text())
    names = [f"{prefix}.{name}" for prefix, name in labels]
    assert names and len(set(names)) == len(names)
    return [Image(directory / f"{stage}.bin", names) for stage in stages]


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--images", type=Path, default=Path("images"))
    p.add_argument("--layout", type=Path, default=Path("layout.h"))
    opts = p.parse_args()
    files = load_images(opts.images, opts.layout)
    for name in files[0].tables:
        lens = [len(x[name]) for x in files]
        widths = {x[name].shape[1] for x in files}
        if any(lens):
            print(f"{name:32}", sorted(widths), *lens,
                  "adds", lens[1]-lens[0], lens[3]-lens[2])
