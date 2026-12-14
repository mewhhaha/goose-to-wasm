// Built only as the experimental host's library test.
#[cfg(test)]
mod packet;
#[cfg(test)]
mod tables;

#[cfg(test)]
mod tests {
    use super::{packet::new_image, tables::Tables};
    use std::{fs::File, os::fd::AsRawFd};

    const SIZE: usize = 2 << 20;
    struct Region(*mut u8);

    impl Region {
        fn new(file: Option<&File>) -> Self {
            let (flags, fd) = match file {
                Some(f) => (libc::MAP_SHARED, f.as_raw_fd()),
                None => (libc::MAP_ANONYMOUS | libc::MAP_PRIVATE, -1),
            };
            // SAFETY: fresh mapping backed by SIZE bytes or anonymous pages.
            let p = unsafe {
                libc::mmap(
                    std::ptr::null_mut(),
                    SIZE,
                    libc::PROT_READ | libc::PROT_WRITE,
                    flags,
                    fd,
                    0,
                )
            };
            assert_ne!(p, libc::MAP_FAILED);
            Self(p.cast())
        }

        fn bytes(&mut self) -> &mut [u8] {
            // SAFETY: this object owns the whole mapping, including remapped pages.
            unsafe { std::slice::from_raw_parts_mut(self.0, SIZE) }
        }
    }

    impl Drop for Region {
        fn drop(&mut self) {
            unsafe {
                libc::munmap(self.0.cast(), SIZE);
            }
        }
    }

    fn check(direct: bool, pos: usize) {
        let mut parent = Tables::default();
        if direct {
            let f = new_image().unwrap();
            f.set_len(SIZE as u64).unwrap();
            parent.backing = Some(f);
        }
        let mut source = Region::new(parent.backing.as_ref());
        let len = (1 << 20) + 32;
        let range = pos..pos + len;
        source.bytes().fill(42);
        let mut workers = [Tables::default(), Tables::default(), Tables::default()];
        for (i, worker) in workers.iter_mut().enumerate() {
            if i == 2 {
                for off in [0, len / 2, len - 1] {
                    source.bytes()[pos + off] = 18;
                }
            }
            // SAFETY: the parent is stopped and the region is exclusively held.
            unsafe {
                parent
                    .publish(pos, &mut source.bytes()[range.clone()])
                    .unwrap();
            }
            worker.pending = std::mem::take(&mut parent.pending);
        }
        assert_eq!(parent.reused, len);
        source.bytes()[range.clone()].fill(66);
        drop(parent);
        let mut regions = [Region::new(None), Region::new(None), Region::new(None)];
        for i in [2, 1, 0] {
            let dst = regions[i].bytes();
            let start = 4096 + pos;
            // SAFETY: checked, private interval with the same page offset as the source.
            unsafe {
                workers[i].receive(&mut dst[start..start + len]).unwrap();
            }
            let mut expected = vec![42; len];
            if i == 2 {
                for off in [0, len / 2, len - 1] {
                    expected[off] = 18;
                }
            }
            assert!(dst[start..start + len] == expected);
            dst[start..start + len].fill(i as u8 + 1);
            assert_eq!(dst[start - 1], 0);
            assert_eq!(dst[start + len], 0);
        }
        assert!(source.bytes()[range].iter().all(|&x| x == 66));
        assert_eq!(source.bytes()[pos - 1], 42);
        assert_eq!(source.bytes()[pos + len], 42);
        for (i, r) in regions.iter_mut().enumerate() {
            assert!(
                r.bytes()[4096 + pos..4096 + pos + len]
                    .iter()
                    .all(|&x| x == i as u8 + 1)
            );
        }
    }

    #[test]
    fn direct_table_versions() {
        check(true, 4096);
        check(true, 41);
    }

    #[test]
    fn snapshot_table_versions() {
        check(false, 4096);
        check(false, 41);
    }

    #[test]
    fn reject_invalid_destinations() {
        let mut state = Tables::default();
        let mut src = Region::new(None);
        let mut dst = Region::new(None);
        let n = 1 << 20;
        // SAFETY: fresh private regions. Bad alignment and lengths must fail before mapping.
        unsafe {
            state.publish(0, &mut src.bytes()[..n]).unwrap();
            assert!(state.receive(&mut dst.bytes()[1..n + 1]).is_err());
            state.publish(0, &mut src.bytes()[..n]).unwrap();
            assert!(state.receive(&mut dst.bytes()[..n - 1]).is_err());
            assert!(state.receive(&mut dst.bytes()[..n]).is_err());
        }
    }
}
