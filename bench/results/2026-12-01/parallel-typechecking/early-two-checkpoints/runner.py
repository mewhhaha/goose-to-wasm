#!/usr/bin/env python3
"""Expose the early-launch diagnostic in the existing checkpoint runner."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one runner anchor: {old[:120]}')
    source = source.replace(old, new)


replace("p.add_argument('--profile-parts', action='store_true')",
        "p.add_argument('--profile-parts', action='store_true')\n"
        "p.add_argument('--early-origin', action='store_true')\n"
        "p.add_argument('--omit-empty-events', action='store_true')\n"
        "p.add_argument('--early-mapped-declarations', action='store_true')\n"
        "p.add_argument('--early-type-declarations', action='store_true')\n"
        "p.add_argument('--payload-first-root', action='store_true')\n"
        "p.add_argument('--payload-root-miss', action='store_true')")
replace("            if args.profile_parts:\n", "            if args.early_origin:\n"
        "                e['GOOSE_NATIVE_EARLY_ORIGIN'] = '1'\n"
        "            if args.omit_empty_events:\n"
        "                e['GOOSE_NATIVE_EARLY_EMPTY_EVENTS'] = '1'\n"
        "            if args.early_mapped_declarations:\n"
        "                e['GOOSE_NATIVE_MAPPED_DECLARATIONS'] = '1'\n"
        "            if args.early_type_declarations:\n"
        "                assert args.early_mapped_declarations\n"
        "                e['GOOSE_NATIVE_EARLY_TYPE_DECLARATIONS'] = '1'\n"
        "            if args.payload_first_root:\n"
        "                assert args.launch == 9721 and not args.compare_launch\n"
        "                e['GOOSE_NATIVE_PAYLOAD_FIRST_ROOT'] = '1'\n"
        "                if args.payload_root_miss:\n"
        "                    e['GOOSE_NATIVE_PAYLOAD_FIRST_MISS'] = '1'\n"
        "            if args.profile_parts:\n")
replace("p.add_argument('--profile-complete-pack', action='store_true')",
        "p.add_argument('--profile-complete-pack', action='store_true')\n"
        "p.add_argument('--stream-pack', choices=('first', 'second', 'both'))\n"
        "p.add_argument('--compare-stream-pack', action='store_true')")
replace("        pack_mode = args.complete_pack", "        stream_pack = args.stream_pack\n"
        "        if name.endswith('-stream-pack'):\n"
        "            stream_pack = 'both'\n"
        "            name = name.removesuffix('-stream-pack')\n"
        "        pack_mode = 'both' if stream_pack else args.complete_pack")
replace("            if pack_mode in ('vector', 'both'):",
        "            if stream_pack:\n"
        "                e['GOOSE_NATIVE_PACK_STREAM'] = stream_pack\n"
        "            if pack_mode in ('vector', 'both'):")
replace("            replica_ok = replica_ok and markers == 1\n        if pack_mode == 'ranges'",
        "            replica_ok = replica_ok and markers == (2 if stream_pack == 'both' else 1)\n"
        "        if pack_mode == 'ranges'")
replace("    modes.extend(f'install@{launch}' for launch in args.compare_launch)",
        "    modes.extend(f'install@{launch}' for launch in args.compare_launch)\n"
        "    if args.compare_stream_pack:\n"
        "        assert modes == ['ordinary', 'install'] and not args.stream_pack\n"
        "        modes.append('install-stream-pack')")

replace("        success = (replica_ok and shadow_ok and proc.returncode", "        if args.payload_first_root and regular != 'ordinary':\n"
        "            if args.payload_root_miss:\n"
        "                assert args.only == 'install' and not stream_pack\n"
        "                wanted = []\n"
        "                replica_ok &= b'LIVE_PAYLOAD_ROOT_REJECT\\n' in lines\n"
        "            else:\n"
        "                replica_ok &= all(any(line.startswith(tag) for line in lines) for tag in\n"
        "                                  (b'LIVE_PAYLOAD_ROOT_VERIFIED ', b'LIVE_PAYLOAD_ROOT_CARRIED '))\n"
        "        success = (replica_ok and shadow_ok and proc.returncode")
args.output.write_text(source)
