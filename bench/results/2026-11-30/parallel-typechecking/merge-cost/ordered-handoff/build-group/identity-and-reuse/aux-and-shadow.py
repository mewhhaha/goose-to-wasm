#!/usr/bin/env python3
"""Match equivalent call-side nodes and measure dependency overlap without adopting a packet."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('''    size_t paired = 0, lexical = 0;
    for (int pass = 0; pass < 2; pass++) {''', '''    bool call_aux = getenv("GOOSE_NATIVE_CALL_AUX_ALIASES") != NULL;
    size_t paired = 0, lexical = 0, auxiliary = 0;
    for (int pass = 0; pass < 2; pass++) {''')
replace('''                const uint8_t *pair = data;
                data += 2 * width + (f == LF_AUX);
                if (f < LF_FIRST || f > LF_THIRD || kind != cell32(anchor, 16) ||
                    !known_id_equal(O_TOKENS, token, cell32(anchor, 20)))
                    continue;
                int32_t base = cell32(pair, 0), local = cell32(pair, 4);
                int32_t canonical = cell32(anchor, 24 + 4 * (f - LF_FIRST));''', '''                const uint8_t *pair = data;
                data += 2 * width + (f == LF_AUX);
                bool aux_node = call_aux && f == LF_AUX && kind == 20 && !pair[8];
                if ((!aux_node && (f < LF_FIRST || f > LF_THIRD)) || kind != cell32(anchor, 16) ||
                    !known_id_equal(O_TOKENS, token, cell32(anchor, 20)))
                    continue;
                int32_t base = cell32(pair, 0), local = cell32(pair, 4);
                int32_t canonical = cell32(anchor, aux_node ? 60 : 24 + 4 * (f - LF_FIRST));''')
replace('''                for (size_t i = 0; i < match.size; i++) {
                    if (match.steps[i].table == &match.nodes) paired++;''', '''                if (aux_node) ++auxiliary;
                for (size_t i = 0; i < match.size; i++) {
                    if (match.steps[i].table == &match.nodes) paired++;''')
replace('''    fprintf(stderr, "LIVE_REWRITE_ALIASES %zu %zu\\n", paired, lexical);''', '''    fprintf(stderr, "LIVE_REWRITE_ALIASES %zu %zu\\n", paired, lexical);
    if (call_aux) fprintf(stderr, "LIVE_CALL_AUX_ALIASES %zu\\n", auxiliary);''')
replace('''                   !getenv("GOOSE_NATIVE_STATE_DIAGNOSTICS") && !capture_node_anchors &&
                   !profile_body_frames);''', '''                   !getenv("GOOSE_NATIVE_STATE_DIAGNOSTICS") && !capture_node_anchors &&
                   (!profile_body_frames || (ordered_prelude_mode && getenv("GOOSE_NATIVE_SHADOW_GROUP"))));''')
replace('''        if (native_shared) {
            merge_part("ownership", -1, &segment);''', '''        bool shadow = install_mode == 1 && ordered_prelude_mode && getenv("GOOSE_NATIVE_SHADOW_GROUP");
        if (native_shared) {
            merge_part("ownership", -1, &segment);''')
replace('''            dump_dependencies("input", p, c, false);
            state_begin(p, c);
            live_project_nodes(p, c);
            merge_part("node_apply", -1, &segment);
            state_project();''', '''            if (!shadow) {
                dump_dependencies("input", p, c, false);
                state_begin(p, c);
                live_project_nodes(p, c);
                merge_part("node_apply", -1, &segment);
                state_project();
            } else fputs("LIVE_SHADOW_GROUP\\n", stderr);''')
replace('''            dump_dependencies("ordered", p, c, false);
            live_verify_nodes(p, c);
            state_verify(p, c);''', '''            if (!shadow) {
                dump_dependencies("ordered", p, c, false);
                live_verify_nodes(p, c);
                state_verify(p, c);
            }''')
args.output.write_text(source)
