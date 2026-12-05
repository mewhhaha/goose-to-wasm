#!/usr/bin/env python3
"""Observation-only source probe for two pinned goose-to-wasm revisions.

This generator has not been compiled with Goose. It does NOT implement a
fast path: the ordinary life_class_check runs for every original miss.
Apply to a CLEAN private copy of selfhost, not a production checkout.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path

BLOBS = {
    'd13dea85c1bdcea0f3c135a00f763722b8e88bdc': 'pr13',
    '4f579ba78ddaf464ac2eca4cd661e32bb9de9c9b': 'main',
}
FIELD = 'struct Lifetimes {'
HELPER = '// A call of a top-level function by the classes of its arguments.\n'
INIT = '    l.assume_l1.resize(assume_l1_cap, LifeAssumeSlot {});'
CALL = '            life_class_check(p, l, target, c.sets, min_ver);'
QUESTION = '            if life_class_answer(p, l, frame, sets, a.query as i64, a.index as i64, a.subject as i64, a.flag) != a.answer {'

GOOSE_HELPERS = r'''
// Observation-only: canonical direct-root q4/q6 fragment. No writes or
// interning in these predicates; never use their answer to skip the checker.
fn acensus_root(l: Lifetimes&, sets: i64, base: i64, ix: i64) -> i64 {
    if ix < 0 || ix >= base { return -1; }
    let e = l.map_entries[sets + ix];
    let r = e.root as i64; let s = e.set as i64;
    if r <= 0 || r >= l.roots.len || r == l.globals_root || s <= 0 || s >= l.sets.len { return -1; }
    let rt = l.roots[r];
    if rt.class_frame >= 0 || rt.param_frame >= 0 || rt.plain_set != e.set || l.sets[s].count != 1 { return -1; }
    let a = l.alts[l.sets[s].first];
    if a.root != e.root || !a.exact || a.component != -1 || a.from != -1 || a.target_type != -1 || a.bound != 0 || a.slotread || a.byteview { return -1; }
    return r;
}
fn acensus_question(l: Lifetimes&, sets: i64, base: i64, a: LifeAssume) -> bool {
    if a.open != 0 || a.answer == life_cautious(a.query as i64) { return false; }
    if a.query != 4 && a.query != 6 { return false; }
    let x = acensus_root(l, sets, base, a.index as i64);
    if x < 0 { return false; }
    if a.query == 4 {
        let y = acensus_root(l, sets, base, a.subject as i64);
        return y >= 0 && a.answer == (x == y);
    }
    return a.answer == (x == (a.subject as i64));
}
fn acensus_num(out: u8[>..]&, value: i64) {
    var digits: u8[>..] = [];
    var n = value as! u64;
    if value < 0 { out.push('-'); n = (-(value + 1)) as u64 + 1; }
    loop { digits.push((n % 10) as u8 + '0'); n /= 10; if n == 0 { break; } }
    var i = digits.len;
    while i > 0 { i -= 1; out.push(digits[i]); }
}
fn acensus_kv(out: u8[>..]&, key: const u8[:], value: i64) {
    out.append(" "); out.append(key); out.push('='); acensus_num(out, value);
}
fn acensus_bool(out: u8[>..]&, key: const u8[:], value: bool) {
    acensus_kv(out, key, if value { 1 } else { 0 });
}
'''

# All observations here use the existing guard variables. In particular,
# root-stamp reasons are evaluated only in compatible stamp domains.
BEFORE = r'''
            var acensus_row: u8[>..] = [];
            let acensus_questions0 = l.assume_census_questions;
            let acensus_weaken0 = l.assume_census_weaken;
            let acensus_rev0 = l.revision;
            let acensus_len0 = l.assumes.len;
            let acensus_ver0 = l.frames[target].noncautious_ver;
            let acensus_alias0 = l.frames[target].alias_ver;
            let acensus_stored0 = l.frames[target].stored_version;
            let acensus_dep0 = l.frames[target].dep_change_stamp;
            let acensus_serial0 = l.classify_serial;
            if l.assume_census && !l.discovery {
                var n: i64 = 0; var q4: i64 = 0; var q6: i64 = 0; var supported: i64 = 0;
                var ai = l.frames[target].assumptions;
                while ai >= 0 {
                    let a = l.assumes[ai]; ai = a.next as i64;
                    n += 1;
                    if a.query == 4 { q4 += 1; }
                    if a.query == 6 { q6 += 1; }
                    if acensus_question(l, c.sets, l.frames[target].class_base, a) { supported += 1; }
                }
                let act_miss = cs.checked_island_act != -2 && cs.checked_island_act != island_act;
                let caller_miss = cs.checked_island_stored != island_stored;
                let phase_miss = !(cs.checked_discovery == l.discovery || (!need_dep_roots && cs.checked_island_act == -2) || cross_disc_val);
                var root_disc = false; var root_live = false;
                if cs.checked_roots_count >= 0 && need_dep_roots && (cross_disc_val || (!cs.checked_discovery && cs.checked_epoch != l.held_epoch)) {
                    let rf = cs.checked_roots_first as i64; let re = rf + (cs.checked_roots_count as i64);
                    for ri in rf..re {
                        let r = l.chk_dep_roots[ri] as i64;
                        if cross_disc_val {
                            if r < l.root_stamps.len && l.root_stamps[r] > cs.checked_stamp { root_disc = true; }
                            if r < l.root_live_stamps.len && l.root_live_stamps[r] > l.val_base_live_stamp { root_live = true; }
                        } else if r < l.root_live_stamps.len && l.root_live_stamps[r] > cs.checked_stamp { root_live = true; }
                    }
                }
                // A census candidate, not a published certificate. Re-prove
                // the restricted questions from the actual current mappings.
                let candidate = n > 0 && supported == n && !incremental &&
                    cs.checked_assumes >= 0 && cs.checked_assumes == l.frames[target].noncautious_ver &&
                    cs.checked_discovery && cs.checked_island_act == -2 && cs.checked_roots_count == 0 &&
                    caller_miss && !phase_miss && !need_dep_roots && !back_edge && !unkeyed_back &&
                    !l.unknown_stores && l.types_frozen && l.nodes_prepared && !l.isl.loaded && l.isl.hits == 0;
                acensus_row.append("ASSUMECENSUS");
                acensus_kv(acensus_row, "pass", l.pass);
                acensus_kv(acensus_row, "sig", sig);
                acensus_kv(acensus_row, "frame", target);
                acensus_kv(acensus_row, "function", l.frames[target].function_node);
                acensus_kv(acensus_row, "island", l.island);
                acensus_kv(acensus_row, "list", n);
                acensus_kv(acensus_row, "q4", q4);
                acensus_kv(acensus_row, "q6", q6);
                acensus_kv(acensus_row, "qother", n - q4 - q6);
                acensus_kv(acensus_row, "supported", supported);
                acensus_bool(acensus_row, "candidate", candidate);
                acensus_bool(acensus_row, "missing", cs.checked_assumes < 0);
                acensus_bool(acensus_row, "version", cs.checked_assumes != l.frames[target].noncautious_ver);
                acensus_bool(acensus_row, "activation", act_miss);
                acensus_bool(acensus_row, "caller", caller_miss);
                acensus_bool(acensus_row, "phase", phase_miss);
                acensus_bool(acensus_row, "epoch", cs.checked_roots_count < 0 && cs.checked_epoch != l.held_epoch);
                acensus_bool(acensus_row, "root_disc", root_disc);
                acensus_bool(acensus_row, "root_live", root_live);
                acensus_bool(acensus_row, "overflow", cs.checked_roots_count < 0);
                acensus_bool(acensus_row, "incremental", incremental);
            }
'''
AFTER = r'''
            if acensus_row.len > 0 {
                acensus_kv(acensus_row, "questions", l.assume_census_questions - acensus_questions0);
                acensus_kv(acensus_row, "weaken", l.assume_census_weaken - acensus_weaken0);
                acensus_kv(acensus_row, "revision_delta", l.revision - acensus_rev0);
                acensus_kv(acensus_row, "held_delta", l.held_epoch - before_epoch);
                acensus_kv(acensus_row, "assumes_delta", l.assumes.len - acensus_len0);
                acensus_kv(acensus_row, "version_delta", (l.frames[target].noncautious_ver - acensus_ver0) as i64);
                acensus_kv(acensus_row, "alias_delta", l.frames[target].alias_ver - acensus_alias0);
                acensus_kv(acensus_row, "stored_delta", l.frames[target].stored_version - acensus_stored0);
                acensus_kv(acensus_row, "dep_delta", l.frames[target].dep_change_stamp - acensus_dep0);
                acensus_kv(acensus_row, "serial_delta", l.classify_serial - acensus_serial0);
                acensus_kv(acensus_row, "root_deps", l.chk_dep_stack.len - chk_start);
                acensus_bool(acensus_row, "unsealed", l.chk_saw_unsealed);
                acensus_bool(acensus_row, "dep_overflow", l.chk_dep_overflow);
                acensus_row.push('\n'); write_stderr(acensus_row);
            }
'''


def patch(source, flavor):
    def once(old,new):
        nonlocal source
        if source.count(old)!=1:
            raise ValueError(f'expected exactly one anchor: {old!r}, got {source.count(old)}')
        source=source.replace(old,new,1)
    if 'import os;' not in source:
        source='import os;\n'+source
    once(FIELD, FIELD+'\n    assume_census: bool = false, assume_census_questions: i64 = 0, assume_census_weaken: i64 = 0,')
    once(HELPER, GOOSE_HELPERS+'\n'+HELPER)
    # Current main is intentionally serial-only; historical checker did not
    # yet have parallel lifetime validation. Never mix with worker merge.
    cond='p.jobs == 1 && ' if flavor=='main' else ''
    once(INIT, '    var acensus_env: u8[>..] = [];\n    l.assume_census = '+cond+'env("GOOSE_ASSUME_CENSUS", acensus_env);\n'+INIT)
    once(QUESTION, '            if l.assume_census { l.assume_census_questions += 1; }\n'+QUESTION+'\n                if l.assume_census { l.assume_census_weaken += 1; }')
    once(CALL, BEFORE.lstrip('\n')+CALL+'\n'+AFTER.lstrip('\n'))
    return source

REASONS='missing version activation caller phase epoch root_disc root_live overflow incremental'.split()
ZERO='weaken revision_delta held_delta assumes_delta version_delta alias_delta stored_delta dep_delta root_deps unsealed dep_overflow'.split()


def summarize(lines):
    rows=[]
    for line in lines:
        if line.startswith('ASSUMECENSUS '):
            rows.append({k:int(v) for k,v in (part.split('=',1) for part in line.split()[1:])})
    if not rows:
        raise ValueError('no census rows; ensure env is set and current main runs --jobs 1')
    candidates=[r for r in rows if r['candidate']]
    errors=[r for r in candidates if any(r[k] for k in ZERO) or r['serial_delta']!=1 or r['questions']!=r['list']]
    return dict(validation_checks=len(rows), questions=sum(r['questions'] for r in rows),
        candidates=len(candidates), candidate_questions=sum(r['questions'] for r in candidates),
        candidate_functions=len({r['function'] for r in candidates}),
        candidate_oracle_disagreements=len(errors), first_disagreement=errors[0] if errors else None,
        overlapping_reasons={k:sum(r[k] for r in rows) for k in REASONS},
        candidate_functions_ranked=collections.Counter(r['function'] for r in candidates).most_common(20),
        note='Observation only; no checks skipped. Candidates are not measured speedup.')


def self_test():
    minimal='\n'.join([FIELD,HELPER,INIT,QUESTION,CALL])
    for flavor in BLOBS.values():
        s=patch(minimal,flavor)
        assert s.count(CALL)==1 and s.count(QUESTION)==1
        assert 'p.jobs == 1 && env' in s if flavor=='main' else 'p.jobs == 1 && env' not in s
        try: patch(minimal+'\n'+CALL,flavor)
        except ValueError: pass
        else: raise AssertionError('duplicate anchor accepted')
    row=dict.fromkeys(REASONS+ZERO,0)
    row.update(candidate=1,questions=2,list=2,serial_delta=1,function=42,caller=1)
    as_line=lambda r:'ASSUMECENSUS '+' '.join(f'{k}={v}' for k,v in r.items())
    report=summarize([as_line(row),as_line({**row,'weaken':1}),as_line({**row,'candidate':0,'missing':1})])
    assert report['validation_checks']==3 and report['candidates']==2 and report['candidate_oracle_disagreements']==1
    print('Python generator/parser self-test passed (synthetic anchors and log rows).')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('selfhost',nargs='?',type=Path)
    parser.add_argument('--summarize',type=Path)
    parser.add_argument('--self-test',action='store_true')
    args=parser.parse_args()
    if args.self_test: self_test(); return
    if args.summarize:
        report=summarize(args.summarize.read_text().splitlines())
        print(json.dumps(report,indent=2)); raise SystemExit(1 if report['candidate_oracle_disagreements'] else 0)
    if not args.selfhost: parser.error('specify a private selfhost directory')
    path=args.selfhost/'checker_lifetimes.goose'; raw=path.read_bytes()
    blob=hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
    if blob not in BLOBS: raise SystemExit(f'unsupported clean source blob {blob}; do not patch blindly')
    path.write_text(patch(raw.decode(),BLOBS[blob]))
    print(f'Applied observation-only census for {BLOBS[blob]} ({blob}) to {path}')

if __name__=='__main__': main()
