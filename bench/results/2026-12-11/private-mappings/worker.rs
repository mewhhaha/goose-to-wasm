// Pinned single-module Linux experiment. The parent stays suspended until
// every worker store has been dropped. Only then may it modify shared pages.
fn dispatch_wave(caller: &mut Caller<HostState>, args: &[Val], export: &str) -> Result<Out, Error> {
    let start = Instant::now();
    let (eng, module, limit) = caller.data().batch.clone().ok_or_else(|| host_err("nested worker"))?;
    let ctx = arg_i64(args, 0)?;
    let ptr = arg_u64(args, 1)?;
    let count = arg_u64(args, 2)?;
    let jobs = arg_u64(args, 3)?.min(count);
    assert!((2..=8).contains(&jobs));
    let mut globals = vec![];
    for idx in 0..12 {
        let Some(Extern::Global(g)) = caller.get_export(&format!("batch_g{idx}")) else {
            return Err(host_err("missing compiler global"));
        };
        globals.push(g.get(&mut *caller));
    }
    let bytes = get_mem(caller)?.data_size(&*caller);
    let results = std::thread::scope(|scope| {
        let mut handles = vec![];
        for j in 0..jobs {
            let (eng, module, globals) = (&eng, &module, &globals);
            handles.push(std::thread::Builder::new().stack_size(64 << 20)
                .spawn_scoped(scope, move || {
                    let mut store = Store::new(eng, HostState::new(vec![], None, limit));
                    store.limiter(|s| &mut s.limits);
                    let linker = build_linker(eng, module).unwrap();
                    let instance = linker.instantiate(&mut store, module).unwrap();
                    let memory = instance.get_memory(&mut store, "memory").unwrap();
                    store.data_mut().memory = Some(memory);
                    // Instantiation wrote the static segments to private pages.
                    // Drop just those pages to see the current parent values.
                    let initial = memory.data_mut(&mut store);
                    unsafe extern "C" { fn madvise(p: *mut u8, len: usize, advice: i32) -> i32; }
                    // SAFETY: page-aligned MAP_PRIVATE memory owned by this store.
                    // No guest code executes in this instance before the reset.
                    assert_eq!(unsafe { madvise(initial.as_mut_ptr(), initial.len(), 4) }, 0);
                    let pages = (bytes - initial.len()) >> 16;
                    if pages > 0 { memory.grow(&mut store, pages as u64).unwrap(); }
                    assert_eq!(memory.data_size(&store), bytes);
                    for (i, v) in globals.iter().enumerate() {
                        instance.get_global(&mut store, &format!("batch_g{i}")).unwrap()
                            .set(&mut store, v.clone()).unwrap();
                    }
                    let ready = start.elapsed().as_micros();
                    let f = instance.get_func(&mut store, export).unwrap();
                    let slice = (ptr as u128) | ((count as u128) << 64);
                    let begin = (count * j / jobs) as i64;
                    let end = (count * (j + 1) / jobs) as i64;
                    if let Err(e) = f.call(&mut store, &[Val::I64(ctx), Val::V128(slice),
                            Val::I64(begin), Val::I64(end)], &mut []) {
                        panic!("worker {j}: {e}, {:?}", store.data().abort_message);
                    }
                    let replies = std::mem::take(&mut store.data_mut().replies);
                    let sizes = std::mem::take(&mut store.data_mut().sizes);
                    if export == "wasm_batch" {
                        assert_eq!(replies.len(), (end-begin) as usize * 6);
                    } else {
                        assert_eq!(sizes.len(), (end-begin) as usize * 9);
                    }
                    (replies, sizes, ready)
                }).unwrap());
        }
        handles.into_iter().map(|h| h.join().unwrap()).collect::<Vec<_>>()
    });
    let mut sent = 0;
    let mut setup = 0;
    caller.data_mut().sizes.clear();
    for (parts, sizes, ready) in results {
        setup = setup.max(ready);
        caller.data_mut().sizes.extend(sizes);
        for (ptr, data) in parts {
            sent += data.len();
            write_mem(caller, ptr, &data)?;
        }
    }
    eprintln!("{export} jobs {jobs} ready_us {setup} wave_us {} sent {sent}", start.elapsed().as_micros());
    Ok(Out::Int(1))
}
