//! 原 wheel 的有界 central-directory 读取与完整 RECORD/许可证明。不解包。
use super::*;
use std::io::Cursor;
use zip::{CompressionMethod, ZipArchive};

pub(super) struct Member {
    pub(super) bytes: Vec<u8>,
    pub(super) mode: Option<u32>,
}
pub(super) struct Archive {
    pub(super) members: BTreeMap<String, Member>,
    pub(super) records: Records,
    pub(super) record_path: String,
    pub(super) licenses: Vec<String>,
    pub(super) metadata_name: String,
    pub(super) version: String,
    pub(super) tags: Vec<String>,
}

fn header_values(bytes: &[u8]) -> Result<BTreeMap<String, Vec<String>>> {
    ensure!(bytes.len() as u64 <= META_LIMIT, "wheel 元数据超限");
    let text = std::str::from_utf8(bytes)?;
    let mut headers: BTreeMap<String, Vec<String>> = BTreeMap::new();
    let mut previous: Option<String> = None;
    for line in text.lines() {
        if line.is_empty() {
            break;
        }
        if line.starts_with([' ', '\t']) {
            let previous = previous.as_ref().context("wheel 元数据折行无前项")?;
            let value = headers
                .get_mut(previous)
                .and_then(|v| v.last_mut())
                .context("wheel 元数据折行无值")?;
            value.push('\n');
            value.push_str(line);
            continue;
        }
        let (name, value) = line.split_once(':').context("wheel 元数据头无分隔")?;
        ensure!(
            !name.is_empty() && name.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-'),
            "wheel 元数据头名无效"
        );
        let key = name.to_ascii_lowercase();
        headers
            .entry(key.clone())
            .or_default()
            .push(value.trim().to_owned());
        previous = Some(key);
    }
    Ok(headers)
}
fn one<'a>(headers: &'a BTreeMap<String, Vec<String>>, name: &str) -> Result<&'a str> {
    let values = headers.get(name).context("wheel 元数据缺少身份字段")?;
    let [value] = values.as_slice() else {
        anyhow::bail!("wheel 元数据身份字段重复: {name}");
    };
    ensure!(
        !value.is_empty() && !value.contains('\n'),
        "wheel 元数据字段无效"
    );
    Ok(value)
}
fn normalize(name: &str) -> String {
    let mut result = String::new();
    let mut separator = false;
    for c in name.chars() {
        if matches!(c, '-' | '.' | '_') {
            if !separator {
                result.push('_');
            }
            separator = true;
        } else {
            result.push(c.to_ascii_lowercase());
            separator = false;
        }
    }
    result
}
fn metadata(
    filename: &str,
    dist: &str,
    members: &BTreeMap<String, Member>,
) -> Result<(String, String, Vec<String>, Vec<String>)> {
    let stem = filename
        .strip_suffix(".whl")
        .context("wheel 原档必须为.whl")?;
    let parts: Vec<_> = stem.split('-').collect();
    ensure!(
        parts.len() == 5 && parts[3] == "none" && parts[4] == "any",
        "wheel 首切仅支持纯 Python 无 build tag 的 wheel"
    );
    let (dist_name, version, python) = (parts[0], parts[1], parts[2]);
    ensure!(
        dist == format!("{dist_name}-{version}.dist-info")
            && !dist_name.is_empty()
            && dist_name
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || c == b'_')
            && !version.is_empty(),
        "wheel 名与dist-info不符"
    );
    let meta = members
        .get(&format!("{dist}/METADATA"))
        .context("wheel 缺METADATA")?;
    let wheel = members
        .get(&format!("{dist}/WHEEL"))
        .context("wheel 缺WHEEL")?;
    let meta = header_values(&meta.bytes)?;
    let wheel = header_values(&wheel.bytes)?;
    let name = one(&meta, "name")?;
    let declared_version = one(&meta, "version")?;
    ensure!(
        normalize(name) == normalize(dist_name) && declared_version == version,
        "wheel METADATA 身份与请求不符"
    );
    let meta_version = one(&meta, "metadata-version")?;
    ensure!(
        matches!(meta_version, "2.1" | "2.2" | "2.3" | "2.4"),
        "wheel METADATA 版本未证明"
    );
    ensure!(
        one(&wheel, "wheel-version")? == "1.0" && one(&wheel, "root-is-purelib")? == "true",
        "wheel 不是受支持的纯 Python 发行"
    );
    let tags = wheel.get("tag").context("wheel 无Tag")?;
    let mut expected = BTreeSet::new();
    for p in python.split('.') {
        ensure!(matches!(p, "py2" | "py3"), "wheel Python tag 未证明");
        ensure!(
            expected.insert(format!("{p}-none-any")),
            "wheel Python tag 重复"
        );
    }
    ensure!(
        tags.iter().cloned().collect::<BTreeSet<_>>() == expected && tags.len() == expected.len(),
        "wheel tag 与真实档案名不符"
    );

    let mut licenses = BTreeSet::new();
    let prefix = format!("{dist}/");
    for record_path in members.keys() {
        if let Some(tail) = record_path.strip_prefix(&prefix) {
            if tail.starts_with("licenses/") {
                licenses.insert(record_path.clone());
            } else if !tail.contains('/') {
                let lower = tail.to_ascii_lowercase();
                if ["license", "licence", "copying", "notice"]
                    .iter()
                    .any(|stem| {
                        lower == *stem
                            || lower
                                .strip_prefix(*stem)
                                .is_some_and(|r| r.starts_with(['.', '_', '-']))
                    })
                {
                    licenses.insert(record_path.clone());
                }
            }
        }
    }
    if let Some(values) = meta.get("license-file") {
        let mut declared = BTreeSet::new();
        let mut resolved = BTreeSet::new();
        for item in values {
            paths::portable(item)?;
            ensure!(declared.insert(item), "wheel License-File 头重复");
            let mut candidates = BTreeSet::from([format!("{dist}/licenses/{item}")]);
            if meta_version != "2.4" {
                // PEP639 之前的 wheel/setuptools 曾把许可平铺到 dist-info；
                // 只能从实际原档精确候选选择唯一文件，不允许两项声明共一文件。
                let basename = item.rsplit('/').next().context("wheel 许可声明缺文件名")?;
                candidates.insert(format!("{dist}/{item}"));
                candidates.insert(format!("{dist}/{basename}"));
            }
            let mut found = candidates.iter().filter(|p| members.contains_key(*p));
            let path = found.next().context("wheel 声明的真实许可文件缺失")?;
            ensure!(found.next().is_none(), "wheel 声明许可位置歧义");
            ensure!(
                resolved.insert(path.clone()),
                "wheel 不同许可声明指向同一实际文件"
            );
            licenses.insert(path.clone());
        }
    }
    ensure!(
        !licenses.is_empty() && licenses.len() <= 128,
        "wheel 未提供有界原始许可文件"
    );
    Ok((
        name.to_owned(),
        declared_version.to_owned(),
        tags.clone(),
        licenses.into_iter().collect(),
    ))
}

pub(super) fn read(raw: &[u8], filename: &str, dist: &str) -> Result<Archive> {
    ensure!(raw.len() as u64 <= FILE_LIMIT, "wheel 档案超限");
    paths::portable(dist)?;
    ensure!(
        !dist.contains('/') && dist.ends_with(".dist-info"),
        "wheel dist-info 名无效"
    );
    let mut zip = ZipArchive::new(Cursor::new(raw))?;
    ensure!(
        zip.len() <= ROW_LIMIT
            && zip.offset() == 0
            && !zip.has_duplicate_names()
            && !zip.has_overlapping_entries()?,
        "wheel ZIP 重复/重叠/数量或前置数据无效"
    );
    let mut members = BTreeMap::new();
    let mut names = BTreeSet::new();
    let mut targets = paths::Targets::default();
    let mut total = 0_u64;
    for i in 0..zip.len() {
        let mut row = zip.by_index(i)?;
        let name = row.name()?.into_owned();
        ensure!(
            name.is_ascii() && name.as_bytes() == row.name_raw(),
            "wheel ZIP 原始名称不符"
        );
        let safe = if row.is_dir() {
            name.strip_suffix('/').unwrap_or(&name)
        } else {
            &name
        };
        paths::portable(safe)?;
        ensure!(
            names.insert(safe.to_ascii_lowercase()) && row.enclosed_name().is_some(),
            "wheel ZIP 路径重复/越界"
        );
        // ZIP 按 central directory 寻址；另外核对原 local header 名称，不解包。
        let offset = usize::try_from(row.header_start())?;
        let header = raw
            .get(offset..offset.checked_add(30).context("wheel local header 溢出")?)
            .context("wheel local header 越界")?;
        ensure!(&header[..4] == b"PK\x03\x04", "wheel local header 签名无效");
        let count = usize::from(u16::from_le_bytes([header[26], header[27]]));
        let start = offset.checked_add(30).context("wheel local name 溢出")?;
        let end = start.checked_add(count).context("wheel local name 溢出")?;
        ensure!(
            raw.get(start..end) == Some(row.name_raw()),
            "wheel local 与 central 名称不符"
        );
        ensure!(
            !row.is_symlink() && !row.encrypted(),
            "wheel ZIP 特殊链接或加密项"
        );
        let top = safe.split('/').next().context("wheel ZIP 路径缺顶层")?;
        let folded = top.to_ascii_lowercase();
        ensure!(
            !folded.ends_with(".data") && (!folded.ends_with(".dist-info") || top == dist),
            "wheel 不允许 relocated scheme 或其它dist-info"
        );
        if row.is_dir() {
            targets.insert(safe, paths::Kind::Directory)?;
            continue;
        }
        targets.insert(safe, paths::Kind::Published)?;
        ensure!(
            row.is_file()
                && matches!(
                    row.compression(),
                    CompressionMethod::Stored | CompressionMethod::Deflated
                ),
            "wheel ZIP 不是普通受支持成员"
        );
        let mode = row.unix_mode();
        if let Some(mode) = mode {
            ensure!(
                matches!(mode & 0o170000, 0 | 0o100000) && mode & 0o7000 == 0,
                "wheel ZIP 非普通文件/特殊权限"
            );
        }
        let size = row.size();
        ensure!(
            size <= FILE_LIMIT
                && size
                    <= row
                        .compressed_size()
                        .checked_mul(1024)
                        .and_then(|v| v.checked_add(1024))
                        .context("wheel 压缩比溢出")?,
            "wheel ZIP 解压单项/压缩比超限"
        );
        total = total.checked_add(size).context("wheel ZIP 解压总量溢出")?;
        ensure!(total <= TOTAL_LIMIT, "wheel ZIP 解压总量超限");
        let mut bytes = Vec::new();
        (&mut row).take(size + 1).read_to_end(&mut bytes)?;
        ensure!(bytes.len() as u64 == size, "wheel ZIP 真实字节长度不符");
        ensure!(
            members.insert(name, Member { bytes, mode }).is_none(),
            "wheel ZIP 重复成员"
        );
    }
    let record_path = format!("{dist}/RECORD");
    let records = parse_records(
        &members
            .get(&record_path)
            .context("wheel 缺原始RECORD")?
            .bytes,
        &record_path,
    )?;
    ensure!(
        records.len() == members.len(),
        "wheel 原始RECORD 未覆盖实际档案"
    );
    for (path, member) in &members {
        let row = records.get(path).context("wheel 原始RECORD 缺实际成员")?;
        if *path != record_path {
            row.verify(path, &member.bytes)?;
        }
    }
    let (metadata_name, version, tags, licenses) = metadata(filename, dist, &members)?;
    Ok(Archive {
        members,
        records,
        record_path,
        licenses,
        metadata_name,
        version,
        tags,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn license_paths(version: &str, declared: &[&str], files: &[&str]) -> Result<Vec<String>> {
        let dist = "proof-1.dist-info";
        let mut metadata_text = format!("Metadata-Version: {version}\nName: proof\nVersion: 1\n");
        for path in declared {
            metadata_text.push_str(&format!("License-File: {path}\n"));
        }
        let mut members = BTreeMap::new();
        let mut add = |path: &str, bytes: Vec<u8>| {
            members.insert(
                format!("{dist}/{path}"),
                Member {
                    bytes,
                    mode: Some(0o100644),
                },
            );
        };
        add("METADATA", metadata_text.into_bytes());
        add(
            "WHEEL",
            b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n".to_vec(),
        );
        for file in files {
            add(file, b"actual text notice".to_vec());
        }
        Ok(metadata("proof-1-py3-none-any.whl", dist, &members)?.3)
    }

    #[test]
    fn legacy_layout_resolves_actual_unique_distinct_files_only() {
        assert_eq!(
            license_paths(
                "2.1",
                &["LICENSE", "legal/COPYING"],
                &["LICENSE", "COPYING"]
            )
            .unwrap(),
            vec!["proof-1.dist-info/COPYING", "proof-1.dist-info/LICENSE"]
        );
        assert!(license_paths("2.2", &["a/LICENSE", "b/LICENSE"], &["LICENSE"]).is_err());
        assert!(license_paths("2.2", &["a/LICENSE"], &["LICENSE", "licenses/a/LICENSE"]).is_err());
        assert!(license_paths("2.4", &["a/LICENSE"], &["LICENSE"]).is_err());
        assert_eq!(
            license_paths("2.4", &["a/LICENSE"], &["licenses/a/LICENSE"]).unwrap(),
            vec!["proof-1.dist-info/licenses/a/LICENSE"]
        );
    }
}
