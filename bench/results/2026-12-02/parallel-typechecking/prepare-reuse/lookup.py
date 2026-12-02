#!/usr/bin/env python3
"""Try complete specialization lookup and retain terminal receipt diagnostics."""
from pathlib import Path
import sys


source = Path(sys.argv[1]).read_text()


def replace_once(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new)


replace_once(
    '''    discard_packet_prepare();
    stream_discard();
    if (native_shared) {''',
    '''    const bool report_receipts = sibling_peer && stream_target == 1028544 &&
        complete_accepted_owners && getenv("GOOSE_DISPATCH_TRACE_REUSE");
    discard_packet_prepare();
    stream_discard();
    if (native_shared) {''',
)
replace_once(
    '''    if (sibling_peer) {
        // The other child still owns its shared mapping during fallback.
        munmap(peer_exchange, sizeof *peer_exchange);''',
    '''    if (report_receipts) {
        // Both prior workers were reaped at their ordered joins.
        peer_complete();
    } else if (sibling_peer) {
        // The other child still owns its shared mapping during fallback.
        munmap(peer_exchange, sizeof *peer_exchange);''',
)
begin = source.index('static OwnerKey sibling_body_key(')
end = source.index('static OwnerKey sibling_signature(', begin)
old = '    const int64_t first = view->specializations.len - 16;'
new = '''    const int64_t first = getenv("GOOSE_DISPATCH_LOOKUP_ALL")
        ? 0 : view->specializations.len - 16;'''
body = source[begin:end]
assert body.count(old) == 1
source = source[:begin] + body.replace(old, new) + source[end:]
Path(sys.argv[2]).write_text(source)
