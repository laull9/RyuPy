//! 对比本次打包的 Linux libpython 与其去调试副本，不加载库、不依赖工具输出。
//! 仅验 ELF64 小端常规共享库的加载映像；不证明非加载节、调试内容或运行行为。

use std::fs::File;
use std::io::{self, Read, Seek, SeekFrom};
use std::path::Path;

const MAX_SIZE: u64 = 1 << 30;
const MAX_PH: u16 = 128;
const EH: usize = 64;
const PH: usize = 56;

fn check(ok: bool, reason: &'static str) -> io::Result<()> {
    if ok {
        Ok(())
    } else {
        Err(io::Error::new(io::ErrorKind::InvalidData, reason))
    }
}

fn word(b: &[u8], i: usize) -> u16 {
    u16::from_le_bytes([b[i], b[i + 1]])
}

fn wide(b: &[u8], i: usize) -> u64 {
    let mut bytes = [0; 8];
    bytes.copy_from_slice(&b[i..i + 8]);
    u64::from_le_bytes(bytes)
}

/// 只排除 e_shoff、e_shnum、e_shstrndx；先确保节表仍合法落在文件内。
fn header(file: &mut (impl Read + Seek)) -> io::Result<([u8; EH], u64)> {
    let size = file.seek(SeekFrom::End(0))?;
    check((EH as u64..=MAX_SIZE).contains(&size), "ELF 大小超限")?;
    file.rewind()?;
    let mut h = [0; EH];
    file.read_exact(&mut h)?;
    check(
        &h[..7] == b"\x7fELF\x02\x01\x01"
            && word(&h, 16) == 3
            && word(&h, 18) == 62
            && h[20..24] == 1u32.to_le_bytes()
            && word(&h, 52) == 64
            && word(&h, 54) == 56
            && word(&h, 58) == 64,
        "仅支持 x86_64 ELF64 LE ET_DYN",
    )?;
    let count = word(&h, 56);
    let sections = word(&h, 60);
    let start = wide(&h, 40);
    check(
        wide(&h, 32) == EH as u64
            && (1..=MAX_PH).contains(&count)
            && start >= EH as u64 + u64::from(count) * PH as u64
            && start & 7 == 0
            && start <= size
            && (1..0xff00).contains(&sections)
            && (1..sections).contains(&word(&h, 62))
            && u64::from(sections) * 64 <= size - start,
        "ELF 程序头或节表越界",
    )?;
    h[40..48].fill(0);
    h[60..64].fill(0);
    Ok((h, size))
}

fn compare(a: &mut (impl Read + Seek), b: &mut (impl Read + Seek)) -> io::Result<()> {
    let (h, a_len) = header(a)?;
    let (other, b_len) = header(b)?;
    check(h == other, "ELF 文件头不同")?;
    let limit = a_len.min(b_len);
    let mut loads = Vec::new();
    let mut dynamic = None;
    let mut executable = false;
    let mut last = 0;
    for _ in 0..word(&h, 56) {
        let mut p = [0; PH];
        let mut q = [0; PH];
        a.read_exact(&mut p)?;
        b.read_exact(&mut q)?;
        check(p == q, "ELF 程序头不同")?;
        let offset = wide(&p, 8);
        let len = wide(&p, 32);
        check(offset <= limit && len <= limit - offset, "ELF 段越界")?;
        let end = offset + len;
        if p[..4] == 1u32.to_le_bytes() {
            // 仅接收按文件偏移递增的不重叠 PT_LOAD，比较总量不超过文件大小。
            check(
                offset >= last && len <= wide(&p, 40),
                "不支持的 PT_LOAD 布局",
            )?;
            executable |= p[4] & 1 != 0 && len != 0;
            loads.push((offset, end));
            last = end;
        } else if p[..4] == 2u32.to_le_bytes() {
            check(
                dynamic.is_none() && offset >= EH as u64 && len >= 16 && len & 15 == 0,
                "不支持的 PT_DYNAMIC 布局",
            )?;
            dynamic = Some((offset, end));
        }
    }
    // DT 表必须完全落在同一加载段内，因此逐字节比较也覆盖动态项及其填充。
    check(
        executable
            && dynamic
                .is_some_and(|(lo, hi)| loads.iter().any(|&(start, end)| start <= lo && hi <= end)),
        "缺少可执行段或未覆盖 PT_DYNAMIC",
    )?;
    let mut left = [0; 32768];
    let mut right = [0; 32768];
    for (offset, end) in loads {
        // 前 64 字节已单独比较，其余字节不允许归一化。
        let start = offset.max(EH as u64);
        if start >= end {
            continue;
        }
        a.seek(SeekFrom::Start(start))?;
        b.seek(SeekFrom::Start(start))?;
        let mut remaining = (end - start) as usize;
        while remaining != 0 {
            let n = remaining.min(left.len());
            a.read_exact(&mut left[..n])?;
            b.read_exact(&mut right[..n])?;
            check(left[..n] == right[..n], "ELF PT_LOAD 内容不同")?;
            remaining -= n;
        }
    }
    Ok(())
}

pub(crate) fn verify(original: &Path, stripped: &Path) -> io::Result<()> {
    compare(&mut File::open(original)?, &mut File::open(stripped)?)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    // 两个程序头、一个覆盖 DT_NULL 的加载段，尾部为可裁剪的非加载区。
    fn fixture(n: u16) -> Vec<u8> {
        let mut f = vec![0; 256 + usize::from(n) * 72];
        f[..7].copy_from_slice(b"\x7fELF\x02\x01\x01");
        for (i, v) in [
            (16, 3),
            (18, 62),
            (20, 1),
            (32, 64),
            (40, 256 + n * 8),
            (52, 64),
            (54, 56),
            (56, 2),
            (58, 64),
            (60, n),
            (62, n - 1),
            (64, 1),
            (68, 5),
            (96, 256),
            (104, 256),
            (120, 2),
            (128, 224),
            (152, 16),
            (160, 16),
        ] {
            f[i..i + 2].copy_from_slice(&v.to_le_bytes());
        }
        f
    }

    #[test]
    fn section_metadata_only() {
        let original = fixture(4);
        let stripped = fixture(2);
        let test =
            |candidate: &[u8]| compare(&mut Cursor::new(&original), &mut Cursor::new(candidate));
        test(&stripped).unwrap();
        for pos in [18, 24, 68, 200, 224, 255] {
            let mut changed = stripped.clone();
            changed[pos] ^= 1;
            assert!(test(&changed).is_err(), "offset {pos}");
        }
        for end in 0..stripped.len() {
            assert!(test(&stripped[..end]).is_err(), "size {end}");
        }
    }
}
