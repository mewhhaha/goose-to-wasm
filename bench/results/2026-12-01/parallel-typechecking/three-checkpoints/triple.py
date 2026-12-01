#!/usr/bin/env python3
"""Install both independently checked groups using one live root producer."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    count = source.count(needle)
    if count != 1:
        raise ValueError(f'expected one match, found {count}: {needle}')
    source = source.replace(needle, replacement)


replace('static bool independent_complete, prelude_only;', '''static bool independent_complete, prelude_only;
static bool three_checkpoints;''')
replace('static OwnedHandoff *stream_owners, *first_accepted_owners;', '''static OwnedHandoff *stream_owners, *first_accepted_owners, *complete_accepted_owners, *prepare_owners;''')
replace('static OwnedMap stream_map[O_COUNT];', '''static OwnedMap stream_map[O_COUNT], complete_map[O_COUNT];''')

# Match the prepare ownership tape against both previously installed groups.
start = source.index('    if (first_count && carry_domain(domain)) {')
end = source.index('    free(used);\n    return m;', start)
compose = source[start:end].replace('first_count', 'count').replace('first_pairs', 'pairs')
compose = compose.replace('const OwnedMap *first = &stream_map[domain];\n        ', '')
compose = compose.replace('const OwnedTape *earlier = &first_accepted_owners->side[WORKER];\n        ', '')
compose = compose.replace('m.first', 'map->first').replace('m.wlen', 'map->wlen')
compose = compose.replace('assign_composed_span(&m,', 'assign_composed_span(map,')
compose = compose.replace('    if (count && carry_domain(domain)) {', '    if (!count || !carry_domain(domain)) return;')
lines = compose.splitlines()
body = [lines[0], *(line[4:] for line in lines[1:-1])]
helper = '''static void compose_checkpoint_domain(OwnedMap *map, int domain, bool *used,
                                      const OwnerPair *pairs, size_t count,
                                      const OwnedMap *first, const OwnedTape *earlier) {
    const OwnedTape *w = &owned->side[WORKER];
''' + '\n'.join(body) + '\n}\n\n'
source = source[:start] + '''    if (first_count)
        compose_checkpoint_domain(&m, domain, used, first_pairs, first_count,
                                  &stream_map[domain], &first_accepted_owners->side[WORKER]);
    if (complete_count)
        compose_checkpoint_domain(&m, domain, used, complete_pairs, complete_count,
                                  &complete_map[domain], &complete_accepted_owners->side[WORKER]);
''' + source[end:]
replace('static OwnedMap alias_domain(', helper + 'static OwnedMap alias_domain(')
replace('const OwnerPair *first_pairs, size_t first_count) {',
        '''const OwnerPair *first_pairs, size_t first_count,
                             const OwnerPair *complete_pairs, size_t complete_count) {''')
replace('''    uint64_t matched = delta_ns();
    open_checkpoint_map();''', '''    OwnerPair *complete_pairs = NULL;
    size_t complete_count = 0;
    if (complete_accepted_owners) {
        complete_pairs = malloc(((size_t)owned->side[WORKER].count + 1) * sizeof *complete_pairs);
        assert(complete_pairs);
        complete_count = match_tapes(complete_pairs, &owned->side[WORKER],
                                     &complete_accepted_owners->side[WORKER], owned->base[O_NODES]);
        fprintf(stderr, "LIVE_COMPLETE_COMPOSED_EVENTS %zu\\n", complete_count);
    }
    uint64_t matched = delta_ns();
    open_checkpoint_map();''')
replace('native_maps[i] = alias_domain(i, pairs, count, first_pairs, first_count);',
        '''native_maps[i] = alias_domain(i, pairs, count, first_pairs, first_count,
                                      complete_pairs, complete_count);
    free(complete_pairs);''')

replace("""    if (dual && stream_packet && install_mode == 2) {
        OwnedTape *next = &stream_owners->side[PREDECESSOR];""",
        """    OwnedHandoff *next_owners = stream_packet ? stream_owners :
        (three_checkpoints && stream_target == 1037136 ? prepare_owners : NULL);
    if (dual && next_owners && install_mode == 2) {
        OwnedTape *next = &next_owners->side[PREDECESSOR];""")

replace('static pid_t second_worker;\nstatic int second_append_fd = -1;', '''static pid_t second_worker, prepare_worker;
static int second_append_fd = -1;
static int64_t prepare_demand, prepare_target;
static SparseExchange *prepare_packet;
static LookWork *prepare_result;
static int prepare_owner_fd[2], prepare_packet_fd[2], prepare_append_fd = -1;
static RootInput *prepare_init_input;
static size_t prepare_append_tables;

static void select_prepare_worker(void) {
    stream_owners = prepare_owners;
    stream_packet = prepare_packet;
    stream_result = prepare_result;
    memcpy(stream_owner_fd, prepare_owner_fd, sizeof stream_owner_fd);
    memcpy(stream_packet_fd, prepare_packet_fd, sizeof stream_packet_fd);
    stream_demand = prepare_demand;
    stream_target = prepare_target;
    second_append_fd = prepare_append_fd;
    append_table_count = prepare_append_tables;
    root_input = prepare_init_input;
}''')
replace('    if (prepare_inputs) SPARSE_REQUIRE(sem_post(&prepare_inputs->init_ready) == 0);',
        '''    if (prepare_init_input) {
        prepare_init_input->count = count;
        memcpy(prepare_init_input->rows, root_input->rows, sizeof root_input->rows);
    }
    if (prepare_inputs) SPARSE_REQUIRE(sem_post(&prepare_inputs->init_ready) == 0);''')
replace('''    if (prepare_donor) {
        wait_prepare_input(&prepare_inputs->init_ready);
        static RootInput donor_input;''', '''    if (three_checkpoints && root_input == prepare_init_input) {
        wait_prepare_input(&prepare_inputs->init_ready);
    } else if (prepare_donor && !three_checkpoints) {
        wait_prepare_input(&prepare_inputs->init_ready);
        static RootInput donor_input;''')
replace('''    SPARSE_REQUIRE(at == donor_prefix_base && prepare_inputs->copy_published);''', '''    if (three_checkpoints && prepare_inputs->prefix_published) return;
    SPARSE_REQUIRE(at == donor_prefix_base && prepare_inputs->copy_published);''')
# After publication, accept further mutations in the live checker without traversing
# a prefix that has already been sent.
replace('''    OwnerRows rows = prepare_roots(c);
    int32_t entries[PREFIX_LENGTH];''', '''    if (prepare_inputs->prefix_published) return;
    OwnerRows rows = prepare_roots(c);
    int32_t entries[PREFIX_LENGTH];''')
replace('    if (three_checkpoints && prepare_inputs->prefix_published) return;\n', '')
replace('    SPARSE_REQUIRE(sem_post(&prepare_inputs->prefix_ready) == 0);\n    _exit(0);',
        '    SPARSE_REQUIRE(sem_post(&prepare_inputs->prefix_ready) == 0);\n    if (!three_checkpoints) _exit(0);')
replace('if (!prepare_symbol_enabled || stream_stage != 1) return;',
        'if (!prepare_symbol_enabled || stream_stage != 1 || stream_target != 1028544) return;')
replace('if (!prepare_copy_root || stream_stage != 1) return;',
        'if (!prepare_copy_root || stream_stage != 1 || stream_target != 1028544) return;')

replace('    continue_setup(p);\n}', '''    three_checkpoints = getenv("GOOSE_NATIVE_THREE_CHECKPOINTS") != NULL;
    if (three_checkpoints) {
        SPARSE_REQUIRE(prepare_inputs && deferred_prepare_prefix && independent_complete &&
                       !prelude_only && root_input && install_mode == 2 &&
                       !getenv("GOOSE_NATIVE_CONTINUE_PREPARE"));
        prepare_demand = stream_demand;
        prepare_target = stream_target;
        stream_demand = 1038347;
        stream_target = 1037136;
        prepare_owners = stream_mapping(sizeof *prepare_owners);
        prepare_packet = stream_mapping(sizeof *prepare_packet);
        prepare_result = stream_mapping(sizeof *prepare_result);
        memcpy(prepare_owners->base, owned->base, sizeof owned->base);
        SPARSE_REQUIRE(pipe(prepare_owner_fd) == 0 && pipe(prepare_packet_fd) == 0);
        prepare_init_input = stream_mapping(sizeof *prepare_init_input);
        prepare_init_input->symbol = root_input->symbol;
        prepare_init_input->producer = root_input->producer;
        prepare_init_input->consumer = root_input->consumer;
        prepare_init_input->inserted = -1;
        if (append_fd >= 0) {
            prepare_append_tables = append_table_count;
            prepare_append_fd = memfd_create("goose-prepare-appends", MFD_CLOEXEC);
            SPARSE_REQUIRE(prepare_append_fd >= 0 &&
                           ftruncate(prepare_append_fd, (off_t)append_file_size()) == 0);
        }
    }
    continue_setup(p);
}''')
replace('static void prelude_enter_ordered(void) {', '''static void snapshot_before_complete(void) {
    SPARSE_REQUIRE(!stream_owners && !stream_packet);
    stream_owners = prepare_owners;
    stream_snapshot(checkpoint_program, checkpoint_checker, PREDECESSOR);
    stream_owners = NULL;
}

static void accept_complete(GRef p, GRef c) {
    SPARSE_REQUIRE(stream_ordered_group && prepare_worker > 0);
    owner_lengths(p, c, stream_ordered_group->end);
    stream_ordered_group = NULL;
    for (int domain = 0; domain < O_COUNT; ++domain) {
        if (!carry_domain(domain)) continue;
        complete_map[domain] = native_maps[domain];
        native_maps[domain].alias = NULL;
    }
    complete_accepted_owners = owned;
    owned = NULL;
    native_owner_close();
    SPARSE_REQUIRE(munmap(look_state.result, sizeof *look_state.result) == 0);
    int status;
    pid_t got;
    do { got = waitpid(look_state.pid, &status, 0); } while (got < 0 && errno == EINTR);
    SPARSE_REQUIRE(got == look_state.pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
    look_state.pid = prepare_worker;
    prepare_worker = 0;
    select_prepare_worker();
    stream_next(PREDECESSOR);
    if (getenv("GOOSE_NATIVE_THREE_AUDIT_PREPARE")) install_mode = 1;
}

static void prelude_enter_ordered(void) {''')
replace('static void stream_forget_map(void) {', '''static void stream_forget_map(void) {
    if (complete_accepted_owners) {
        SPARSE_REQUIRE(munmap(complete_accepted_owners, sizeof *complete_accepted_owners) == 0);
        complete_accepted_owners = NULL;
    }
    for (int domain = 0; domain < O_COUNT; ++domain) {
        free(complete_map[domain].alias);
        complete_map[domain].alias = NULL;
    }''')
replace('''    reap_second_worker();
    if (look_state.pid > 0) {''', '''    reap_second_worker();
    if (prepare_worker > 0) {
        int status;
        pid_t got;
        do { got = waitpid(prepare_worker, &status, 0); } while (got < 0 && errno == EINTR);
        SPARSE_REQUIRE(got == prepare_worker);
        prepare_worker = 0;
    }
    if (look_state.pid > 0) {''')

replace('    int copied[2] = {-1, -1};', '''    bool checking_prepare = false;
    int copied[2] = {-1, -1};''')
replace('''        SPARSE_REQUIRE(second_worker >= 0);
        if (second_worker != 0) {''', '''        SPARSE_REQUIRE(second_worker >= 0);
        if (second_worker > 0 && three_checkpoints) {
            prepare_worker = fork();
            SPARSE_REQUIRE(prepare_worker >= 0);
            checking_prepare = prepare_worker == 0;
        }
        if (second_worker != 0 && !checking_prepare) {''')
replace('''    stream_next(WORKER);
    if (continued_check) {''', '''    if (three_checkpoints) {
        const int *unused_owner = checking_prepare ? stream_owner_fd : prepare_owner_fd;
        const int *unused_packet = checking_prepare ? stream_packet_fd : prepare_packet_fd;
        for (int end = 0; end < 2; ++end) {
            continue_close_unused:
            SPARSE_REQUIRE(close(unused_owner[end]) == 0 && close(unused_packet[end]) == 0);
        }
        int unused_append = checking_prepare ? second_append_fd : prepare_append_fd;
        if (unused_append >= 0) SPARSE_REQUIRE(close(unused_append) == 0);
        if (checking_prepare) select_prepare_worker();
        else prepare_donor = true;
    }
    stream_next(WORKER);
    if (continued_check) {'''.replace('            continue_close_unused:\n', ''))
replace('    if (prepare_inputs) {\n        SPARSE_REQUIRE(!continued_check',
        '    if (prepare_inputs && !three_checkpoints) {\n        SPARSE_REQUIRE(!continued_check')
replace('''    look_check(base, p, c, stream_target, check, look_state.result);
    if (donor > 0) {''', '''    if (three_checkpoints && prepare_donor) {
        donor_prefix_base = prepare_root_head(c, -3322);
        SPARSE_REQUIRE(donor_prefix_base >= 0 && donor_prefix_base < owned->base[O_ROOTS]);
        prepare_inputs->donor_start = native_shared->work_start;
    }
    look_check(base, p, c, stream_target, check, look_state.result);
    if (three_checkpoints && prepare_donor)
        SPARSE_REQUIRE(prepare_inputs->prefix_published);
    if (three_checkpoints && checking_prepare) {
        SPARSE_REQUIRE(installed_prepare_prefix);
        fprintf(stderr, "LIVE_PREP_INPUT_SPAN %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\\n",
                native_shared->work_start, prepare_inputs->donor_start,
                prepare_inputs->copy_published, prepare_inputs->prefix_published);
    }
    if (donor > 0) {''')
replace('''        prefix_part("fork_prepare");
        if (!ordered_prelude_mode) {''', '''        prefix_part("fork_prepare");
        if (three_checkpoints) {
            SPARSE_REQUIRE(prepare_worker > 0);
            SPARSE_REQUIRE(close(prepare_owner_fd[1]) == 0 && close(prepare_packet_fd[1]) == 0);
        }
        if (!ordered_prelude_mode) {''')
replace('''            if (independent_complete) {
                for (int end = 0; end < 2; ++end) {''', '''            if (three_checkpoints) {
                SPARSE_REQUIRE(close(prepare_owner_fd[0]) == 0 && close(prepare_packet_fd[0]) == 0);
                if (prepare_append_fd >= 0) SPARSE_REQUIRE(close(prepare_append_fd) == 0);
            }
            if (independent_complete) {
                for (int end = 0; end < 2; ++end) {''')
replace('''        if (stream_packet) stream_snapshot(p, c, PREDECESSOR);

        if (!native_owner_demand''', '''        if (stream_packet) stream_snapshot(p, c, PREDECESSOR);
        bool completing = three_checkpoints && target == 1037136;
        if (completing) {
            // The incoming tape begins with the already installed initOpen group.
            checkpoint_program = p;
            checkpoint_checker = c;
            snapshot_before_complete();
        }

        if (!native_owner_demand''')
replace('''                    stream_stage, target, install_mode == 2);
        if (stream_packet) {''', '''                    stream_stage + (three_checkpoints && target == 1028544),
                    target, install_mode == 2);
        if (completing) {
            accept_complete(p, c);
            return -1;
        }
        if (stream_packet) {''')

args.output.write_text(source)
