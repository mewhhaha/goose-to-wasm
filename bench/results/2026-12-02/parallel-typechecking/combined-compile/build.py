#!/usr/bin/env python3
"""Build a combined native checker with disjoint experiment state."""
import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
for arg in ('compile_source', 'pairs_source', 'names_file', 'output'):
    parser.add_argument(arg, type=Path)
parser.add_argument('--thread-hooks', type=Path)
args = parser.parse_args()
compile_source, pairs_source, names_file, output = (
    args.compile_source, args.pairs_source, args.names_file, args.output)
marker = '/* Linux-only measurement of publishing an ordinary ordered checker closure. */'
_, first = compile_source.read_text().split(marker)
prefix, pair = pairs_source.read_text().split(marker)

hooks = {'lease_begin_native', 'native_owner_frame_fast', 'gt_owner_active',
         'gt_owner_event', 'gt_owner_call', 'record_expansion_clone'}
if args.thread_hooks:
    hooks.update({'cycle_check', 'prepare_root_before', 'prepare_root_after',
                  'prepare_root_watch', 'prepare_add_root_head', 'prepare_copy_root_head',
                  'pull_prepare_prefix', 'supply_prepare_symbol_prefix', 'replay_skip_body',
                  'sibling_route', 'sibling_shape_limit', 'sibling_install_result',
                  'sibling_publish_result'})
tokens = re.compile(r'''(?s:/\*.*?\*/)|//[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|(?P<ident>[A-Za-z_]\w*)''')


def rename(body, names, tag):
    return tokens.sub(lambda m: tag + m[0] if m['ident'] in names else m[0], body)


def one(body, old, new):
    assert body.count(old) == 1, old
    return body.replace(old, new)


# Later checkpoints use the ordered binding-work cursor as an ID base.
# Keep the first installation's transient binding list in that namespace.
first = one(first, 'int policy = stream_target >= 0 && i == T_C_binding_work ?',
            'int policy = (stream_target >= 0 || compile_predecessor) && i == T_C_binding_work ?')
first = one(first, 'if (stream_target >= 0) state_merge_plain(T_C_binding_work, O_BINDING_WORK);',
            'if (stream_target >= 0 || compile_predecessor) '
            'state_merge_plain(T_C_binding_work, O_BINDING_WORK);')

names = set(names_file.read_text().split())
names.update({'track_expansion_clones', 'O_'})
names.difference_update({'struct', 'union', 'enum'})
first = rename(first, names, 'first_')
first = re.sub(r'\bgetenv\(', 'combined_first_getenv(', first)
first = one(first, 'fprintf(stderr, "LIVE_STATE_INSTALLED\\n");',
            'fprintf(stderr, "LIVE_COMBINED_COMPILE_INSTALLED\\n");')

old = '                first_state_project();\n'
assert first.count(old) == 1
first = first.replace(old, old + '''                if (first_install_mode == 2 && first_compile_predecessor)
                    combined_forward_compile(p, c);
''')
pair = rename(pair, hooks, 'pair_')
pair = one(pair, 'static OwnedMap alias_domain(int domain,', """
static OwnedTape *combined_compile_tape;
static OwnedMap combined_compile_map[O_COUNT];
static const OwnerPair *combined_compile_pairs;
static size_t combined_compile_count;

static OwnedMap alias_domain(int domain,""")
pair = one(pair, "    if (first_count)\n        compose_checkpoint_domain", """    if (combined_compile_count)
        compose_checkpoint_domain(&m, domain, used, combined_compile_pairs,
                                  combined_compile_count, &combined_compile_map[domain],
                                  combined_compile_tape);
    if (first_count)
        compose_checkpoint_domain""")
pair = one(pair, '    assert(first->alias && first->first == map->first);',
           '    assert(first->alias && first->first <= map->first);')
pair = one(pair, '    map_all_domains(&plan, join_jobs);', """    OwnerPair *combined_pairs = NULL;
    if (combined_compile_tape) {
        const OwnedTape *worker = &owned->side[WORKER];
        combined_pairs = malloc(((size_t)worker->count + 1) * sizeof *combined_pairs);
        assert(combined_pairs != NULL);
        combined_compile_count = match_tapes(combined_pairs, worker, combined_compile_tape,
                                             owned->base[O_NODES]);
        combined_compile_pairs = combined_pairs;
        fprintf(stderr, "LIVE_COMBINED_MATCHES %zu\\n", combined_compile_count);
    }
    map_all_domains(&plan, join_jobs);
    combined_compile_pairs = NULL;
    combined_compile_count = 0;
    free(combined_pairs);""")

prefix = one(prefix, 'static void record_expansion_clone(int64_t node);',
             'static void record_expansion_clone(int64_t node);\n'
             'static bool combined_track_expansions(void);')
prefix = one(prefix, 'if (track_expansion_clones && g_v5) record_expansion_clone(g_s16349);',
             'if (g_v5 && combined_track_expansions()) record_expansion_clone(g_s16349);')

# Keep stock preprocessor helpers visible to the shared runtime. Local
# macros in the second tail can use the spellings from their own TU.
macros = set(re.findall(r'^#define ([A-Za-z_]\w*)', pair, re.M))
macros.update(re.findall(r'^#define ([A-Za-z_]\w*)', first, re.M))
undef = '\n'.join(f'#undef {name}' for name in sorted(macros))
helpers = '''
static void combined_forward_compile(GRef program, GRef checker);
static int first_track_expansion_clones;
static bool combined_enabled;
static const char *combined_first_getenv(const char *key) {
    if (strncmp(key, "GOOSE_", 6)) return getenv(key);
    char alternate[160];
    int length = snprintf(alternate, sizeof alternate, "GOOSE_FIRST_%s", key+6);
    if (length < 0 || (size_t)length >= sizeof alternate) return NULL;
    return getenv(alternate);
}
'''
wrapper = Path(__file__).with_name('hooks.c').read_text()
if args.thread_hooks:
    # Generated calls are shared by all three checkers. Route sensitive
    # hooks with the private checkout's thread-local flag.
    prefix = one(prefix, 'static void gs_fault_handler(int sig, siginfo_t *info, void *ctx) {',
                 'static GS_TLS int first_delta_child;\n'
                 'static void first_checkout_guard_fault(uintptr_t address);\n'
                 'static void gs_fault_handler(int sig, siginfo_t *info, void *ctx) {')
    prefix = one(prefix, '    uint8_t *hit = (uint8_t *)info->si_addr;',
                 '    uint8_t *hit = (uint8_t *)info->si_addr;\n'
                 '    first_checkout_guard_fault((uintptr_t)hit);')
    prefix = one(prefix, '    extern void pair_image_start(void);',
                 '    extern void pair_image_start(void);\n'
                 '    extern void combined_checkout_prime(void);')
    prefix = one(prefix, '    pair_image_start();', '    combined_checkout_prime();\n    pair_image_start();')
    pair = one(pair, '    if (!frontier_receipts || !delta_child || stream_stage != 1) return false;',
               '    if (first_delta_child || !frontier_receipts || !delta_child || stream_stage != 1) return false;')
    pair = one(pair, '    if (!frontier_enabled || delta_child || owned_side != PREDECESSOR) return;',
               '    if (first_delta_child || !frontier_enabled || delta_child || owned_side != PREDECESSOR) return;')
    wrapper = one(wrapper, '    return track_expansion_clones || first_track_expansion_clones;',
                  '    if (first_delta_child) return first_track_expansion_clones;\n'
                  '    return track_expansion_clones || first_track_expansion_clones;')
    wrapper += '\n' + args.thread_hooks.read_text()
output.write_text(prefix + marker + pair + '\n' + undef + '\n' + helpers +
                  '#line 1 "compile-worker"\n' + first + '\n' + wrapper)
