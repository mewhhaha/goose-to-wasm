"""Combine the 9721 payload receipt with independent completion and shared launch windows."""
from pathlib import Path
import sys

source, destination = map(Path, sys.argv[1:])
code = source.read_text()


def replace(old, new):
    global code
    if code.count(old) != 1:
        raise ValueError(f'Expected unique compiler anchor: {old}')
    code = code.replace(old, new)


replace('''            SPARSE_REQUIRE(node == 9721 && install_mode && !independent_complete &&
                           stream_packet && checkpoint_stop == 1028193 && stream_target == 1037136);''',
        '''            SPARSE_REQUIRE(node == 9721 && install_mode && stream_packet &&
                           !prelude_only && !ordered_prelude_mode &&
                           checkpoint_stop == 1028193 && stream_target == 1037136);
            SPARSE_REQUIRE(!independent_complete || (root_input && track_expansion_clones));''')
replace('''            SPARSE_REQUIRE(node == 9721 && payload_root && stream_packet && !independent_complete &&
                           !prelude_only && !ordered_prelude_mode);''',
        '''            SPARSE_REQUIRE(node == 9721 && payload_root && stream_packet &&
                           !prelude_only && !ordered_prelude_mode);''')
replace('''    const bool streamed_pair = stream_lanes && !three_checkpoints && !independent_complete &&
                               !prelude_only && compact_nodes && stream_target == 1037136;''',
        '''    const bool streamed_pair = stream_lanes && !three_checkpoints &&
                               !prelude_only && compact_nodes && stream_target == 1037136;''')
destination.write_text(code)
