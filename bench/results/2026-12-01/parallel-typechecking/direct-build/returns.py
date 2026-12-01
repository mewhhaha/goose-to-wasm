#!/usr/bin/env python3
"""Trace receipt shape rejections and try the return-root codec for one direct peer."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    """static int checking_inherited_shape;
static int receipt_return_roots(void) {
    return checking_inherited_shape && getenv("GOOSE_NATIVE_RETURN_ROOT_RECEIPT") != NULL;
}""",
    """static int checking_inherited_shape;
static int checking_return_roots;

static int direct_return_roots(int64_t function) {
    const char *selected = direct_peer_functions ? getenv("GOOSE_NATIVE_DIRECT_RETURN_ROOTS") : NULL;
    if (!selected || !*selected) return 0;
    char *end;
    const int64_t value = strtoll(selected, &end, 10);
    return !*end && value == function;
}

static int receipt_has_return_roots(int64_t function) {
    return (inherited_function(function) && getenv("GOOSE_NATIVE_RETURN_ROOT_RECEIPT")) ||
           direct_return_roots(function);
}

static int receipt_return_roots(void) {
    return checking_return_roots;
}""",
)
replace(
    """    const bool ready = g_fn143868(base, p, c, function);
    if (!ready && checking_inherited_shape) {""",
    """    checking_return_roots = receipt_has_return_roots(function);
    const bool ready = g_fn143868(base, p, c, function);
    checking_return_roots = false;
    if (!ready && (checking_inherited_shape || direct_peer_functions)) {""",
)
replace(
    """    return inherited_function(function) || kind == 1 || (kind == 9 && declaration >= 0 &&""",
    """    return inherited_function(function) || direct_return_roots(function) ||
          kind == 1 || (kind == 9 && declaration >= 0 &&""",
)
replace(
    """    if (inherited_function(function) && getenv("GOOSE_NATIVE_RETURN_ROOT_RECEIPT")) {""",
    """    if (receipt_has_return_roots(function)) {""",
)
replace(
    """        (root_count && (!inherited_function(function) ||
                       !getenv("GOOSE_NATIVE_RETURN_ROOT_RECEIPT")))) {""",
    """        (root_count && !receipt_has_return_roots(function))) {""",
)
args.output.write_text(source)
