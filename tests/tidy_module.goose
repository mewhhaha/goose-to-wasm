// Applies tidy_body to modules from standard input, to test it by itself. Each
// module follows its length in LEB128. The output has the same form.
// tests/test_wasm_tidy.py compiles this next to the files of selfhost/.
import os;
import wasm;
import tidy;

fn tidy_module(t: Tidy&, data: u8[:], out: u8[>..]&) {
    out.append(data[..8]);
    var types: u8[:][>..] = [];
    var functions: i64[>..] = [];
    var fixups: CgFixup[>..] = [];
    var at = 8;
    while at < data.len {
        let kind = data[at] as i64; at++;
        let size = tidy_u(data, at);
        let start = at;
        let end = at + size;
        if kind == 1 {
            let count = tidy_u(data, at);
            for _ in count {
                assert(data[at] == 0x60); at++;
                let params = tidy_u(data, at);
                types.push(data[at..at + params]);
                at += params;
                let results = tidy_u(data, at); at += results;
            }
        }
        if kind == 3 { let count = tidy_u(data, at); for _ in count { functions.push(tidy_u(data, at)); } }
        if kind == 10 {
            let count = tidy_u(data, at);
            var code: u8[>..] = []; wb_u(code, count);
            for f in count {
                let length = tidy_u(data, at);
                var body: u8[>..] = []; body.append(data[at..at + length]);
                at += length;
                let kinds = types[functions[f]];
                t.params = kinds.len;
                for k in kinds.len { t.types[k] = kinds[k]; }
                var spare: u8[>..] = [];
                var none = 0;
                let _ = tidy_body(t, body, spare, fixups, none);
                wb_u(code, body.len); code.append(body);
            }
            wb_section(out, 10, code);
        } else { wb_section(out, kind, data[start..end]); }
        at = end;
    }
}

fn main() {
    var data: u8[>..] = [];
    loop {
        var part: u8[>..] = [];
        if !read_stdin(part, 65536) || part.len == 0 { break; }
        data.append(part);
    }
    var t = Tidy {};
    var out: u8[>..] = [];
    var at = 0;
    while at < data.len {
        let size = tidy_u(data, at);
        var module: u8[>..] = [];
        tidy_module(t, data[at..at + size], module);
        wb_u(out, module.len);
        out.append(module);
        at += size;
    }
    write_stdout(out);
}
