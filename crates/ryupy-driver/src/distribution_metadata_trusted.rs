//! 用户显式锁定的纯 wheel 分发元数据；仅读已完成 archive/RECORD 验证的内存字节。
//! 完整保留元数据字节，只授予选中组的加载能力，不向宿主环境扩张查找。
use super::{Distribution, files, normalize};
use anyhow::{Context, Result, ensure};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};

#[derive(Serialize)]
struct AuthorizedDistribution {
    #[serde(flatten)]
    base: Distribution,
    entry_point_groups: Vec<String>,
}
#[derive(Serialize)]
struct Snapshot {
    schema_version: u32,
    mode: &'static str,
    roots: Vec<String>,
    distributions: Vec<AuthorizedDistribution>,
}

#[derive(Default)]
pub(crate) struct Builder {
    entries: Vec<AuthorizedDistribution>,
    seen: BTreeSet<String>,
    budget: files::Budget,
}

fn group_name(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 128
        && value
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'.' | b'-'))
}

/// 身份字段只接受无折行的普通头；目录快照的旧读法不改变。
fn identity_header(text: &str, field: &str) -> Result<String> {
    let mut value = None;
    let mut matching = false;
    for line in text.lines().take_while(|line| !line.is_empty()) {
        ensure!(!line.contains(['\0', '\r']), "可信 wheel 分发身份头无效");
        if line.starts_with([' ', '\t']) {
            ensure!(!matching, "可信 wheel 分发身份字段不能折行");
            continue;
        }
        let (name, raw) = line
            .split_once(':')
            .context("可信 wheel 分发身份头格式无效")?;
        matching = name.eq_ignore_ascii_case(field);
        if matching {
            let raw = raw.trim_matches([' ', '\t']);
            ensure!(
                value.is_none() && !raw.is_empty(),
                "可信 wheel 分发身份字段缺失或歧义"
            );
            value = Some(raw.to_owned());
        }
    }
    value.context("可信 wheel 分发身份字段缺失")
}

/// 第一切只接受同一已授权 wheel 的唯一普通源码目标；不借其他分发或宿主补齐。
fn target(value: &str, top: &str, all: &BTreeMap<String, Vec<u8>>) -> Result<String> {
    let (name, attribute) = value
        .split_once(':')
        .map_or((value.trim(), None), |(name, attr)| {
            (name.trim(), Some(attr.trim()))
        });
    ensure!(
        crate::module_hints::valid_name(name)
            && attribute.is_none_or(crate::module_hints::valid_name)
            && name.split('.').next() == Some(top),
        "可信 wheel 选中入口目标语法/来源无效"
    );
    let rel = name.replace('.', "/");
    ensure!(
        all.contains_key(&format!("{rel}.py")) != all.contains_key(&format!("{rel}/__init__.py")),
        "可信 wheel 选中入口目标缺失或存在歧义：{name}"
    );
    let components: Vec<_> = name.split('.').collect();
    for i in 1..components.len() {
        let prefix = components[..i].join("/");
        ensure!(
            all.contains_key(&format!("{prefix}/__init__.py"))
                && !all.contains_key(&format!("{prefix}.py")),
            "可信 wheel 入口目标的父包缺失或存在歧义"
        );
    }
    Ok(name.to_owned())
}

/// 仅把选中组的全部目标加入硬源码图；完整原始 entry_points.txt 仍交给运行时。
fn selected_targets(
    bytes: Option<&[u8]>,
    wanted: &[String],
    top: &str,
    all: &BTreeMap<String, Vec<u8>>,
) -> Result<Vec<String>> {
    ensure!(wanted.len() <= 64, "可信 wheel 入口组数量超限");
    let requested: BTreeSet<_> = wanted.iter().map(String::as_str).collect();
    ensure!(
        requested.len() == wanted.len() && wanted.iter().all(|group| group_name(group)),
        "可信 wheel 入口组重复或无效"
    );
    let text = std::str::from_utf8(bytes.unwrap_or_default()).context("入口元数据不是UTF-8")?;
    // 此规范子集保证driver与既有运行时INI解析在选组/空白上的完全一致。
    ensure!(
        text.is_ascii()
            && text
                .bytes()
                .all(|b| (32..127).contains(&b) || matches!(b, b'\t' | b'\r' | b'\n')),
        "可信 wheel 入口元数据超出ASCII首切"
    );
    let mut group = None;
    let mut groups = BTreeSet::new();
    let mut names = BTreeSet::new();
    let mut found = BTreeSet::new();
    let mut targets = BTreeSet::new();
    for raw in text.split('\n') {
        let line = raw.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        if let Some(value) = line.strip_prefix('[').and_then(|v| v.strip_suffix(']')) {
            ensure!(
                group_name(value) && groups.insert(value),
                "可信 wheel 入口组格式无效/重复"
            );
            group = Some(value);
            continue;
        }
        let group = group.context("可信 wheel 入口缺少组")?;
        let (name, value) = line.split_once('=').context("可信 wheel 入口格式无效")?;
        let name = name.trim();
        ensure!(
            !name.is_empty() && names.insert((group, name)),
            "可信 wheel 入口名称空或重复"
        );
        if requested.contains(group) {
            found.insert(group);
            targets.insert(target(value, top, all)?);
            ensure!(targets.len() <= 256, "可信 wheel 入口目标数量超限");
        }
    }
    ensure!(requested == found, "可信 wheel 选中入口组不存在或为空");
    Ok(targets.into_iter().collect())
}

impl Builder {
    /// all 必须来自同一次已验 archive/完整 RECORD 的唯一顶级包及分发根。
    pub(crate) fn add(
        &mut self,
        top: &str,
        meta_prefix: &str,
        all: &BTreeMap<String, Vec<u8>>,
        grant: Option<Vec<String>>,
    ) -> Result<Vec<String>> {
        let path = meta_prefix
            .strip_suffix('/')
            .context("可信 wheel 分发根无效")?;
        let stem = path
            .strip_suffix(".dist-info")
            .context("可信 wheel 分发根不是dist-info")?;
        let (prefix, version) = stem.split_once('-').context("可信 wheel 分发根缺版本")?;
        let metadata = all
            .get(&format!("{meta_prefix}METADATA"))
            .context("可信 wheel 缺少METADATA")?;
        ensure!(
            metadata.len() <= 1024 * 1024,
            "可信 wheel 身份元数据超过1MiB"
        );
        let metadata = std::str::from_utf8(metadata)?;
        let metadata_name = identity_header(metadata, "Name")?;
        let metadata_version = identity_header(metadata, "Version")?;
        let key = normalize(&metadata_name);
        ensure!(
            !prefix.is_empty()
                && metadata_name
                    .bytes()
                    .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'.' | b'-'))
                && metadata_name
                    .as_bytes()
                    .first()
                    .is_some_and(u8::is_ascii_alphanumeric)
                && metadata_name
                    .as_bytes()
                    .last()
                    .is_some_and(u8::is_ascii_alphanumeric)
                && !version.is_empty()
                && metadata_version == version
                && normalize(prefix) == key,
            "可信 wheel 分发根与METADATA身份不一致"
        );
        ensure!(self.seen.insert(key.clone()), "可信 wheel 分发身份重复");
        let Some(groups) = grant else {
            return Ok(Vec::new());
        };
        let mut directories = BTreeSet::new();
        let mut records = Vec::new();
        for (name, bytes) in all.iter().filter(|(name, _)| name.starts_with(meta_prefix)) {
            let rel = name
                .strip_prefix(meta_prefix)
                .context("可信 wheel 分发文件越根")?;
            let parts: Vec<_> = rel.split('/').collect();
            ensure!(parts.len() <= 17, "可信 wheel 分发文件目录深度超限");
            for i in 1..parts.len() {
                directories.insert(parts[..i].join("/"));
                ensure!(directories.len() <= 2048, "可信 wheel 分发子目录超限");
            }
            records.push(files::record_bytes(rel, bytes, &mut self.budget)?);
        }
        // 先完整扣除既有元数据上限，再分析入口文本，避免被超大单项放大临时解析内存。
        let targets = selected_targets(
            all.get(&format!("{meta_prefix}entry_points.txt"))
                .map(Vec::as_slice),
            &groups,
            top,
            all,
        )?;
        let root = format!("wheel-{top}");
        self.entries.push(AuthorizedDistribution {
            base: Distribution {
                root,
                path: path.to_owned(),
                kind: "dist-info",
                metadata_name,
                metadata_version,
                discovery_key: key,
                shadowed: false,
                directories: directories.into_iter().collect(),
                files: records,
            },
            entry_point_groups: groups,
        });
        Ok(targets)
    }

    pub(crate) fn finish(self) -> Result<String> {
        ensure!(
            !self.entries.is_empty(),
            "schema3 必须显式声明至少一个 wheel 的分发元数据"
        );
        let roots = self
            .entries
            .iter()
            .map(|dist| dist.base.root.clone())
            .collect();
        let payload = serde_json::to_string(&Snapshot {
            schema_version: 2,
            mode: "closed_snapshot",
            roots,
            distributions: self.entries,
        })?;
        ensure!(payload.len() <= 4 * 1024 * 1024, "分发静态载荷超过4MiB");
        Ok(payload)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn identity_rejects_folded_or_duplicate_headers() {
        assert_eq!(
            identity_header(
                "Metadata-Version: 2.1\nName: Demo\nVersion: 1.0\n\nbody",
                "Name"
            )
            .unwrap(),
            "Demo"
        );
        assert!(identity_header("Name: Demo\n extra\n\n", "Name").is_err());
        assert!(identity_header("Name: Demo\nname: Other\n\n", "Name").is_err());
    }

    #[test]
    fn selected_groups_bind_exact_source_not_metadata_discovery() {
        let mut files = BTreeMap::from([
            ("generic/__init__.py".into(), vec![]),
            ("generic/plugin.py".into(), vec![]),
            ("generic/sub/__init__.py".into(), vec![]),
            ("generic/sub/other.py".into(), vec![]),
        ]);
        let text = b"[picked]\na = generic.plugin:go\nb = generic.sub.other:Box.run\n[other]\nx = missing.target:call\n";
        assert_eq!(
            selected_targets(Some(text), &["picked".into()], "generic", &files).unwrap(),
            ["generic.plugin", "generic.sub.other"]
        );
        assert!(selected_targets(Some(text), &["other".into()], "generic", &files).is_err());
        assert!(selected_targets(Some(text), &["absent".into()], "generic", &files).is_err());
        assert!(selected_targets(None, &["picked".into()], "generic", &files).is_err());
        assert!(
            selected_targets(
                Some(text),
                &["picked".into(), "picked".into()],
                "generic",
                &files
            )
            .is_err()
        );
        files.insert("generic/plugin/__init__.py".into(), vec![]);
        assert!(selected_targets(Some(text), &["picked".into()], "generic", &files).is_err());
    }
}
