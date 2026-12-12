// This is built as the isolated runner's library test target.
#[cfg(test)]
mod packet;

#[cfg(test)]
mod tests {
    use super::packet::{Packet, new_image};
    use std::fs::File;
    use std::os::fd::AsRawFd;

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
            // SAFETY: the unique owner holds this entire read/write mapping.
            unsafe { std::slice::from_raw_parts_mut(self.0, SIZE) }
        }
    }

    impl Drop for Region {
        fn drop(&mut self) {
            // SAFETY: the whole reservation is ours, including replaced pages.
            unsafe {
                libc::munmap(self.0.cast(), SIZE);
            }
        }
    }

    fn check(start: usize, len: usize, direct: bool) {
        let file = direct.then(|| new_image().unwrap());
        if let Some(f) = &file {
            f.set_len(SIZE as u64).unwrap();
        }
        let mut parent = Region::new(file.as_ref());
        let mut worker = Region::new(None);
        let mut second = Region::new(None);
        parent.bytes().fill(42);
        let range = start..start + len;
        let original: Vec<_> = (0..len).map(|i| (i % 251) as u8).collect();
        parent.bytes()[range.clone()].copy_from_slice(&original);
        // SAFETY: all three regions are exclusively owned, stopped and checked.
        unsafe {
            let first =
                Packet::capture(&mut parent.bytes()[range.clone()], file.map(|f| (f, start)))
                    .unwrap();
            parent.bytes()[range.clone()].fill(55);
            let next = Packet::capture(&mut parent.bytes()[range.clone()], None).unwrap();
            parent.bytes()[range.clone()].fill(77);
            // Receive in reverse order after the parent reused the same buffer.
            let b = 41
                + next
                    .deliver(&mut second.bytes()[41..41 + next.space()])
                    .unwrap();
            let a = 19
                + first
                    .deliver(&mut worker.bytes()[19..19 + first.space()])
                    .unwrap();
            drop((first, next));
            assert_eq!(worker.bytes()[a..a + len], original);
            worker.bytes()[a..a + len].fill(99);
            assert!(second.bytes()[b..b + len].iter().all(|&x| x == 55));
            second.bytes()[b..b + len].fill(88);
            assert!(parent.bytes()[range.clone()].iter().all(|&x| x == 77));
            assert!(worker.bytes()[a..a + len].iter().all(|&x| x == 99));
            assert_eq!(parent.bytes()[start - 1], 42);
            assert_eq!(parent.bytes()[start + len], 42);
            assert_eq!(worker.bytes()[a - 1], 0);
            assert_eq!(worker.bytes()[a + len], 0);
        }
    }

    #[test]
    fn copied_snapshot() {
        check(4096, 1 << 20, false);
        check(23, (1 << 20) + 71, false);
    }

    #[test]
    fn file_backed_snapshot() {
        check(4096, 1 << 20, true);
        check(4117, (1 << 20) + 71, true);
    }

    #[test]
    fn small_copy() {
        check(41, 211, false);
    }
}
