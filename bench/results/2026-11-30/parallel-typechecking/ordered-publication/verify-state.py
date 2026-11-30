"""Compare native state after an adopted and a serial callee return."""
import argparse
import json
from pathlib import Path
import struct

import numpy as np

from images import load_images
from inventory import scalars
from publish import EMPTY_OR_SCRATCH, CACHES

SCALAR_CACHE = {
    "Program.type_scan_stamp", "Checker.effect_table_used", "Checker.list_item",
    "Checker.list_index", "Checker.list_other_item", "Checker.list_other_index",
    "Checker.eff_root0", "Checker.eff_kind0", "Checker.eff_root1", "Checker.eff_kind1",
    *(f"Checker.{key}" for key in CACHES),
}
ACTIVE = {
    "Checker.checking": ("Checker", "checking_count"),
    "Checker.loop_stack": ("Checker", "loop_count"),
    "Program.instantiation_stack": ("Program", "instantiation_depth"),
}
PREFIX = {"Checker.integer_work", "Checker.binding_work", "Checker.interval_work"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--layout", type=Path, default=Path("layout.h"))
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    [reference] = load_images(args.images/"reference", args.layout, ("ordered-out",))
    before, adopted = load_images(args.images/"adopt", args.layout, ("ordered-in","adopted"))
    result = dict(identical={}, cache_or_inactive={}, scalars={"identical": [], "cache": []})
    scalar_values = {}
    for group, suffix in (("Program","model"), ("Checker","checker")):
        old = getattr(reference,group.lower())
        new = getattr(adopted,group.lower())
        pos=0
        for name,size,ref in scalars(args.sources / f"{suffix}.goose",group):
            if not ref:
                full=f"{group}.{name}"
                same=bytes(old[pos:pos+size])==bytes(new[pos:pos+size])
                if same:
                    result["scalars"]["identical"].append(full)
                else:
                    assert full in SCALAR_CACHE, full
                    result["scalars"]["cache"].append(full)
                if size==8:
                    scalar_values[group,name]=struct.unpack_from("<q",new,pos)[0]
            pos+=size
        assert pos==len(old)==len(new)
    for name in reference.tables:
        r, a, initial = (img[name] for img in (reference,adopted,before))
        if np.array_equal(r,a):
            result["identical"][name]=len(a)
        else:
            assert name in EMPTY_OR_SCRATCH, name
            if name in ACTIVE:
                active=scalar_values[ACTIVE[name]]
                assert np.array_equal(r[:active],a[:active]), (name,active)
            if name in PREFIX:
                assert np.array_equal(r[:len(initial)],a)
            result["cache_or_inactive"][name]={"ordered":len(r),"adopted":len(a)}
    args.out.write_text(json.dumps(result, indent=2)+"\n")
    print("Exact arrays:", len(result["identical"]))
    print("Cache or inactive arrays:", len(result["cache_or_inactive"]))


if __name__ == "__main__":
    main()
