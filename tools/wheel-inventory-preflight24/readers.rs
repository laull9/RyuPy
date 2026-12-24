//! Test-only dependency smoke: bounded by-index read of the two original wheel locks.
//! This is not a production wheel loader; never extract files.
use base64::{Engine, engine::general_purpose::URL_SAFE_NO_PAD};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fs::File;
use std::io::{Cursor, Read};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    for path in std::env::args_os().skip(1) {
        let file = File::open(&path)?;
        assert!(file.metadata()?.len() <= 16 * 1024 * 1024);
        let mut raw = Vec::new();
        file.take(16 * 1024 * 1024 + 1).read_to_end(&mut raw)?;
        assert!(raw.len() <= 16 * 1024 * 1024);
        let mut zip = zip::ZipArchive::new(Cursor::new(raw.as_slice()))?;
        assert!(zip.len() <= 4096 && zip.offset() == 0);
        assert!(!zip.has_duplicate_names(), "duplicate central name");
        assert!(!zip.has_overlapping_entries()?, "overlapping archive entries");
        let mut members = BTreeMap::new();
        let mut total = 0_u64;
        for i in 0..zip.len() {
            let mut row = zip.by_index(i)?;
            let name = row.name()?.into_owned();
            assert!(name.is_ascii() && name.as_bytes() == row.name_raw(), "raw name");
            let safe = if row.is_dir() { name.strip_suffix('/').unwrap_or(&name) } else { &name };
            assert!(row.enclosed_name().is_some() && !safe.contains(['\\', ':']) && safe.split('/').all(|p| !p.is_empty() && p != "." && p != ".."), "unsafe archive path");
            // Read only the local header name; the vetted library handles ZIP parsing/decompression.
            let offset = usize::try_from(row.header_start())?;
            let head = raw.get(offset..offset.checked_add(30).unwrap()).unwrap();
            assert_eq!(&head[..4], b"PK\x03\x04");
            let namesize = usize::from(u16::from_le_bytes([head[26], head[27]]));
            let nameoff = offset.checked_add(30).unwrap();
            assert_eq!(raw.get(nameoff..nameoff.checked_add(namesize).unwrap()).unwrap(), row.name_raw(), "local name differs from central");
            if row.is_dir() { continue; }
            assert!(row.is_file() && !row.is_symlink() && !row.encrypted(), "special or encrypted entry");
            assert!(matches!(row.compression(), zip::CompressionMethod::Stored | zip::CompressionMethod::Deflated));
            let size = row.size();
            assert!(size <= 16 * 1024 * 1024 && size <= row.compressed_size().checked_mul(1024).and_then(|n| n.checked_add(1024)).unwrap(), "archive entry/ratio cap");
            total = total.checked_add(size).unwrap();
            assert!(total <= 64 * 1024 * 1024);
            let mut data = Vec::new();
            (&mut row).take(size + 1).read_to_end(&mut data)?;
            assert_eq!(data.len() as u64, size);
            assert!(members.insert(name, data).is_none());
        }
        let records: Vec<_> = members.keys().filter(|p| p.ends_with(".dist-info/RECORD")).collect();
        assert_eq!(records.len(), 1);
        let record = records[0];
        let mut reader = csv::ReaderBuilder::new().has_headers(false).from_reader(members[record].as_slice());
        let mut seen = BTreeSet::new();
        for row in reader.records() {
            let row = row?;
            assert_eq!(row.len(), 3);
            let name = &row[0];
            assert!(seen.insert(name.to_owned()));
            let data = &members[name];
            if name == record.as_str() {
                assert_eq!((&row[1], &row[2]), ("", ""));
            } else {
                let actual = URL_SAFE_NO_PAD.decode(row[1].strip_prefix("sha256=").unwrap()).map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e.to_string()))?;
                assert_eq!(actual, Sha256::digest(data).as_slice());
                assert_eq!(row[2].parse::<usize>()?, data.len());
            }
        }
        assert_eq!(seen.len(), members.len());
        println!("WHEEL_RUST_READERS_ACTUAL {:?} {} {}", path, members.len(), total);
    }
    Ok(())
}
