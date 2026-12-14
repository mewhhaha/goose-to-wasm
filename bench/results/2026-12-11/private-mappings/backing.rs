        // One module per process. Its first instance owns a sparse file.
        // Subsequent instances map the same offsets privately during a wave.
        use std::{fs::File, os::fd::{AsRawFd, FromRawFd}, sync::OnceLock};
        static IMAGE: OnceLock<File> = OnceLock::new();
        let shared = IMAGE.get().is_none();
        if shared {
            // SAFETY: the name is nul terminated. Transfer ownership only on success.
            let fd = unsafe { libc::memfd_create(c"goose".as_ptr(), libc::MFD_CLOEXEC) };
            if fd < 0 { return Err(Error::msg("memfd_create failed")); }
            let file = unsafe { File::from_raw_fd(fd) };
            file.set_len(reserve_bytes as u64).map_err(|_| Error::msg("ftruncate failed"))?;
            IMAGE.set(file).map_err(|_| Error::msg("two parent stores"))?;
        }
        let file = IMAGE.get().unwrap();
        if file.metadata().map_err(|_| Error::msg("fstat failed"))?.len() != reserve_bytes as u64 {
            return Err(Error::msg("worker reservation mismatch"));
        }
        let mode = if shared { libc::MAP_SHARED } else { libc::MAP_PRIVATE };
        // SAFETY: retain the existing PROT_NONE reservation including guard space.
        // Each worker sees the parent's image until it writes its own private page.
        let base = unsafe {
            libc::mmap(std::ptr::null_mut(), reserve_bytes, libc::PROT_NONE,
                       mode | libc::MAP_NORESERVE, file.as_raw_fd(), 0)
        };
        if base != libc::MAP_FAILED && shared {
            // SAFETY: optional hint within the newly allocated mapping.
            unsafe { libc::madvise(base, reserve_bytes, libc::MADV_HUGEPAGE); }
        }
