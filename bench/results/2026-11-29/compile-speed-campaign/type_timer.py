"""In a disposable compiler source tree, time the type portion of life_prepare_nodes."""
import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source_copy", type=Path)
parser.add_argument("--log", type=Path, required=True)
args = parser.parse_args()
path = args.source_copy / "selfhost/checker_lifetimes.goose"
text = path.read_text()
begin = text.index("fn life_prepare_nodes(")
clock = text.index("    let type_count = p.types.len;", begin)
finish = text.index("    let node_count = p.nodes.len;", clock)
log_path = json.dumps(str(args.log.resolve()), ensure_ascii=False)
record = f"""    let type_elapsed = clock_ns() - type_start;
    var timing: u8[>..] = []; cache_append_int(timing, type_elapsed); timing.push(10);
    append_file({log_path}, timing);
"""
text = text[:clock] + "    let type_start = clock_ns();\n" + text[clock:finish] + record + text[finish:]
path.write_text(text.replace("import model;", "import model;\nimport os;", 1))
