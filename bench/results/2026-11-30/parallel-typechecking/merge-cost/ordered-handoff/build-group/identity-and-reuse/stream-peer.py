#!/usr/bin/env python3
"""Allow stable dependency summaries during the consecutive-checkpoint trial."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
old = """                   (!peer_exchange || (prelude_only && ordered_prelude_mode && !early_frontend &&
                                       !root_input && peer_at_demand && !peer_exchange->audit)) &&"""
new = """                   (!peer_exchange || (!early_frontend && !root_input && peer_at_demand &&
                                       !peer_exchange->audit &&
                                       ((prelude_only && ordered_prelude_mode) ||
                                        (!independent_complete && getenv("GOOSE_NATIVE_STREAM_PEER"))))) &&"""
assert source.count(old) == 1
args.output.write_text(source.replace(old, new))
