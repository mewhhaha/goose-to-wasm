#!/usr/bin/env python3
"""Finite executable model of the direct-root q4/q6 fragment, not a Goose run.
Source: checker_lifetimes.goose at a6b0f154 and 8396dec. The model translates
only the singleton branches of life_class_answer_roots/life_alias_deep.
Unsupported dynamic paths are rejected rather than approximated as proofs.
"""
from dataclasses import dataclass, replace
from itertools import product
import json

@dataclass(frozen=True)
class Root:
    id: int
    kind: str  # concrete, parameter, class, global-bound, static
    contents: int = 0
    live_contents: int = 0
    active: bool = False
    depth: int = 1

@dataclass(frozen=True)
class Mapping:
    root: Root
    set_id: int
    entry_root: int
    exact: bool = True
    component: int = -1
    count: int = 1
    direct: bool = True
    plain: bool = True


def canonical(m):
    return (m.direct and m.count == 1 and m.root.kind == 'concrete'
            and m.root.id > 0 and m.exact and m.component == -1
            and m.plain and m.entry_root == m.root.id and m.set_id > 0)


def source_q4(a, b):
    """Ordinary singleton path, limited to concrete non-bound roots;
    also models the parameter-frame activation counterexample separately.
    For distinct exact concrete roots life_class_alias ends in false.
    """
    if a.set_id == b.set_id:
        return a.root.id != 0
    if not a.root.id or not b.root.id:
        return False
    for x, y in ((a, b), (b, a)):
        if x.root.kind == 'parameter':
            # target_type=-1 witness: no type filter
            return x.root.active and x.root.depth >= y.root.depth
    if a.root.id == b.root.id:
        return not (a.exact and b.exact and a.component >= 0 and b.component >= 0
                    and a.component != b.component)
    if a.root.kind != 'concrete' or b.root.kind != 'concrete' or not a.exact or not b.exact:
        raise ValueError('unsupported source path')
    return False


def source_q6(a, subject):
    if not a.direct or a.count != 1 or not a.exact or a.root.id == 0:
        return False
    if a.root.id == subject:
        return a.entry_root >= 0 or a.component < 0
    if a.root.kind == 'class' and a.root.active:
        raise ValueError('recursive query; excluded')
    return False


def proof(q, a, b=None, subject=None):
    if not canonical(a):
        return None
    if q == 4 and b is not None and canonical(b):
        return a.root.id == b.root.id
    if q == 6 and subject is not None:
        return a.root.id == subject
    return None


def portable_gate(*, discovery=False, certificate_phase=True, version=7,
                  checked_version=7, generation=4, checked_generation=4,
                  checked_act=-2, checked_roots=0, back_edge=False,
                  unkeyed=False, unknown_stores=False, frozen=True,
                  prepared=True, hydrated=False, worker=False, merged=False,
                  normal_hit=False, stored_changed=True, supported=True):
    return (not discovery and certificate_phase and version == checked_version
            and checked_version >= 0 and generation == checked_generation
            and checked_act == -2 and checked_roots == 0 and not back_edge
            and not unkeyed and not unknown_stores and frozen and prepared
            and not hydrated and not worker and not merged and not normal_hit
            and stored_changed and supported)


def run():
    # A canonical set has the same ID for the same root. Storage facts and
    # activation flags change independently between the simulated phases.
    direct = [Mapping(Root(r, 'concrete'), r+10, r) for r in range(1, 5)]
    changes = list(product((0, 1, 5), (0, 2, 9), (False, True)))
    q4 = q6 = noncautious4 = noncautious6 = 0
    for a0,b0 in product(direct, repeat=2):
        old = source_q4(a0,b0)
        for (c1,l1,f1),(c2,l2,f2) in product(changes,repeat=2):
            # Shared root must have shared metadata, even in a model.
            if a0.root.id == b0.root.id and (c1,l1,f1)!=(c2,l2,f2):
                continue
            a=replace(a0,root=replace(a0.root,contents=c1,live_contents=l1,active=f1))
            b=replace(b0,root=replace(b0.root,contents=c2,live_contents=l2,active=f2))
            assert source_q4(a,b)==proof(4,a,b)==old
            q4+=1; noncautious4+=not old
    for a0, subject, (c,l,f) in product(direct,range(0,6),changes):
        a=replace(a0,root=replace(a0.root,contents=c,live_contents=l,active=f))
        old=source_q6(a0,subject)
        assert source_q6(a,subject)==proof(6,a,subject=subject)==old
        q6+=1; noncautious6+=old
    a=direct[0]; b=direct[1]
    excluded = {
        'static':replace(a,root=Root(0,'static'),entry_root=0),
        'parameter':replace(a,root=Root(1,'parameter')),
        'class':replace(a,root=Root(1,'class')),
        'global-bound':replace(a,root=Root(1,'global-bound')),
        'inexact':replace(a,exact=False),
        'component':replace(a,component=0),
        'multi-root':replace(a,count=2),
        'derived':replace(a,direct=False),
        'noncanonical':replace(a,plain=False),
        'missing-map-root':replace(a,entry_root=-1),
        'mismatched-map-root':replace(a,entry_root=2),
        'invalid-set':replace(a,set_id=0),
    }
    for name,m in excluded.items():
        assert proof(4,m,b) is None, name
        assert proof(4,b,m) is None, name
        assert proof(6,m,subject=1) is None, name
    assert all(proof(q,a,b,1) is None for q in (0,1,2,3,5,7))
    gate_failures = {'discovery':True,'certificate_phase':False,'version':8,
        'checked_version':-1,'generation':5,'checked_act':9,'checked_roots':-1,
        'back_edge':True,'unkeyed':True,'unknown_stores':True,'frozen':False,
        'prepared':False,'hydrated':True,'worker':True,'merged':True,
        'normal_hit':True,'stored_changed':False,'supported':False}
    assert portable_gate()
    for k,v in gate_failures.items():
        assert not portable_gate(**{k:v}),k
    # Concrete source branch counterexample to admitting param-frame roots.
    param=replace(a,root=Root(1,'parameter',active=False))
    before=source_q4(param,b)
    after=source_q4(replace(param,root=replace(param.root,active=True)),b)
    assert (before,after)==(False,True)
    # Component metadata matters outside the canonical-root fragment.
    component_a=replace(a,component=0,set_id=101)
    component_b=replace(a,component=1,set_id=102)
    assert source_q4(component_a,component_b) is False
    assert source_q6(replace(component_a,entry_root=-1),1) is False
    assert source_q6(component_a,1) is True
    # Same numeric noncautious version cannot replace a list-generation check.
    assert not portable_gate(version=7,checked_version=7,generation=5,checked_generation=4)
    return {'scope':'source-transcribed finite model; no Goose compiler execution',
            'q4_comparisons':q4,'q6_comparisons':q6,
            'q4_noncautious_comparisons':noncautious4,
            'q6_noncautious_comparisons':noncautious6,
            'unsupported_mapping_checks':len(excluded)*3,
            'unsupported_query_checks':6,'guard_rejection_checks':len(gate_failures),
            'parameter_activation_counterexample':[before,after],
            'component_and_generation_assertions':'pass','mismatches':0}

if __name__=='__main__':
    print(json.dumps(run(),indent=2))
