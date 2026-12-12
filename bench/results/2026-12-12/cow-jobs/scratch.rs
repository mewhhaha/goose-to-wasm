        // Bench-only hook. The runner arms this once for the parent Store.
        // Leave the normal anonymous reservation and both guards in place.
        if let Some(file) = SCRATCH.lock().unwrap().take() {
            use std::os::fd::AsRawFd;
            let bytes = file.metadata().map_err(|_| Error::msg("scratch size"))?.len() as usize;
            if bytes > eff_max_pages as usize * WASM_PAGE_BYTES as usize {
                unsafe { libc::munmap(base, reserve_bytes); }
                return Err(Error::msg("scratch too large"));
            }
            // SAFETY: this is a prefix of our successful, still uncommitted
            // private reservation. Existing growth code controls mprotect.
            let mapped = unsafe {
                libc::mmap(base, bytes, libc::PROT_NONE, libc::MAP_SHARED | libc::MAP_FIXED,
                           file.as_raw_fd(), 0)
            };
            if mapped == libc::MAP_FAILED {
                unsafe { libc::munmap(base, reserve_bytes); }
                return Err(Error::msg("scratch mmap failed"));
            }
        }
