"""Show table writes and scalar state before and after each closure."""
import argparse
import json
from pathlib import Path
import re
import struct

import numpy as np

from images import load_images


def scalars(source, name):
    text = source.read_text()
    block = re.search(rf"^struct {name} \{{(.*?)^\}}", text, re.M | re.S)[1]
    code = re.sub(r"//[^\n]*", "", block)
    fields = re.findall(r"\b(\w+):\s*(\w+(?:\[>\.\.\]&)?)(?=[ ,\n=])", code)
    widths = {"i64": 8, "bool": 1, "CheckList": 24}
    return [(field, widths[kind] if not kind.endswith("[>..]&") else 8,
             kind.endswith("[>..]&")) for field, kind in fields]


def inventory(images, sources):
    tables, records = {}, {}
    fork, worker, before, after = images
    for name in fork.tables:
        if not any(len(x[name]) for x in images):
            continue
        lens = [len(x[name]) for x in images]
        widths = [x[name].shape[1] for x in images]
        record = {"lengths": lens, "widths": widths}
        for a, b, mode in [(fork, worker, "worker"), (before, after, "ordered")]:
            n = min(len(a[name]), len(b[name]))
            if n:
                mask = (a[name][:n] != b[name][:n]).any(axis=1)
                record[mode+"_writes"] = int(mask.sum())
                record[mode+"_first_writes"] = np.flatnonzero(mask)[:7].tolist()
        tables[name] = record
    for name, suffix in (("Program", "model"), ("Checker", "checker")):
        fields = scalars(sources / f"{suffix}.goose", name)
        image = [getattr(x, name.lower()) for x in images]
        pos = 0
        for key, width, ref in fields:
            assert pos + width <= len(image[0]), (name, key, pos, width)
            if not ref:
                code = {1: "<B", 8: "<q", 24: "<qqq"}[width]
                values = [struct.unpack_from(code, r, pos) for r in image]
                if len(set(values)) > 1:
                    records[f"{name}.{key}"] = [v[0] if len(v)==1 else list(v) for v in values]
            pos += width
        assert all(len(r)==pos for r in image)
    return dict(tables=tables, scalars=records)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--images", type=Path, default=Path("images"))
    p.add_argument("--layout", type=Path, default=Path("layout.h"))
    p.add_argument("--sources", type=Path, required=True)
    p.add_argument("--out", type=Path, default=Path("inventory.json"))
    opts = p.parse_args()
    data = inventory(load_images(opts.images, opts.layout), opts.sources)
    opts.out.write_text(json.dumps(data, indent=2)+"\n")
    for k,row in data["tables"].items():
        lengths=row["lengths"]
        print(k,row.get("worker_writes",0),row.get("ordered_writes",0),lengths[1]-lengths[0],lengths[3]-lengths[2])
    print(json.dumps(data["scalars"], indent=2))


if __name__ == "__main__":
    main()
