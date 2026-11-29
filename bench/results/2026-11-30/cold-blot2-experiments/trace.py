"""Instrument class. effect, dispatch, and map work in a scratch compiler."""
import argparse
from pathlib import Path


def replace(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def hook(text, signature, code):
    return replace(text, signature, signature + "\n" + code)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("path", type=Path)
    p = args.parse_args().path
    text = p.read_text()
    trace = Path(__file__).with_name("trace.inc").read_text()
    text = replace(text, "fn life_effect(p:", trace + "\nfn life_effect(p:")
    text = hook(text, "fn life_effect(p: Program&, l: Lifetimes&, effect: const LifeEffect&) -> i64 {",
                "    screen_effect(l, effect);")
    text = hook(text, "fn life_set_contents(l: Lifetimes&, root: i64, contents: i64) {",
                "    screen_store(l, root, contents);")
    text = hook(text, "recursive fn life_eval_void(p: Program&, l: Lifetimes&, node: i64) {",
                "    screen_node(p, node, true);")
    text = hook(text, "recursive fn life_eval(p: Program&, l: Lifetimes&, node: i64, destination: i64 = 0, selected_result: i64 = -1) -> LifeValue {",
                "    screen_node(p, node, false);")
    text = hook(text,
        "recursive fn life_class_query_roots(p: Program&, l: Lifetimes&, frame: i64, index: i64, query: i64, subject: i64, flag: bool) -> bool {",
        "    if screen_current >= 0 { screen_activations[screen_current].assumes += 1; }")
    text = hook(text, "    let sig = life_call_sig(l, target, c.sets, back_edge);",
                "    screen_call(l, target, function_node, sig, back_edge);")
    text = hook(text, "recursive fn life_class_eval(p: Program&, l: Lifetimes&, target: i64, sets: i64) {", """    let row = screen_begin(l, target, l.frames[target].function_node);
    let revision = l.revision; let summary = l.frames[target].summary_version; let stamp = l.frames[target].dep_change_stamp;
    defer {
        let v = if l.discovery { l.frames[target].result } else { l.frames[target].live_result };
        screen_activations[row].returned_refs = v.refs > 0 || v.contents > 0 || v.place > 0 || v.self_pools > 0 || v.relative_roots > 0 || v.tuple >= 0;
        screen_activations[row].incoming = l.frames[target].class_base;
        screen_end(l, row, l.revision - revision, l.frames[target].summary_version - summary, l.frames[target].dep_change_stamp - stamp);
    }""")
    text = hook(text,
        "fn life_shrink_array(p: Program&, l: Lifetimes&, node: i64, given_receiver: const LifeValue&, balanced: bool = false) {",
        """    let phase = if l.discovery { 0 } else { 1 };
    screen_shrink_count[phase] += 1;
    if screen_current >= 0 { screen_activations[screen_current].shrinks += 1; }
    if (screen_shrink_count[phase] & 15) == 0 {
        life_screen_shrink_array(p, l, node, given_receiver, balanced);
        return;
    }
    life_screen_baseline_shrink_array(p, l, node, given_receiver, balanced);
}
fn life_screen_shrink_array(p: Program&, l: Lifetimes&, node: i64, given_receiver: const LifeValue&, balanced: bool) {
    let start = clock_ns();
    life_screen_baseline_shrink_array(p, l, node, given_receiver, balanced);
    screen_shrink_time[if l.discovery { 0 } else { 1 }] += clock_ns() - start;
}
fn life_screen_baseline_shrink_array(p: Program&, l: Lifetimes&, node: i64, given_receiver: const LifeValue&, balanced: bool) {""")
    text = hook(text, "fn life_map_set(p: Program&, l: Lifetimes&, set: i64, m: const LifeMap&, stored: i64 = 0) -> i64 {",
        """    if set == 0 { screen_maps_blank += 1; return set; }
    if m.count == 0 || (l.sets[set].flags & 1) != 0 { screen_maps_inert += 1; return set; }
    screen_map_counter += 1;
    let count = l.sets[set].count as i64;
    let row = screen_current;
    if row >= 0 { screen_activations[row].maps += 1; screen_activations[row].map_items += count; }
    let histogram = if count < 11 { count } else { 11 };
    screen_map_hist[histogram] += 1;
    if (screen_map_counter & 63) != 0 { return life_screen_map_set(p, l, set, m, stored); }
    let start = clock_ns();
    let result = life_screen_map_set(p, l, set, m, stored);
    let elapsed = clock_ns() - start;
    screen_map_time += elapsed; screen_map_samples += 1;
    if result == set { screen_map_results_same += 1; screen_map_same_time += elapsed; }
    if row >= 0 {
        screen_activations[row].map_samples += 1; screen_activations[row].map_ns += elapsed;
        if result == set { screen_activations[row].map_same += 1; }
    }
    return result;
}
fn life_screen_map_set(p: Program&, l: Lifetimes&, set: i64, m: const LifeMap&, stored: i64) -> i64 {""")
    text = hook(text, "        life_export_provenance(p, l);", "    screen_emit(p, l);")
    p.write_text(text)


if __name__ == "__main__":
    main()
