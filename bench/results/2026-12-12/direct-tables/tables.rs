// Parent publishes immutable images, one per flat argument. Each worker
// receives exactly its own FIFO of images, with private mappings on write.
use crate::packet::Packet;
use std::collections::VecDeque;
use std::fs::File;
use std::io;
use std::os::fd::AsRawFd;
use std::sync::Arc;

pub type Bundle = (Vec<u8>, VecDeque<Arc<Packet>>);

#[derive(Default)]
pub struct Tables {
    pub backing: Option<File>,
    pub pending: VecDeque<Arc<Packet>>,
    prior: Vec<(usize, Arc<Packet>)>,
    pub copied: usize,
    pub shared: usize,
    pub reused: usize,
}

fn unchanged(packet: &Packet, bytes: &[u8]) -> io::Result<bool> {
    let Packet::Snapshot { image, offset, head, body, tail } = packet else {
        return Ok(false);
    };
    if !bytes.starts_with(head) || !bytes.ends_with(tail) {
        return Ok(false);
    }
    // SAFETY: the snapshot's complete pages are immutable, the file is alive
    // and no writable shared mapping covers this interval.
    unsafe {
        let p = libc::mmap(std::ptr::null_mut(), *body, libc::PROT_READ, libc::MAP_PRIVATE,
                           image.as_raw_fd(), *offset);
        if p == libc::MAP_FAILED {
            return Err(io::Error::last_os_error());
        }
        let equal = std::slice::from_raw_parts(p.cast::<u8>(), *body)
            == &bytes[head.len()..head.len() + *body];
        libc::munmap(p, *body);
        Ok(equal)
    }
}

impl Tables {
    // SAFETY: caller provides a checked range in a stopped, private Wasm
    // instance. If backed, file offsets equal guest offsets in this Store.
    pub unsafe fn publish(&mut self, start: usize, bytes: &mut [u8]) -> io::Result<()> {
        let end = start + bytes.len();
        if bytes.len() < 1 << 20 || std::env::var_os("TABLE_COPY").is_some() {
            self.copied += bytes.len();
            self.pending.push_back(Arc::new(Packet::Copy(bytes.to_vec())));
            return Ok(());
        }
        let mut overlap = false;
        for (pos, old) in &self.prior {
            if *pos == start && old.len() == bytes.len() && unchanged(old, bytes)? {
                self.reused += bytes.len();
                self.pending.push_back(Arc::clone(old));
                return Ok(());
            }
            overlap |= *pos < end && start < *pos + old.len();
        }
        // Any previously published pages can already be private and dirty.
        // On overlap, take a fresh snapshot of the current bytes.
        let backing = if overlap { None } else {
            self.backing.as_ref().map(File::try_clone).transpose()?.map(|f| (f, start))
        };
        if backing.is_some() {
            self.shared += bytes.len();
        } else {
            self.copied += bytes.len();
        }
        let table = Arc::new(unsafe { Packet::capture(bytes, backing) }?);
        self.prior.push((start, Arc::clone(&table)));
        self.pending.push_back(table);
        Ok(())
    }

    // SAFETY: dst belongs to an exclusively held worker Store. The guest
    // reserved the entire array and matched its page offset to the source.
    pub unsafe fn receive(&mut self, dst: &mut [u8]) -> io::Result<()> {
        let table = self.pending.pop_front().ok_or_else(|| io::Error::other("missing table"))?;
        if dst.len() != table.len() {
            return Err(io::Error::other("unexpected table length"));
        }
        if let Packet::Snapshot { head, .. } = &*table {
            if dst.as_ptr().align_offset(4096) != head.len() {
                return Err(io::Error::other("unexpected table alignment"));
            }
        }
        unsafe { table.deliver(dst)? };
        Ok(())
    }
}
