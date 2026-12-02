#!/usr/bin/env python3
"""Compare the first fork and a private checker thread in one compiler."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace("p.add_argument('--compare-combined', action='store_true')",
        """p.add_argument('--compare-combined', action='store_true')
p.add_argument('--compare-thread', action='store_true')
p.add_argument('--compare-thread-layout', action='store_true')
p.add_argument('--compare-fork-prime', action='store_true')
p.add_argument('--compare-thread-cold', action='store_true')
p.add_argument('--compare-thread-shards', action='store_true')
p.add_argument('--private-first', action='store_true')
p.add_argument('--isolate-first', action='store_true')
p.add_argument('--defer-pair-prime', action='store_true')
p.add_argument('--thread-shards', action='store_true')
p.add_argument('--expect-checkout-reject', action='store_true')
p.add_argument('--thread-plan', type=Path)
p.add_argument('--thread-projection')
p.add_argument('--thread-layout')""")

replace("        if mode == 'install-later-pair':",
        """        if mode.startswith('install-thread') or mode == 'install-fork-deferred':
            configured_mode = 'install'
        if mode == 'install-later-pair':""")

replace("        expect_compile = bool(e.get('GOOSE_FIRST_LEASE_LOOKAHEAD'))",
        """        expect_compile = bool(e.get('GOOSE_FIRST_LEASE_LOOKAHEAD'))
        expect_thread = expect_compile and (args.private_first or mode.startswith('install-thread'))
        shards = expect_thread and (args.thread_shards or mode == 'install-thread-sharded')
        isolate = expect_thread and (args.isolate_first or mode in (
            'install-thread-isolated', 'install-thread-both', 'install-thread-sharded'))
        defer = expect_compile and (args.defer_pair_prime or mode in (
            'install-thread-deferred', 'install-thread-both', 'install-thread-sharded',
            'install-fork-deferred'))
        if expect_thread:
            assert args.thread_plan and args.thread_projection and args.thread_layout
            # The private writer tracks its local rows and encodes the packet
            # itself. It doesn't use the fork's parallel encoder or image.
            for flag in ('NATIVE_EARLY_OWNERSHIP', 'NATIVE_COMPLETE_PACK_SHARDS',
                         'NATIVE_BODY_INDEX_ENCODE', 'NATIVE_DUAL_SNAPSHOT_PLAN',
                         'NATIVE_WORKER_HYBRID', 'NATIVE_LAUNCH_MIRROR',
                         'NATIVE_SHARD_MIRROR_COPY', 'NATIVE_LAUNCH_MIRROR_GUARDS'):
                e.pop('GOOSE_FIRST_' + flag, None)
            e.update(GOOSE_FIRST_COMPILE_PRIVATE_CHECKER='1',
                     GOOSE_FIRST_NATIVE_SHARED_APPEND='wide',
                     GOOSE_FIRST_NATIVE_LAUNCH_MIRROR_PAGES='1',
                     GOOSE_FIRST_NATIVE_COMPLETE_PACK_VECTOR='1',
                     GOOSE_FIRST_NATIVE_BODY_INDEX_TAILS='1',
                     GOOSE_FIRST_NATIVE_BODY_INDEX_BOUNDS='1',
                     GOOSE_FIRST_NATIVE_BODY_PUBLICATION='1',
                     GOOSE_FIRST_COMPILE_PRIVATE_RECLAIM='1',
                     GOOSE_FIRST_COMPILE_PRIVATE_PLAN=str(args.thread_plan.resolve()),
                     GOOSE_FIRST_COMPILE_PRIVATE_PROJECT=str(Path(args.thread_projection.format(jobs=jobs, kind=kind)).resolve()),
                     GOOSE_FIRST_COMPILE_PRIVATE_PRIME=str(Path(args.thread_layout.format(jobs=jobs, kind=kind)).resolve()),
                     GOOSE_FIRST_COMPILE_PRIVATE_PRIME_VIEWS='1')
        if isolate:
            e['GOOSE_FIRST_COMPILE_PRIVATE_DONTFORK'] = '1'
        if defer:
            e['GOOSE_EARLY_PAIR_DEFER_PRIME'] = '1'
        if shards:
            e.update(GOOSE_FIRST_COMPILE_PRIVATE_SHARDS='1',
                     GOOSE_FIRST_NATIVE_COMPLETE_PACK_SHARDS='1')""")

replace("        compile_installed = b'LIVE_COMBINED_COMPILE_INSTALLED\\n' in lines",
        """        compile_installed = b'LIVE_COMBINED_COMPILE_INSTALLED\\n' in lines
        thread_started = any(line.startswith(b'LIVE_CHECKOUT_START ') for line in lines)
        replica_ok &= thread_started == expect_thread
        if expect_thread:
            if args.expect_checkout_reject:
                replica_ok &= b'LIVE_CHECKOUT_REJECTED 96\\n' in lines
            else:
                replica_ok &= b'LIVE_CHECKOUT_JOIN 0\\n' in lines
            replica_ok &= any(line.startswith(b'LIVE_CHECKOUT_PRIME_USED 1 ') for line in lines)
        replica_ok &= isolate == any(line.startswith(b'LIVE_CHECKOUT_DONTFORK ') for line in lines)
        replica_ok &= (shards and jobs >= 4 and not args.expect_checkout_reject) == (
            b'LIVE_CHECKOUT_PACK_SHARDS\\n' in lines)""")

replace('compile_installed == (expect_compile and not expect_audit)',
        'compile_installed == (expect_compile and not expect_audit and not args.expect_checkout_reject)')
replace("            first_shards = expect_compile and bool(e.get('GOOSE_FIRST_NATIVE_COMPLETE_PACK_SHARDS'))",
        "            first_shards = (expect_compile and not args.expect_checkout_reject "
        "and bool(e.get('GOOSE_FIRST_NATIVE_COMPLETE_PACK_SHARDS')))")

replace("                   compile_installed=compile_installed, compile_audit=compile_audit)",
        """                   compile_installed=compile_installed, compile_audit=compile_audit,
                   private_thread=thread_started, isolate_first=isolate, defer_pair_prime=defer,
                   thread_shards=shards)""")
replace("    for index in range(args.rounds if args.only is None else 0):",
        """    if args.compare_thread:
        assert args.no_proof and args.only is None and not args.private_first
        modes = ['ordinary', 'install', 'install-thread']
    if args.compare_thread_layout:
        assert args.no_proof and args.only is None
        assert not (args.private_first or args.isolate_first or args.defer_pair_prime)
        modes = ['ordinary', 'install', 'install-thread', 'install-thread-isolated',
                 'install-thread-deferred', 'install-thread-both']
    if args.compare_fork_prime:
        assert args.no_proof and args.only is None
        assert not (args.private_first or args.isolate_first or args.defer_pair_prime)
        modes = ['ordinary', 'install', 'install-fork-deferred']
    if args.compare_thread_cold:
        assert args.no_proof and args.only is None
        assert not (args.private_first or args.isolate_first or args.defer_pair_prime)
        modes = ['ordinary', 'install', 'install-thread-both']
    if args.compare_thread_shards:
        assert args.no_proof and args.only is None
        assert not (args.private_first or args.isolate_first or args.defer_pair_prime or args.thread_shards)
        modes = ['ordinary', 'install', 'install-thread-both', 'install-thread-sharded']
    for index in range(args.rounds if args.only is None else 0):""")
output.write_text(value)
