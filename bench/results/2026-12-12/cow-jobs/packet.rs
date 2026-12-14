// Linux x86-64 experiment for wtime's private, fixed-base linear memories.
// Only whole pages *inside* the argument packet are replaced. The unaligned
// head and tail are ordinary owned copies. No file writes after publication.
use std::fs::File;
use std::io::{self, Write};
use std::os::fd::{AsRawFd, FromRawFd};

const PAGE: usize = 4096;

pub enum Packet {
    Copy(Vec<u8>),
    Snapshot {
        image: File,
        offset: i64,
        head: Vec<u8>,
        body: usize,
        tail: Vec<u8>,
    },
}

// SAFETY: the caller must own this page-aligned interval inside a committed,
// private wtime mmap. The Store is stopped for the duration of this operation.
unsafe fn install(dst: *mut u8, size: usize, file: &File, offset: i64) -> io::Result<()> {
    assert_eq!(dst as usize % PAGE, 0);
    assert_eq!(size % PAGE, 0);
    let result = unsafe {
        libc::mmap(
            dst.cast(),
            size,
            libc::PROT_READ | libc::PROT_WRITE,
            libc::MAP_PRIVATE | libc::MAP_FIXED,
            file.as_raw_fd(),
            offset,
        )
    };
    if result == libc::MAP_FAILED {
        return Err(io::Error::last_os_error());
    }
    Ok(())
}

pub fn new_image() -> io::Result<File> {
    // SAFETY: the name is nul terminated.
    let fd = unsafe { libc::memfd_create(c"goose-packet".as_ptr(), libc::MFD_CLOEXEC) };
    if fd < 0 {
        return Err(io::Error::last_os_error());
    }
    // SAFETY: fd is newly created and has exactly one owner.
    Ok(unsafe { File::from_raw_fd(fd) })
}

impl Packet {
    // SAFETY: input is a checked subslice of the private, stopped parent Store.
    pub unsafe fn capture(input: &mut [u8], backing: Option<(File, usize)>) -> io::Result<Self> {
        if input.len() < 1024 * 1024 {
            return Ok(Self::Copy(input.to_vec()));
        }
        // SAFETY: sysconf has no pointer arguments.
        if unsafe { libc::sysconf(libc::_SC_PAGESIZE) } != PAGE as _ {
            return Err(io::Error::other("expected 4 KiB pages"));
        }
        let skip = input.as_ptr().align_offset(PAGE);
        let body = (input.len() - skip) / PAGE * PAGE;
        let head = input[..skip].to_vec();
        let tail = input[skip + body..].to_vec();
        let pages = &mut input[skip..skip + body];
        let (image, offset) = if let Some((file, start)) = backing {
            // The guest already serialized its arguments directly into this file.
            // Privatize only the complete packet pages before returning to Wasm.
            (file, (start + skip) as i64)
        } else {
            let mut file = new_image()?;
            file.write_all(pages)?;
            (file, 0)
        };
        // SAFETY: the file now contains the exact bytes of these complete pages.
        unsafe { install(pages.as_mut_ptr(), body, &image, offset)? };
        Ok(Self::Snapshot {
            image,
            offset,
            head,
            body,
            tail,
        })
    }

    pub fn len(&self) -> usize {
        match self {
            Self::Copy(v) => v.len(),
            Self::Snapshot {
                head, body, tail, ..
            } => head.len() + body + tail.len(),
        }
    }

    pub fn space(&self) -> usize {
        self.len()
            + if matches!(self, Self::Snapshot { .. }) {
                PAGE - 1
            } else {
                0
            }
    }

    // SAFETY: dst covers the requested space in the stopped worker's private mmap.
    pub unsafe fn deliver(&self, dst: &mut [u8]) -> io::Result<usize> {
        assert_eq!(dst.len(), self.space());
        match self {
            Self::Copy(v) => {
                dst.copy_from_slice(v);
                Ok(0)
            }
            Self::Snapshot {
                image,
                offset,
                head,
                body,
                tail,
            } => {
                let delta = dst[head.len()..].as_ptr().align_offset(PAGE);
                let start = delta + head.len();
                dst[delta..start].copy_from_slice(head);
                dst[start + body..delta + self.len()].copy_from_slice(tail);
                let pages = &mut dst[start..start + body];
                // SAFETY: aligned and bounded by the extra page requested above.
                unsafe { install(pages.as_mut_ptr(), *body, image, *offset)? };
                Ok(delta)
            }
        }
    }
}
