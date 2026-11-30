"""Verify the live adopted state against an independent ordered call."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

CACHE = {"Program.type_properties","Program.type_scan_marks","Program.enum_fixed_cache",
         "Checker.effect_table"}
STACK = {
    "Program.instantiation_stack":("Program","instantiation_depth"),
    "Checker.checking":("Checker","checking_count"),
    "Checker.loop_stack":("Checker","loop_count"),
    "Checker.narrowed_variables":("Checker","narrowed_count"),
}
WORK = {"Checker.integer_work","Checker.binding_work","Checker.interval_work"}
SCRATCH_FIELDS = {
    "Program":{"type_scan_stamp"},
    "Checker":{"flow_clock","effect_table_used","list_first","list_index","list_item","list_other_first",
               "list_other_index","list_other_item","eff_fn0","eff_root0","eff_kind0","eff_fn1",
               "eff_root1","eff_kind1"},
}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("reference","adopted","layout","sources","prior","out"):
        p.add_argument("--"+key,type=Path,required=True)
    args=p.parse_args()
    sys.path.insert(0,str(args.prior.resolve()))
    from images import load_images
    from publish import offsets,VARIABLE
    from relocate import BINDING,typed

    ref, = load_images(args.reference,args.layout,("ordered-out",))
    base, live = load_images(args.adopted,args.layout,("ordered-in","adopted"))
    scalar = offsets(args.sources)
    report = dict(exact={},inactive={},variable_clock={},binding_scratch={},scalar_diffs={})
    for group,(_,schema) in scalar.items():
        old,new=(getattr(x,group.lower()) for x in (ref,live))
        for field,(at,span) in schema.items():
            rv,nv=bytes(old[at:at+span]),bytes(new[at:at+span])
            if rv != nv:
                assert field in SCRATCH_FIELDS[group], (group,field)
                report["scalar_diffs"][f"{group}.{field}"]=[
                    int.from_bytes(v,"little",signed=span>1) for v in (rv,nv)]
    for name in ref.tables:
        r,a,b=ref[name],live[name],base[name]
        if np.array_equal(r,a):
            report["exact"][name]=len(a)
            continue
        if name in CACHE:
            report["inactive"][name]=[len(r),len(a)]
        elif name in STACK or name in WORK:
            assert np.array_equal(a,b),name
            if name in STACK:
                group,field=STACK[name]
                at,span=scalar[group][1][field]
                count=int.from_bytes(getattr(ref,group.lower())[at:at+span],"little",signed=True)
            else:
                count=len(b)
            assert np.array_equal(a[:count],r[:count]), (name,count)
            report["inactive"][name]=[len(r),len(a)]
        elif name == "Checker.variables":
            r,a=(typed(x,name,VARIABLE) for x in (ref,live))
            assert len(r)==len(a)
            for key in VARIABLE.names:
                n=int(np.count_nonzero(r[key]!=a[key]))
                if n:
                    assert key in ("born","seen"), (name,key,n)
                    report["variable_clock"][key]=n
            ref_clock, live_clock=report["scalar_diffs"]["Checker.flow_clock"]
            assert live_clock >= ref_clock
            n=len(b)
            assert np.all(a["born"][:n]==r["born"][:n])
            assert np.all(a["born"][n:][1:]>=a["born"][n:][:-1])
            assert np.all(a["born"][n:]<=live_clock)
        elif name == "Checker.bindings":
            r,a=(typed(x,name,BINDING) for x in (ref,live))
            assert len(r)==len(a)
            for key in BINDING.names:
                n=int(np.count_nonzero(r[key]!=a[key]))
                if n:
                    assert key=="next",(key,n)
                    report["binding_scratch"][key]=n
        else:
            raise AssertionError(name)
    args.out.write_text(json.dumps(report,indent=2)+"\n")
    print(f"Matched {len(report['exact'])} arrays exactly. Audited {len(report['inactive'])} scratch arrays.")


if __name__=="__main__":
    main()
