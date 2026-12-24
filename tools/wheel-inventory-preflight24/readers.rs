//! Test-only dependency smoke: bounded by-index read of the two original wheel locks.
//! This is not a production wheel loader; never extract files.
use base64::{Engine, engine::general_purpose::URL_SAFE_NO_PAD};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fs::File;
use std::io::Read;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    for path in std::env::args_os().skip(1) {
        let file = File::open(&path)?;
        assert!(file.metadata()?.len() <= 16 * 1024 * 1024);
        let mut zip = zip::ZipArchive::new(file)?;
        assert!(zip.len() <= 4096);
        let mut members = BTreeMap::new();
        let mut total = 0_u64;
        for i in 0..zip.len() {
            let mut row = zip.by_index(i)?;
            if row.is_dir() { continue; }
            let name = row.name().to_owned();
            assert!(row.enclosed_name().is_some() && !name.contains('\\'));
            let size = row.size();
            assert!(size <= 16 * 1024 * 1024);
            total += size;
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
                let actual = URL_SAFE_NO_PAD.decode(row[1].strip_prefix("sha256=").unwrap())?;
                assert_eq!(actual, Sha256::digest(data).as_slice());
                assert_eq!(row[2].parse::<usize>()?, data.len());
            }
        }
        assert_eq!(seen.len(), members.len());
        println!("WHEEL_RUST_READERS_ACTUAL {:?} {} {}", path, members.len(), total);
    }
    Ok(())
}
