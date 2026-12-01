#!/usr/bin/env python3
"""Feed a prepare worker with roots published by a complete checker fork."""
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


publish_marker = 'static void publish_live_prepare_input'
declarations, _, publication = Path(__file__).with_suffix('.c').read_text().partition(publish_marker)
replace('static bool root_transferred;',
        'static bool root_transferred;\n' + declarations)
replace('static void prepare_root_publish(GRef c,',
        publish_marker + publication + '\nstatic void prepare_root_publish(GRef c,')
replace('    root_input->count = count;\n    fprintf(stderr, "LIVE_ROOT_INPUT_SEND',
        '    root_input->count = count;\n'
        '    if (prepare_inputs) SPARSE_REQUIRE(sem_post(&prepare_inputs->init_ready) == 0);\n'
        '    fprintf(stderr, "LIVE_ROOT_INPUT_SEND')
replace('''    do { n = read(root_signal[0], &ready, 1); } while (n < 0 && errno == EINTR);
    SPARSE_REQUIRE(n == 1 && ready == 1);
    SPARSE_REQUIRE(close(root_signal[0]) == 0);''', '''    if (prepare_donor) {
        wait_prepare_input(&prepare_inputs->init_ready);
        static RootInput donor_input;
        donor_input.symbol = root_input->symbol;
        donor_input.producer = root_input->producer;
        donor_input.consumer = root_input->consumer;
        donor_input.count = root_input->count;
        memcpy(donor_input.rows, root_input->rows, sizeof donor_input.rows);
        root_input = &donor_input;
    } else {
        do { n = read(root_signal[0], &ready, 1); } while (n < 0 && errno == EINTR);
        SPARSE_REQUIRE(n == 1 && ready == 1);
    }
    SPARSE_REQUIRE(close(root_signal[0]) == 0);''')
replace('    prepare_symbol_base = prepare_root_head(c, -3322);',
        '''    const int32_t *roots = prefix_roots;
    if (prepare_inputs && !prepare_donor) {
        record_prepare_input_wait("prefix", &prepare_inputs->prefix_ready,
                                  &prepare_inputs->prefix_published);
        roots = prepare_inputs->prefix;
    }
    prepare_symbol_base = prepare_root_head(c, -3322);''')
replace('SPARSE_REQUIRE(prefix_roots[i] >= 0 && prefix_roots[i] < owned->base[O_SYMBOLS]);\n'
        '        g_fn52267(0, c, -3322, prefix_roots[i], 1);',
        'SPARSE_REQUIRE(roots[i] >= 0 && roots[i] < owned->base[O_SYMBOLS]);\n'
        '        g_fn52267(0, c, -3322, roots[i], 1);')
replace('''    const size_t count = sizeof copy_root_contents / sizeof *copy_root_contents;
    if (prepare_copy_root->first < 0) {''', '''    const size_t count = sizeof copy_root_contents / sizeof *copy_root_contents;
    if (prepare_copy_root->first < 0) {
        const int32_t (*contents)[2] = copy_root_contents;
        if (prepare_inputs) {
            record_prepare_input_wait("copy", &prepare_inputs->copy_ready,
                                      &prepare_inputs->copy_published);
            contents = prepare_inputs->copy;
        }''')
replace('cell32(old, 4) == copy_root_contents[0][0] &&\n                       cell32(old, 8) == copy_root_contents[0][1]',
        'cell32(old, 4) == contents[0][0] &&\n                       cell32(old, 8) == contents[0][1]')
replace('int32_t row[] = {(int32_t)source, copy_root_contents[i][0], copy_root_contents[i][1],',
        'int32_t row[] = {(int32_t)source, contents[i][0], contents[i][1],')
replace('    prepare_root_publish(c, value, head);',
        '    publish_live_prepare_input(c, value, head);\n    prepare_root_publish(c, value, head);')
replace('    load_prepare_body_roots();',
        '''    if (getenv("GOOSE_NATIVE_LIVE_PREPARE_INPUTS")) {
        prepare_inputs = stream_mapping(sizeof *prepare_inputs);
        SPARSE_REQUIRE(sem_init(&prepare_inputs->init_ready, 1, 0) == 0);
        SPARSE_REQUIRE(sem_init(&prepare_inputs->copy_ready, 1, 0) == 0);
        SPARSE_REQUIRE(sem_init(&prepare_inputs->prefix_ready, 1, 0) == 0);
    }
    load_prepare_body_roots();''')
replace('    if (!prepare_copy_root || owned_side != WORKER',
        '    if (!prepare_copy_root || prepare_donor || owned_side != WORKER')
replace('    if (!prepare_symbol_enabled || prepare_symbol_prefix >= 0',
        '    if (!prepare_symbol_enabled || prepare_donor || prepare_symbol_prefix >= 0')
replace('    if (prepare_root_mode == PREPARE_ROOT_NONE || prepare_root_entered ||',
        '    if (prepare_donor || prepare_root_mode == PREPARE_ROOT_NONE || prepare_root_entered ||')
replace('    if (dual_access_probe) worker_access_stage = 1;\n    native_track();',
        '''    pid_t donor = -1;
    if (prepare_inputs) {
        SPARSE_REQUIRE(!continued_check && root_input && prepare_symbol_enabled &&
                       prepare_copy_root && stream_target == 1028544);
        g_cpool_shutdown();
        donor = fork();
        SPARSE_REQUIRE(donor >= 0);
        if (donor == 0) {
            prepare_donor = true;
            donor_prefix_base = prepare_root_head(c, -3322);
            SPARSE_REQUIRE(donor_prefix_base >= 0 && donor_prefix_base < owned->base[O_ROOTS]);
            OwnedHandoff *private_owners =
                mmap(NULL, sizeof *private_owners, PROT_READ | PROT_WRITE,
                     MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            SPARSE_REQUIRE(private_owners != MAP_FAILED);
            memcpy(private_owners->base, owned->base, sizeof owned->base);
            owned = private_owners;
            native_shared = NULL;
            stream_target = 1037136;
            prepare_inputs->donor_start = delta_ns();
            check(base, p, c, stream_target);
            _exit(81);
        }
    }
    if (dual_access_probe) worker_access_stage = 1;
    native_track();''')
replace('    if (continued_check) continued_check->complete_return = delta_ns();',
        '''    if (donor > 0) {
        int status;
        pid_t got;
        do { got = waitpid(donor, &status, 0); } while (got < 0 && errno == EINTR);
        SPARSE_REQUIRE(got == donor && WIFEXITED(status) && WEXITSTATUS(status) == 0);
        fprintf(stderr, "LIVE_PREP_INPUT_SPAN %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\\n",
                native_shared->work_start, prepare_inputs->donor_start,
                prepare_inputs->copy_published, prepare_inputs->prefix_published);
    }
    if (continued_check) continued_check->complete_return = delta_ns();''')
args.output.write_text(source)
