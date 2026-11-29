// Shared by the three native Wasm hosts. Limit the bytes read even for
// sparse files or a caller asking for i64::MAX bytes at EOF.
use std::fs::File;
use std::io::{Read, Seek, SeekFrom};
use std::path::Path;

pub fn read(path: &Path, offset: i64, limit: i64) -> Option<Vec<u8>> {
    let offset = u64::try_from(offset).ok()?;
    let limit = u64::try_from(limit).ok()?;
    let mut file = File::open(path).ok()?;
    file.seek(SeekFrom::Start(offset)).ok()?;
    let mut data = Vec::new();
    file.take(limit).read_to_end(&mut data).ok()?;
    Some(data)
}
