#!/usr/bin/env python3
"""Pair edges in reused checking frames and audit their full row payloads."""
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


point = """    {O_RETURNS, T_C_return_roots, 40, 40},
    {O_SPECS, T_C_specializations, 56, 32},"""
replace(point, point + """
    {O_EFFECTS, T_C_effects, 32, 32},
    {O_FRAMES, T_C_need_frames, 16, 16},
    {O_EDGES, T_C_need_edges, 24, 24},""")
point = "static bool plan_build_ids(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("edges.c").read_text() + "\n" + point)
point = '    if (getenv("GOOSE_NATIVE_ALLOC_PROJECT_TEXT")) pair_build_text(p, c);'
replace(point, """    if (direct_build_mode && getenv("GOOSE_NATIVE_ALIAS_NEED_EDGES")) alias_need_edges(p, c);
""" + point)
args.output.write_text(source)
