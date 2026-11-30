"""Add local clone IDs to the existing rendered specialization audit."""
from pathlib import Path

checker = Path("selfhost/checker.goose")
old = 'lines.format("PEER_SPEC ", role, " ", i, " ", p.nodes[spec.original].token);'
new = ('lines.format("PEER_SPEC ", role, " ", i, " ", p.nodes[spec.original].token,'
       ' " ", spec.original, " ", p.symbols[spec.symbol].node);')
source = checker.read_text()
assert source.count(old) == 1
checker.write_text(source.replace(old, new))
peer = Path("peer.c")
source = peer.read_text()
assert source.count("256 * 1024") == 1
peer.write_text(source.replace("256 * 1024", "2 * 1024 * 1024"))
