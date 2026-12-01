#!/usr/bin/env python3
"""Measure the existing receipt and private image variants in one binary."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()
text = text.replace("parser.add_argument('--phase-stats', action='store_true')",
                    "parser.add_argument('--phase-stats', action='store_true')\n"
                    "parser.add_argument('--thread-plan', type=Path)")
text = text.replace("'iqatumohdvzefxy'", "'iqatumohdvzefxybjkwng'")
text = text.replace("        if cut.startswith(('e', 'f', 'x', 'y')):",
                    "        if cut.startswith(('b', 'j', 'k', 'w', 'n', 'g')):\n"
                    "            job['GOOSE_ENGINE_THREAD'] = '1'\n"
                    "            if cut.startswith(('j', 'w', 'n', 'g')) and args.thread_plan:\n"
                    "                job['GOOSE_ENGINE_THREAD_PLAN'] = str(args.thread_plan.resolve())\n"
                    "            if cut.startswith(('n', 'g')):\n"
                    "                job['GOOSE_ENGINE_THREAD_PRIME'] = '1'\n"
                    "            if cut.startswith('g'):\n"
                    "                job['GOOSE_ENGINE_THREAD_ASYNC_RELEASE'] = '1'\n"
                    "            if cut.startswith('w'):\n"
                    "                job['GOOSE_ENGINE_THREAD_PACKED'] = '1'\n"
                    "            if cut.startswith('k'):\n"
                    "                job['GOOSE_ENGINE_THREAD_TRACE'] = '1'\n"
                    "        if cut.startswith(('e', 'f', 'x', 'y')):")
text = text.replace("'x', 'y', 's:'", "'x', 'y', 'b', 'j', 'k', 'w', 'n', 'g', 's:'")
text = text.replace("'x', 'y')):\n            job['GOOSE_ENGINE_TRANSFER_INSTALL']", "'x', 'y', 'b', 'j', 'k', 'w', 'n', 'g')):\n            job['GOOSE_ENGINE_TRANSFER_INSTALL']")
text = text.replace("'x', 'y')):\n            job['GOOSE_ENGINE_TRANSFER_STOP']", "'x', 'y', 'b', 'j', 'k', 'w', 'n', 'g')):\n            job['GOOSE_ENGINE_TRANSFER_STOP']")
text = text.replace("not line.startswith(b'LIVE_ENGINE_LANE_')", "not line.startswith((b'LIVE_ENGINE_LANE_', b'LIVE_KEYED_HOLE '))")
text = text.replace("    checked_view = numbers", "    thread_image = numbers(b'LIVE_ENGINE_LANE_THREAD_START ')\n"
                    "    thread_prime = numbers(b'LIVE_ENGINE_LANE_IMAGE_PRIME ')\n"
                    "    thread_prime_join = numbers(b'LIVE_ENGINE_LANE_IMAGE_PRIME_JOIN ')\n"
                    "    thread_map = numbers(b'LIVE_ENGINE_LANE_THREAD_MAP ')\n"
                    "    thread_async_release = numbers(b'LIVE_ENGINE_LANE_THREAD_ASYNC_RELEASE ')\n"
                    "    thread_release = numbers(b'LIVE_ENGINE_LANE_THREAD_RELEASE ')\n"
                    "    thread_holes = numbers(b'LIVE_KEYED_HOLE ')\n"
                    "    checked_view = numbers")
text = text.replace('result = dict(transfer=transfers,',
                    'result = dict(thread_image=thread_image, thread_prime=thread_prime, thread_prime_join=thread_prime_join, thread_map=thread_map, thread_async_release=thread_async_release, thread_release=thread_release, '
                    'thread_holes=thread_holes, transfer=transfers,')
text = text.replace("node_plan=digest(args.node_plan) if args.node_plan else None, rows=rows)",
                    "node_plan=digest(args.node_plan) if args.node_plan else None, "
                    "thread_plan=digest(args.thread_plan) if args.thread_plan else None, rows=rows)")
assert "job['GOOSE_ENGINE_THREAD_PLAN']" in text
assert text.count("'b', 'j', 'k', 'w', 'n', 'g'") == 4
assert "thread_image=thread_image" in text
target.write_text(text)
