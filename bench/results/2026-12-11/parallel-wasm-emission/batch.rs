// Linux x86-64 only. These hints affect the fresh worker memory, never the parent.
const MADV_HUGEPAGE: i32 = 14;
const MADV_NOHUGEPAGE: i32 = 15;

fn advise(pages: &mut [u8], hint: i32) {
    unsafe extern "C" {
        fn madvise(p: *mut u8, len: usize, advice: i32) -> i32;
    }
    // SAFETY: Each slice is within this store's private linear memory and starts
    // on a page boundary. Neither hint changes the contents or permissions.
    let rc = unsafe { madvise(pages.as_mut_ptr(), pages.len(), hint) };
    assert_eq!(rc, 0, "{}", std::io::Error::last_os_error());
}

fn batch_run(caller: &mut Caller<HostState>, args: &[Val]) -> Result<Out, Error> {
    let start = Instant::now();
    let (eng, module, limit) = caller.data().batch.clone().unwrap();
    let ctx = arg_i64(args, 0)?;
    let ptr = arg_u64(args, 1)?;
    let count = arg_u64(args, 2)?;
    let jobs = arg_u64(args, 3)?.min(count);
    assert!((2..=8).contains(&jobs));
    // Snapshot the twelve mutable globals of the pinned Wasm64 compiler.
    let mut globals = vec![];
    for idx in 0..12 {
        let key = format!("batch_g{idx}");
        let Some(Extern::Global(g)) = caller.get_export(&key) else {
            return Err(host_err("missing global"));
        };
        let val = match g.get(&mut *caller) {
            Val::I64(v) => v as usize,
            Val::I32(v) => v as usize,
            _ => unreachable!(),
        };
        globals.push(val);
    }
    let mem = get_mem(caller)?;
    let data = mem.data(&*caller);
    let word = |i: usize| u64::from_le_bytes(data[i..i + 8].try_into().unwrap()) as usize;
    // Global 0 is the stack top, 3 counts live regions, and 9 points to
    // the table of boundaries. A region owns four trailing words.
    let mut ranges = vec![(0, globals[0])];
    for i in 0..globals[3] {
        let a = word(globals[9] + 8 * i);
        let b = word(globals[9] + 8 * i + 8);
        let cursor = word(b - 32);
        if cursor >= a && cursor <= b - 32 {
            if cursor > a {
                ranges.push((a, cursor));
            }
        } else if cursor != 0 {
            panic!("bad cursor {i} {a} {b} {cursor}");
        }
        ranges.push((b - 32, b));
    }
    eprintln!(
        "jobs {jobs} count {count} globals {globals:?} size {} bytes",
        ranges.iter().map(|(a, b)| b - a).sum::<usize>()
    );
    if std::env::var_os("GOOSE_BENCH_FULL_COPY").is_none() {
        // New instances already have zeroed storage beyond the static segment.
        let zeros = [0u8; 8192];
        ranges.retain(|&(a, b)| {
            a == 0 || b - a < 65536 || !data[a..b].chunks(8192).all(|c| c == &zeros[..c.len()])
        });
    }
    eprintln!("input {}", ranges.iter().map(|(a, b)| b - a).sum::<usize>());
    let results = std::thread::scope(|scope| {
        let mut handles = vec![];
        for j in 0..jobs {
            let (eng, module, globals, ranges) = (&eng, &module, &globals, &ranges);
            handles.push(
                std::thread::Builder::new()
                    .stack_size(64 << 20)
                    .spawn_scoped(scope, move || {
                        let mut store = Store::new(eng, HostState::new(vec![], None, limit));
                        store.limiter(|s| &mut s.limits);
                        let linker = build_linker(eng, module).unwrap();
                        let instance = linker.instantiate(&mut store, module).unwrap();
                        let memory = instance.get_memory(&mut store, "memory").unwrap();
                        store.data_mut().memory = Some(memory);
                        let pages = (data.len() - memory.data_size(&store)) >> 16;
                        // Commit virtual memory in chunks, like the compiler growing its regions.
                        for i in (0..pages).step_by(16384) {
                            memory
                                .grow(&mut store, (pages - i).min(16384) as u64)
                                .unwrap();
                        }
                        for (i, &v) in globals.iter().enumerate() {
                            let global = instance
                                .get_global(&mut store, &format!("batch_g{i}"))
                                .unwrap();
                            global
                                .set(
                                    &mut store,
                                    if i == 3 || i == 8 {
                                        Val::I32(v as i32)
                                    } else {
                                        Val::I64(v as i64)
                                    },
                                )
                                .unwrap();
                        }
                        let setup = start.elapsed().as_millis();
                        let dst = memory.data_mut(&mut store);
                        if std::env::var_os("GOOSE_BENCH_FULL_COPY").is_none() {
                            // Sparse region footers otherwise fault entire huge pages on Linux.
                            advise(dst, MADV_NOHUGEPAGE);
                            for &(a, b) in ranges {
                                if b - a > (4 << 20) {
                                    advise(&mut dst[a & !4095..b], MADV_HUGEPAGE);
                                }
                            }
                        }
                        for &(a, b) in ranges {
                            dst[a..b].copy_from_slice(&data[a..b]);
                        }
                        let copied = start.elapsed().as_millis();
                        let f = instance.get_func(&mut store, "wasm_batch").unwrap();
                        let slice = (ptr as u128) | ((count as u128) << 64);
                        let begin = (count * j / jobs) as i64;
                        let end = (count * (j + 1) / jobs) as i64;
                        let r = f.call(
                            &mut store,
                            &[
                                Val::I64(ctx),
                                Val::V128(slice),
                                Val::I64(begin),
                                Val::I64(end),
                            ],
                            &mut [],
                        );
                        if let Err(e) = r {
                            panic!("batch {j}: {e}, {:?}", store.data().abort_message);
                        }
                        let result = std::mem::take(&mut store.data_mut().replies);
                        assert_eq!(result.len(), (end - begin) as usize * 6);
                        eprintln!(
                            "batch {j} setup {setup} copied {copied} done {} bytes {}",
                            start.elapsed().as_millis(),
                            result.iter().map(|(_, b)| b.len()).sum::<usize>()
                        );
                        result
                    })
                    .unwrap(),
            );
        }
        handles
            .into_iter()
            .map(|h| h.join().unwrap())
            .collect::<Vec<_>>()
    });
    let joined = start.elapsed().as_millis();
    // Only the six used output prefixes per bucket are copied back.
    // The parent is suspended throughout and replays in the original order.
    for parts in results {
        for (ptr, b) in parts {
            write_mem(caller, ptr, &b)?;
        }
    }
    eprintln!("joined {joined} merged {}", start.elapsed().as_millis());
    Ok(Out::Int(1))
}
