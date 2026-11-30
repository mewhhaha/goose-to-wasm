"""Expose actual prepared and published prefixes and ownership in a scratch compiler."""
from pathlib import Path

p=Path("selfhost/checker.goose")
s=p.read_text()


def once(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)


once("    resumed: bool = false,", "    resumed: bool = false, prefix_published: bool = false,")
once("""    c.body_prefixes += 1; c.body_prefix_nodes += item.reloc_count;""",
     """    c.batch_out[index].prefix_published = true;
    c.body_prefixes += 1; c.body_prefix_nodes += item.reloc_count;""")
needle="fn check_body_batch_stats(p: Program&, c: Checker&) {"
once(needle, """fn check_prefix_coverage(p: Program&, c: Checker&) {
    var output: u8[>..] = [];
    for item in c.batch_out {
        output.append("PREFIX_OWNER "); output.format(item.function_node);
        output.push(32); output.format(if item.prefix_at >= 0 { item.reloc_count } else { 0 });
        output.push(32); output.format(if item.prefix_published { 1 } else { 0 }); output.push(10);
    }
    for node, id in p.nodes {
        if node.kind != N_FUNCTION && node.kind != N_FUNCTION_VALUE || (node.flags & F_CHECKED) == 0 ||
           node.right < 0 || node.token < 0 { continue; }
        let source = p.sources[p.tokens[node.token].source];
        output.append("CHECK_OWNER "); output.format(id); output.push(32);
        output.format(node_origin(p, id)); output.push(32); output.format(node.kind);
        output.push(32); output.format(p.tokens[node.token].line); output.push(32);
        output.append(token_text(p, node.token)); output.push(32);
        output.append(p.text[source.path_start..source.path_start+source.path_len]); output.push(10);
    }
    write_stderr(output);
}

""" + needle + """
    var coverage: u8[>..] = [];
    if env("GOOSE_CHECK_PREFIX_COVERAGE", coverage) { check_prefix_coverage(p, c); }""")
p.write_text(s)
