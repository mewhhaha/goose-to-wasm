#!/usr/bin/env python3
"""Try the existing payload-row invariant ahead of its ordered publication."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()
start = value.index('static void forward_payload_root(GRef c, int64_t tag, int64_t fn) {')
end = value.index('\nstatic void receive_root_input', start)
section = value[start:end]


def replace(old, new):
    global section
    assert section.count(old) == 1, old
    section = section.replace(old, new)


replace('    if (owned_side == PREDECESSOR) {',
        '''    const bool predict = getenv("GOOSE_EARLY_PAYLOAD_PREDICT") != NULL;
    const int32_t expected[4] = {-PAYLOAD_LINKS - 10, 17710, 0, -1};
    const int32_t *receipt = predict ? expected : payload_root->row;
    if (owned_side == PREDECESSOR) {''')
replace('''        SPARSE_REQUIRE(payload_root->ordered == -1 && current >= 0);
        memcpy(payload_root->row, owner_row(roots, current, 16), sizeof payload_root->row);
        SPARSE_REQUIRE(payload_root->row[0] == -PAYLOAD_LINKS - 10 && payload_root->row[1] == 17710 &&
                       payload_root->row[2] == 0 && payload_root->row[3] == -1);
        payload_root->ordered = current;''',
        '''        SPARSE_REQUIRE(payload_root->ordered == -1);
        if (current >= 0)
            memcpy(payload_root->row, owner_row(roots, current, 16), sizeof payload_root->row);
        const bool valid = current >= 0 && !memcmp(payload_root->row, expected, sizeof expected);
        if (!predict) SPARSE_REQUIRE(valid);
        if (valid) payload_root->ordered = current;
        else fputs("LIVE_PAYLOAD_PREDICTION_MISS\\n", stderr);''')
replace('!memcmp(owner_row(roots, current, 16), payload_root->row,',
        '!memcmp(owner_row(roots, current, 16), receipt,')
replace('''    struct timespec deadline;
    SPARSE_REQUIRE(clock_gettime(CLOCK_REALTIME, &deadline) == 0);
    deadline.tv_sec++;
    int status;
    do { status = sem_timedwait(&payload_root->ready, &deadline); } while (status < 0 && errno == EINTR);
    if (status) _exit(86);''',
        '''    if (!predict) {
        struct timespec deadline;
        SPARSE_REQUIRE(clock_gettime(CLOCK_REALTIME, &deadline) == 0);
        deadline.tv_sec++;
        int status;
        do { status = sem_timedwait(&payload_root->ready, &deadline); } while (status < 0 && errno == EINTR);
        if (status) _exit(86);
    } else {
        fputs("LIVE_PAYLOAD_PREDICTION_USED\\n", stderr);
    }''')
replace('owner_row(extended, id, 16), payload_root->row, sizeof payload_root->row',
        'owner_row(extended, id, 16), receipt, sizeof expected')
output.write_text(value[:start] + section + value[end:])
