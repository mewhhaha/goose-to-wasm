from pathlib import Path

p = Path("selfhost/checker.goose")
s = p.read_text()


def once(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new)


once("    tables: CheckInstallTables, batches: CheckBodyBatch[:],",
     "    chunk_ns: i64 = 0, scanned: i64 = 0, rejected: i64 = 0,\n    tables: CheckInstallTables, batches: CheckBodyBatch[:],")
once("    status: i64 = 0, returns: bool = false, install: CheckBodyInstall = CheckBodyInstall {},",
     "    failure_node: i64 = -1, tentative_nodes: i64 = 0,\n    status: i64 = 0, returns: bool = false, install: CheckBodyInstall = CheckBodyInstall {},")
once("    program: const Program&, mode: i64 = 0, elem_bad: const bool[:], has_optional: bool = false,",
     "    program: const Program&, mode: i64 = 0, elem_bad: const bool[:], has_optional: bool = false,\n    chunk_profile: bool = false,")
once("    depth: i64 = 0, reachable: bool = true, returns: bool = false,",
     "    first_failure: i64 = -1, visits: i64 = 0,\n    depth: i64 = 0, reachable: bool = true, returns: bool = false,")
needle = "recursive fn check_body_expr(ctx: const CheckBatchCtx&, out: CheckBatchOut&, state: CheckBodyState&, id: i64, expected: i64) -> i64 {"
once(needle, needle + """
    if ctx.chunk_profile { state.visits += 1; }
    let value = check_body_expr_inner(ctx, out, state, id, expected);
    if ctx.chunk_profile && value < 0 && state.first_failure < 0 { state.first_failure = id; }
    return value;
}
recursive fn check_body_expr_inner(ctx: const CheckBatchCtx&, out: CheckBatchOut&, state: CheckBodyState&, id: i64, expected: i64) -> i64 {""")
once("        if check_body_expr(ctx, work, state, item.base, TYPE_VOID) < 0 || state.reachable && result != TYPE_VOID {",
     """        let value = check_body_expr(ctx, work, state, item.base, TYPE_VOID);
        if ctx.chunk_profile {
            bucket.scanned += state.visits;
            item.tentative_nodes = work.reloc_count;
        }
        if value < 0 || state.reachable && result != TYPE_VOID {
            if ctx.chunk_profile {
                bucket.rejected += 1;
                item.failure_node = if state.first_failure >= 0 { state.first_failure } else { item.base };
            }""")
once("        if count == 0 { continue; }\n        for id in body.first..body.end {",
     """        if count == 0 { continue; }
        if ctx.chunk_profile { rows.scanned += body.end - body.first; }
        for id in body.first..body.end {""")
once("        for i in begin..end { check_field_site_range(ctx, out[i]); }", """        for i in begin..end {
            let started = if ctx.chunk_profile { clock_ns() } else { 0 };
            check_field_site_range(ctx, out[i]);
            if ctx.chunk_profile { out[i].chunk_ns = clock_ns() - started; }
        }""")
once("    for i in begin..end { check_body_precheck_range(ctx, out[i]); }", """    for i in begin..end {
        let started = if ctx.chunk_profile { clock_ns() } else { 0 };
        check_body_precheck_range(ctx, out[i]);
        if ctx.chunk_profile { out[i].chunk_ns = clock_ns() - started; }
    }""")
needle = "fn check_prepare_field_sites(p: Program&, c: Checker&, declarations: i64, ctx: CheckBatchCtx&) {"
once(needle, """fn check_probe_chunk_rows(kind: i64, jobs: i64, planning: i64, elapsed: i64, outputs: const CheckBatchOut[:]) {
    var line: u8[>..] = [];
    line.append("CHUNK_PASS "); line.format(kind); line.push(32); line.format(jobs);
    line.push(32); line.format(planning); line.push(32); line.format(elapsed);
    line.push(32); line.format(outputs.len); line.push(10); write_stderr(line);
    line.clear();
    for row in outputs {
        line.append("CHUNK_ROW "); line.format(kind); line.push(32); line.format(row.base);
        line.push(32); line.format(row.validation_end); line.push(32); line.format(row.chunk_ns);
        line.push(32); line.format(row.scanned); line.push(32); line.format(row.rejected);
        line.push(32); line.format(row.field_count); line.push(10);
    }
    write_stderr(line);
}
fn check_probe_body_rejections(p: Program&, rows: const CheckBodyBatch[:]) {
    var line: u8[>..] = [];
    for row in rows {
        if row.failure_node < 0 || row.failure_node >= p.nodes.len { continue; }
        let fn_token = p.nodes[row.function_node].token;
        let failed: const Node& = p.nodes[row.failure_node];
        let tok = if failed.token >= 0 { failed.token } else { fn_token };
        line.append("CHUNK_FAIL "); line.format(failed.kind); line.push(32); line.format(row.tentative_nodes);
        line.push(32); line.format(p.tokens[tok].line);
        line.push(32); line.append(token_text(p, fn_token)); line.push(32);
        let source = p.sources[p.tokens[tok].source];
        line.append(p.text[source.path_start..source.path_start + source.path_len]); line.push(10);
    }
    write_stderr(line);
}
fn check_probe_boundaries(count: i64, buckets: i64, prefix: const i64[:], out: i64[>..]&) {
    out.push(0);
    var next = 1;
    for i in 1..buckets {
        let limit = count - (buckets - i);
        if prefix.len == 0 { out.push(count * i / buckets); }
        else {
            let goal = prefix[count] * i / buckets;
            while next < limit && prefix[next] < goal { next += 1; }
            out.push(next); next += 1;
        }
    }
    out.push(count);
}
""" + needle + """
    var option: u8[>..] = [];
    let profiling = env("GOOSE_CHUNK_PROFILE", option);
    let started = if profiling { clock_ns() } else { 0 };
    option.clear();
    let layout = if env("GOOSE_CHUNK_LAYOUT", option) { option[..] } else { "" };
    let buckets_per_job = if same_bytes(layout, "coarse") { 1 } else if same_bytes(layout, "fine") { 16 } else { 4 };
    let weighted = same_bytes(layout, "weighted");
    let serial = env("GOOSE_CHUNK_SERIAL", option);""")
once("""    let buckets = min(bodies.len, p.jobs * 4);
    for i in 0..buckets {
        outputs.push(CheckBatchOut { base: bodies.len * i / buckets,""",
     """    let buckets = min(bodies.len, p.jobs * buckets_per_job);
    var prefix: i64[>..] = [];
    if weighted {
        prefix.push(0);
        for body in bodies { prefix.push(prefix[prefix.len - 1] + 16 + body.end - body.first); }
    }
    var bounds: i64[>..] = [];
    check_probe_boundaries(bodies.len, buckets, prefix[..], bounds);
    for i in 0..buckets {
        outputs.push(CheckBatchOut { base: bounds[i],""")
once("apply_nodes: p.nodes[..0], validation_end: bodies.len * (i + 1) / buckets, field_sites: work,",
     "apply_nodes: p.nodes[..0], validation_end: bounds[i + 1], field_sites: work,")
once("""    ctx.mode = 4; ctx.types = p.types[..];
    gp_check_dispatch(p.jobs, ctx, outputs[..]);""",
     """    ctx.mode = 4; ctx.types = p.types[..]; ctx.chunk_profile = profiling;
    let dispatched = if profiling { clock_ns() } else { 0 };
    let phase_jobs = if serial { 1 } else { p.jobs };
    gp_check_dispatch(phase_jobs, ctx, outputs[..]);
    if profiling { check_probe_chunk_rows(4, phase_jobs, dispatched - started, clock_ns() - dispatched, outputs[..]); }""")
needle = '    let wide = env("GOOSE_CHECK_WIDE_BODIES", option) && same_bytes(option, "1");'
once(needle, needle + """
    let profiling = env("GOOSE_CHUNK_PROFILE", option);
    let started = if profiling { clock_ns() } else { 0 };
    option.clear();
    let layout = if env("GOOSE_CHUNK_LAYOUT", option) { option[..] } else { "" };
    let buckets_per_job = if same_bytes(layout, "coarse") { 1 } else if same_bytes(layout, "fine") { 16 } else { 4 };
    let weighted = same_bytes(layout, "weighted");
    let serial = env("GOOSE_CHUNK_SERIAL", option);""")
once("""    let buckets = p.jobs * 4;
    for i in 0..buckets {
        outputs.push(CheckBatchOut { base: candidates.len * i / buckets,""",
     """    let buckets = min(candidates.len, p.jobs * buckets_per_job);
    var prefix: i64[>..] = [];
    if weighted {
        prefix.push(0);
        for row in c.batch_out { prefix.push(prefix[prefix.len - 1] + row.node_cap); }
    }
    var bounds: i64[>..] = [];
    check_probe_boundaries(candidates.len, buckets, prefix[..], bounds);
    for i in 0..buckets {
        outputs.push(CheckBatchOut { base: bounds[i],""")
once("            validation_end: candidates.len * (i + 1) / buckets,",
     "            validation_end: bounds[i + 1],")
once("""    let ctx = CheckBatchCtx { program: p, elem_bad: values[..0], nodes: p.nodes[..], types: p.types[..], symbols: p.symbols[..], tokens: p.tokens[..], text: p.text[..],""",
     """    let ctx = CheckBatchCtx { program: p, elem_bad: values[..0], chunk_profile: profiling,
        nodes: p.nodes[..], types: p.types[..], symbols: p.symbols[..], tokens: p.tokens[..], text: p.text[..],""")
once("""    gp_check_dispatch(p.jobs, ctx, outputs[..]);
    if watch_active {
        for row in c.batch_out { watch_save_typed(p, c, row); }
    }""",
     """    let dispatched = if profiling { clock_ns() } else { 0 };
    let phase_jobs = if serial { 1 } else { p.jobs };
    gp_check_dispatch(phase_jobs, ctx, outputs[..]);
    if profiling {
        check_probe_chunk_rows(0, phase_jobs, dispatched - started, clock_ns() - dispatched, outputs[..]);
        check_probe_body_rejections(p, c.batch_out[..]);
    }
    if watch_active {
        for row in c.batch_out { watch_save_typed(p, c, row); }
    }""")
p.write_text(s)
