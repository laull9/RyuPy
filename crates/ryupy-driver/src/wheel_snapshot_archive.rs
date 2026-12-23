//! 仅锁定纯 wheel 的受限普通 ZIP 轮廓；常规 archive/安装器不是本入口。
use crate::resources::validate_layout_artifact_path as portable;
use anyhow::{Context, Result, ensure};
use base64::{Engine, engine::general_purpose::URL_SAFE_NO_PAD};
use rawzip::{CompressionMethod, ZipArchive};
use sha2::{Digest, Sha256};
use std::{collections::BTreeMap, io::Read};
pub(super) const ARCHIVE_MAX: usize = 16 * 1024 * 1024;
const ENTRY_MAX: u64 = 16 * 1024 * 1024;
pub(super) const TOTAL_MAX: u64 = 64 * 1024 * 1024;
pub(super) const COUNT_MAX: u64 = 4096;
fn u16le(bytes: &[u8]) -> u16 {
    u16::from_le_bytes(bytes.try_into().expect("fixed length"))
}
fn u32le(bytes: &[u8]) -> u32 {
    u32::from_le_bytes(bytes.try_into().expect("fixed length"))
}
pub(super) fn sha256(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}
pub(super) fn inspect(
    data: &[u8],
    hash: &str,
    remaining_decoded: u64,
    remaining_entries: u64,
) -> Result<BTreeMap<String, Vec<u8>>> {
    ensure!(
        data.len() <= ARCHIVE_MAX && sha256(data) == hash,
        "wheel 摘要或最大压缩大小不符"
    );
    let archive = ZipArchive::from_slice(data)?;
    let dir = archive.directory_offset();
    let eocd = archive.eocd_offset();
    let footer = data.get(usize::try_from(eocd)?..).context("EOCD 不存在")?;
    ensure!(
        footer.len() == 22
            && footer[..4] == [0x50, 0x4b, 0x05, 0x06]
            && footer[4..8] == [0; 4]
            && footer[8..10] == footer[10..12]
            && u16le(&footer[10..12]) != u16::MAX
            && u64::from(u16le(&footer[10..12])) == archive.entries_hint()
            && u64::from(u32le(&footer[16..20])) == dir
            && dir.checked_add(u64::from(u32le(&footer[12..16]))) == Some(eocd)
            && footer[20..] == [0; 2],
        "仅接受无注释/无 ZIP64/单卷规范 EOCD"
    );
    ensure!(
        (1..=COUNT_MAX.min(remaining_entries)).contains(&archive.entries_hint()),
        "wheel 文件数量超限"
    );
    let mut files = BTreeMap::new();
    let mut spellings = BTreeMap::<String, (String, bool)>::new();
    let mut ranges = Vec::new();
    let mut total = 0u64;
    let mut next_dir = dir;
    let mut iter = archive.entries();
    while let Some(e) = iter.next_entry()? {
        ensure!(
            files.len() < archive.entries_hint() as usize,
            "超出声明文件数量"
        );
        let path = e.file_path();
        let name = std::str::from_utf8(path.as_bytes())?;
        portable(name)?;
        ensure!(!e.is_dir() && !e.mode().is_symlink(), "非普通文件");
        // 仅同一语法、无任何扩展头及自定义 comment；不让额外字段改名、改尺寸、改权限。
        let central_at = usize::try_from(e.central_directory_offset())?;
        let header = data
            .get(central_at..central_at.checked_add(46).context("中心头溢出")?)
            .context("中心头截断")?;
        ensure!(
            e.central_directory_offset() == next_dir
                && header[..4] == [0x50, 0x4b, 0x01, 0x02]
                && header[30..36] == [0; 6]
                && u16le(&header[28..30]) as usize == name.len()
                && e.extra_fields().remaining_bytes().is_empty(),
            "中心头的未知扩展/注释/多卷"
        );
        next_dir = next_dir
            .checked_add(46 + name.len() as u64)
            .context("中心头边界")?;
        // Python wheel 允许 Unix / DOS 的普通文件权限。其它 creator 拒绝。
        let mode = e.external_attributes();
        match e.version_made_by().creator_system().as_u8() {
            3 | 19 => ensure!(
                matches!((mode >> 16) & 0o170000, 0 | 0o100000) && (mode >> 16) & 0o7111 == 0,
                "非普通文件或可执行权限"
            ),
            0 | 10 => ensure!(
                mode & 0x4418 == 0 && (mode >> 16) == 0,
                "DOS 非普通文件或未知权限"
            ),
            _ => anyhow::bail!("未知 ZIP creator"),
        }
        let flags = e.flags().bits();
        ensure!(flags & !0x0806 == 0, "不允许加密/数据描述符/未知 ZIP 标志");
        let mut prefix = String::new();
        for (i, part) in name.split('/').enumerate() {
            if i != 0 {
                prefix.push('/');
            }
            prefix.push_str(part);
            let file = prefix == name;
            let folded = prefix.to_ascii_lowercase();
            if let Some((old, old_file)) = spellings.get(&folded) {
                ensure!(
                    old == &prefix && !file && !old_file,
                    "重复/大小写/文件目录冲突"
                );
            } else {
                spellings.insert(folded, (prefix.clone(), file));
            }
        }
        let local = archive.get_entry(e.wayfinder())?;
        let lh = local.local_header();
        let (start, end) = local.compressed_data_range();
        let raw = e.local_header_offset();
        let raw_at = usize::try_from(raw)?;
        let local_fixed = data
            .get(raw_at..raw_at.checked_add(30).context("本地头溢出")?)
            .context("本地头截断")?;
        let size = e.uncompressed_size_hint();
        let compressed = e.compressed_size_hint();
        ensure!(
            local_fixed[..4] == [0x50, 0x4b, 0x03, 0x04]
                && local_fixed[28..30] == [0; 2]
                && u16le(&local_fixed[26..28]) as usize == name.len()
                && header[6..8] == local_fixed[4..6]
                && u16le(&local_fixed[4..6]) <= 20
                && lh.extra_fields().remaining_bytes().is_empty()
                && lh.file_path().as_bytes() == name.as_bytes()
                && lh.flags().bits() == flags
                && lh.compression_method() == e.compression_method()
                && lh.crc32() == e.crc32()
                && lh.last_modified_dos() == e.last_modified_dos()
                && lh.uncompressed_size_hint() == size
                && lh.compressed_size_hint() == compressed
                && raw.checked_add(30 + name.len() as u64) == Some(start)
                && start.checked_add(compressed) == Some(end)
                && end <= dir
                && local.data().len() as u64 == compressed,
            "中心/本地头、数据范围不一致"
        );
        ensure!(
            size <= ENTRY_MAX && size <= compressed.saturating_mul(1032),
            "文件大小/压缩倍率超限"
        );
        total = total.checked_add(size).context("总大小溢出")?;
        ensure!(
            total <= TOTAL_MAX.min(remaining_decoded),
            "wheel 解压总量超限"
        );
        ranges.push((raw, end));
        let mut bytes = Vec::new();
        match e.compression_method() {
            CompressionMethod::STORE => {
                ensure!(size == compressed, "store 长度不符");
                bytes.extend_from_slice(local.data());
            }
            CompressionMethod::DEFLATE => {
                let mut dec = flate2::bufread::DeflateDecoder::new(local.data());
                (&mut dec).take(size + 1).read_to_end(&mut bytes)?;
                ensure!(dec.total_in() == compressed, "deflate 存在未消费数据");
            }
            _ => anyhow::bail!("未知压缩方式"),
        }
        ensure!(
            bytes.len() as u64 == size && crc32fast::hash(&bytes) == e.crc32(),
            "解压内容大小/CRC不符"
        );
        ensure!(files.insert(name.to_owned(), bytes).is_none(), "重复路径");
    }
    ensure!(
        files.len() as u64 == archive.entries_hint() && next_dir == eocd,
        "中心目录完整性不符"
    );
    // Header 和 payload 均属 disjoint 完整区间；无隐藏前缀、间隙或额外 local entry。
    ranges.sort_unstable();
    let mut at = 0;
    for (start, end) in ranges {
        ensure!(start == at, "本地记录重叠或有未声明间隙");
        at = end;
    }
    ensure!(at == dir, "本地区域边界不符");
    let records: Vec<_> = files
        .keys()
        .filter(|p| p.ends_with(".dist-info/RECORD") && p.matches('/').count() == 1)
        .collect();
    ensure!(records.len() == 1, "唯一 RECORD 缺失");
    let record = records[0];
    let meta = record.strip_suffix("/RECORD").context("RECORD 根不符")?;
    ensure!(
        files.contains_key(&format!("{meta}/METADATA")),
        "METADATA 缺失"
    );
    let wheel = std::str::from_utf8(files.get(&format!("{meta}/WHEEL")).context("WHEEL 缺失")?)?;
    let cols = wheel
        .lines()
        .take_while(|x| !x.is_empty())
        .collect::<Vec<_>>();
    ensure!(
        wheel.is_ascii()
            && !wheel.contains('\0')
            && cols.iter().all(|s| [
                "Wheel-Version: ",
                "Generator: ",
                "Root-Is-Purelib: ",
                "Tag: ",
                "Build: "
            ]
            .iter()
            .any(|key| s.starts_with(key)))
            && wheel.lines().skip(cols.len()).all(str::is_empty),
        "WHEEL 头/主体不符合规范子集"
    );
    ensure!(
        cols.iter()
            .filter(|s| s.starts_with("Wheel-Version:"))
            .copied()
            .eq(["Wheel-Version: 1.0"])
            && cols
                .iter()
                .filter(|s| s.starts_with("Root-Is-Purelib:"))
                .copied()
                .eq(["Root-Is-Purelib: true"]),
        "非受支持纯 Python wheel"
    );
    let tags: Vec<_> = cols
        .iter()
        .filter_map(|s| s.strip_prefix("Tag: "))
        .collect();
    ensure!(
        !tags.is_empty()
            && tags
                .iter()
                .all(|tag| matches!(*tag, "py2-none-any" | "py3-none-any" | "py2.py3-none-any")),
        "不接受带 ABI/平台 tag 的 wheel"
    );
    let mut seen = std::collections::BTreeSet::new();
    let mut reader = csv::ReaderBuilder::new()
        .has_headers(false)
        .from_reader(files[record].as_slice());
    for row in reader.records() {
        let row = row?;
        ensure!(row.len() == 3, "RECORD 字段数量异常");
        let path = &row[0];
        portable(path)?;
        ensure!(seen.insert(path.to_owned()), "RECORD 重复路径");
        let bytes = files.get(path).context("RECORD 记录不属于完整 wheel")?;
        if path == record {
            ensure!(
                row[1].is_empty() && row[2].is_empty(),
                "RECORD 自项不得猜测摘要"
            );
        } else {
            ensure!(
                row[1] == format!("sha256={}", URL_SAFE_NO_PAD.encode(Sha256::digest(bytes)))
                    && row[2] == bytes.len().to_string(),
                "RECORD 摘要或长度不符"
            );
        }
    }
    ensure!(seen.len() == files.len(), "存在未登记文件");
    for (p, b) in &files {
        ensure!(
            p.split('/')
                .next()
                .is_some_and(|part| !part.ends_with(".data")),
            "不支持 wheel 安装映射"
        );
        let lower = p.to_ascii_lowercase();
        ensure!(
            ![
                ".pyc", ".pyo", ".pth", ".so", ".dll", ".pyd", ".dylib", ".exe"
            ]
            .iter()
            .any(|ext| lower.ends_with(ext))
                && !b.starts_with(b"\x7fELF")
                && !b.starts_with(b"MZ")
                && !matches!(
                    b.get(..4),
                    Some(
                        [0xfe, 0xed, 0xfa, 0xce]
                            | [0xfe, 0xed, 0xfa, 0xcf]
                            | [0xce, 0xfa, 0xed, 0xfe]
                            | [0xcf, 0xfa, 0xed, 0xfe]
                            | [0xca, 0xfe, 0xba, 0xbe]
                    )
                ),
            "纯 wheel 不接受预编译可执行代码"
        );
    }
    Ok(files)
}
