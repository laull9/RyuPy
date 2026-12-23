//! 显式单轮(schema1)或多轮(schema2)锁来源的验证与合并；不读环境，不写快照。
use super::{absolute, archive, ordinary_name, read_snapshot};
use crate::distribution_metadata::trusted;
use anyhow::{Context, Result, ensure};
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet},
    path::{Path, PathBuf},
};

const MAX_WHEELS: usize = 8;
const MAX_COMPRESSED: usize = 64 * 1024 * 1024;
const MAX_ANCHORS: usize = 256;
const MAX_RESOURCES: usize = 1024;

#[derive(Deserialize)]
#[serde(untagged)]
enum Lock {
    Single(Single),
    Multiple(Multiple),
    WithMetadata(WithMetadata),
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Single {
    schema_version: u32,
    wheel: PathBuf,
    sha256: String,
    packages: Vec<Package>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Multiple {
    schema_version: u32,
    wheels: Vec<Wheel>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Wheel {
    wheel: PathBuf,
    sha256: String,
    packages: Vec<Package>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct WithMetadata {
    schema_version: u32,
    wheels: Vec<MetadataWheel>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct MetadataWheel {
    wheel: PathBuf,
    sha256: String,
    top_level: String,
    packages: Vec<Package>,
    #[serde(default)]
    metadata: Option<Metadata>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Metadata {
    entry_point_groups: Vec<String>,
}

struct Declared {
    wheel: PathBuf,
    sha256: String,
    top_level: Option<String>,
    packages: Vec<Package>,
    metadata: Option<Metadata>,
}
impl From<Wheel> for Declared {
    fn from(wheel: Wheel) -> Self {
        Self {
            wheel: wheel.wheel,
            sha256: wheel.sha256,
            top_level: None,
            packages: wheel.packages,
            metadata: None,
        }
    }
}
impl From<MetadataWheel> for Declared {
    fn from(wheel: MetadataWheel) -> Self {
        Self {
            wheel: wheel.wheel,
            sha256: wheel.sha256,
            top_level: Some(wheel.top_level),
            packages: wheel.packages,
            metadata: wheel.metadata,
        }
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Package {
    anchor: String,
    roots: Vec<String>,
}

pub(super) struct VerifiedInputs {
    schema: u32,
    // 只为实际已验证的普通顶级包签发来源权限，资源路径仍由ResourcePlan复核。
    proofs: BTreeMap<String, String>,
    pub(super) bytes: BTreeMap<String, Vec<u8>>,
    pub(super) selections: Vec<(String, Vec<String>)>,
    pub(super) metadata_payload: Option<String>,
    pub(super) metadata_modules: BTreeSet<String>,
    metadata_groups: BTreeMap<String, Vec<String>>,
    compressed: usize,
    decoded: u64,
    entries: u64,
}

#[derive(Default)]
struct ResourceBudget {
    count: usize,
    bytes: u64,
    roots: BTreeSet<String>,
    anchors: BTreeSet<String>,
}

pub(super) fn verify(lock_path: &Path) -> Result<VerifiedInputs> {
    let lock_path = absolute(lock_path)?;
    let parsed: Lock = serde_json::from_slice(&read_snapshot(&lock_path, 1024 * 1024)?)?;
    let (schema, wheels) = match parsed {
        Lock::Single(v) => {
            ensure!(v.schema_version == 1, "单 wheel 锁版本必须为1");
            (
                1,
                vec![Declared::from(Wheel {
                    wheel: v.wheel,
                    sha256: v.sha256,
                    packages: v.packages,
                })],
            )
        }
        Lock::Multiple(v) => {
            ensure!(v.schema_version == 2, "多 wheel 锁版本必须为2");
            (2, v.wheels.into_iter().map(Declared::from).collect())
        }
        Lock::WithMetadata(v) => {
            ensure!(v.schema_version == 3, "显式元数据 wheel 锁版本必须为3");
            (3, v.wheels.into_iter().map(Declared::from).collect())
        }
    };
    ensure!(
        (1..=MAX_WHEELS).contains(&wheels.len()),
        "锁定 wheel 数量超限"
    );
    let mut result = VerifiedInputs {
        schema,
        proofs: BTreeMap::new(),
        bytes: BTreeMap::new(),
        selections: Vec::new(),
        metadata_payload: None,
        metadata_modules: BTreeSet::new(),
        metadata_groups: BTreeMap::new(),
        compressed: 0,
        decoded: 0,
        entries: 0,
    };
    let mut budget = ResourceBudget::default();
    let mut metadata = trusted::Builder::default();
    let mut paths = BTreeSet::new();
    let mut hashes = BTreeSet::new();
    for wheel in wheels {
        ensure!(
            wheel.packages.len() <= MAX_ANCHORS
                && (!wheel.packages.is_empty() || wheel.metadata.is_some())
                && wheel.sha256.len() == 64
                && wheel
                    .sha256
                    .bytes()
                    .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f')),
            "wheel lock 版本/摘要/声明数不符"
        );
        let top = if let Some(top) = wheel.top_level {
            top
        } else {
            wheel
                .packages
                .first()
                .context("缺首个包")?
                .anchor
                .split('.')
                .next()
                .context("缺首个包")?
                .to_owned()
        };
        ensure!(
            ordinary_name(&top)
                && !top.contains('.')
                && !result
                    .proofs
                    .keys()
                    .any(|key| key.eq_ignore_ascii_case(&top)),
            "wheel 顶级包根重复或大小写碰撞"
        );
        let path = if wheel.wheel.is_absolute() {
            wheel.wheel
        } else {
            lock_path
                .parent()
                .context("wheel lock 缺父级")?
                .join(wheel.wheel)
        };
        let path = absolute(&path)?;
        ensure!(
            path.extension().is_some_and(|x| x == "whl")
                && paths.insert(path.clone())
                && hashes.insert(wheel.sha256.clone()),
            "必须显式选择唯一 .whl 与唯一摘要"
        );
        // 读取或解压之前扣剩余额；拒绝不能先把额外轮全部放入内存再计数。
        let raw = read_snapshot(
            &path,
            archive::ARCHIVE_MAX.min(MAX_COMPRESSED - result.compressed),
        )?;
        result.compressed += raw.len();
        let all = archive::inspect(
            &raw,
            &wheel.sha256,
            archive::TOTAL_MAX - result.decoded,
            archive::COUNT_MAX - result.entries,
        )?;
        result.decoded += all.values().map(|bytes| bytes.len() as u64).sum::<u64>();
        result.entries += all.len() as u64;
        if schema == 3 {
            let record = all
                .keys()
                .find(|n| n.ends_with(".dist-info/RECORD") && n.matches('/').count() == 1)
                .context("缺分发根")?;
            let prefix = format!("{}/", record.split('/').next().context("缺分发根")?);
            let grant = wheel.metadata.map(|metadata| metadata.entry_point_groups);
            let targets = metadata.add(&top, &prefix, &all, grant.clone())?;
            if let Some(groups) = grant {
                result.metadata_modules.insert(top.clone());
                result.metadata_modules.extend(targets);
                ensure!(
                    result.metadata_modules.len() <= 256,
                    "可信 wheel 聚合元数据硬模块数超限"
                );
                result.metadata_groups.insert(top.clone(), groups);
            }
        }
        merge_wheel(&mut result, &mut budget, &top, all, wheel.packages)?;
        ensure!(
            result.proofs.insert(top, wheel.sha256).is_none(),
            "重复 wheel 来源"
        );
    }
    if schema == 3 {
        result.metadata_payload = Some(metadata.finish()?);
    }
    Ok(result)
}

fn merge_wheel(
    result: &mut VerifiedInputs,
    budget: &mut ResourceBudget,
    top: &str,
    all: BTreeMap<String, Vec<u8>>,
    packages: Vec<Package>,
) -> Result<()> {
    let top_prefix = format!("{top}/");
    ensure!(
        all.contains_key(&format!("{top_prefix}__init__.py")),
        "仅支持普通硬顶级包"
    );
    let record = all
        .keys()
        .find(|n| n.ends_with(".dist-info/RECORD") && n.matches('/').count() == 1)
        .context("缺分发根")?;
    let meta_prefix = format!("{}/", record.split('/').next().context("缺分发根")?);
    ensure!(
        all.keys()
            .all(|n| n.starts_with(&top_prefix) || n.starts_with(&meta_prefix)),
        "仅支持单独顶级包，不接受其它 wheel 安装根"
    );
    // 只移动一次已审核的源/资源字节至聚合计划；未授权内容不落地。
    let mut selected_paths: BTreeSet<String> = all
        .keys()
        .filter(|p| p.starts_with(&top_prefix) && p.ends_with(".py"))
        .cloned()
        .collect();
    for package in packages {
        let anchor = package.anchor;
        ensure!(
            ordinary_name(&anchor)
                && anchor.split('.').next() == Some(top)
                && budget.anchors.insert(anchor.clone())
                && budget.anchors.len() <= MAX_ANCHORS,
            "wheel anchor 无效/重复/超限"
        );
        let prefix = format!("{}/", anchor.replace('.', "/"));
        ensure!(
            selected_paths.contains(&format!("{prefix}__init__.py"))
                && !package.roots.is_empty()
                && package.roots.len() <= MAX_ANCHORS,
            "wheel anchor 或资源根无效"
        );
        let mut selected = Vec::<String>::new();
        for requested in package.roots {
            if requested != "." {
                crate::resources::validate_layout_artifact_path(&requested)?;
            }
            let subroot = if requested == "." {
                prefix.clone()
            } else {
                format!("{prefix}{requested}/")
            };
            ensure!(
                !budget
                    .roots
                    .iter()
                    .any(|r| r.starts_with(&subroot) || subroot.starts_with(r))
                    && budget.roots.insert(subroot.clone()),
                "wheel 资源根重叠/重复"
            );
            let prior = selected.len();
            for (p, b) in all.iter().filter(|(p, _)| p.starts_with(&subroot)) {
                let lower = p.to_ascii_lowercase();
                if lower.ends_with(".py") || lower.ends_with(".pyi") {
                    continue;
                }
                let rel = p.strip_prefix(&prefix).context("资源不在 anchor 下")?;
                crate::resources::validate_layout_artifact_path(rel)?;
                ensure!(selected_paths.insert(p.clone()), "资源与已有数据/源码冲突");
                selected.push(rel.to_owned());
                budget.count += 1;
                budget.bytes = budget
                    .bytes
                    .checked_add(b.len() as u64)
                    .context("资源总量溢出")?;
                ensure!(
                    budget.count <= MAX_RESOURCES
                        && budget.bytes <= archive::TOTAL_MAX
                        && b.len() <= 16 * 1024 * 1024,
                    "资源限额（聚合）"
                );
            }
            ensure!(selected.len() > prior, "明示 wheel 资源根无有效数据");
        }
        selected.sort();
        result.selections.push((anchor, selected));
    }
    for (path, bytes) in all {
        if selected_paths.contains(&path) {
            ensure!(
                result.bytes.insert(path, bytes).is_none(),
                "跨 wheel 目标路径重复"
            );
        }
    }
    Ok(())
}

impl VerifiedInputs {
    pub(super) fn owns(&self, name: &str) -> Result<bool> {
        let top = name.split('.').next().context("模块缺顶级名称")?;
        if self.proofs.contains_key(top) {
            return Ok(true);
        }
        // schema1仍保持既有精确名选择；多分发声明不允许同名大小写别名加入真实源图。
        if self.schema >= 2 {
            ensure!(
                !self.proofs.keys().any(|key| key.eq_ignore_ascii_case(top)),
                "多 wheel 源码顶级包大小写遮蔽"
            );
        }
        Ok(false)
    }

    pub(super) fn report(&self) -> Result<Value> {
        if self.schema == 1 {
            let (top, hash) = self.proofs.first_key_value().context("缺 wheel 来源")?;
            return Ok(
                json!({"schema_version":1,"wheel_sha256":hash,"top_level":top,
                "resource_anchors":self.selections,"source_authority":"locked_archive_bytes","format":"strict-pure-wheel-zip32"}),
            );
        }
        let wheels: Vec<_> = self
            .proofs
            .iter()
            .map(|(top, hash)| {
                let anchors: Vec<_> = self
                    .selections
                    .iter()
                    .filter(|(anchor, _)| anchor.split('.').next() == Some(top.as_str()))
                    .collect();
                let mut row =
                    json!({"wheel_sha256":hash,"top_level":top,"resource_anchors":anchors});
                if self.schema == 3 {
                    row["metadata_entry_point_groups"] = json!(self.metadata_groups.get(top));
                    row["metadata_hard_modules"] = json!(
                        self.metadata_modules
                            .iter()
                            .filter(|name| name.split('.').next() == Some(top.as_str()))
                            .collect::<Vec<_>>()
                    );
                }
                row
            })
            .collect();
        Ok(
            json!({"schema_version":self.schema,"wheels":wheels,"resource_anchors":self.selections,
            "source_authority":"locked_archive_bytes","format":"strict-pure-wheel-zip32",
            "compressed_bytes":self.compressed,"decoded_bytes":self.decoded,"entries":self.entries}),
        )
    }

    #[cfg(test)]
    pub(super) fn test_fixture(bytes: BTreeMap<String, Vec<u8>>) -> Self {
        Self {
            schema: 2,
            proofs: BTreeMap::from([
                ("pkg".to_owned(), "0".repeat(64)),
                ("other_pkg".to_owned(), "1".repeat(64)),
            ]),
            bytes,
            selections: vec![],
            metadata_payload: None,
            metadata_modules: BTreeSet::new(),
            metadata_groups: BTreeMap::new(),
            compressed: 0,
            decoded: 0,
            entries: 0,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lock_versions_do_not_merge_ambiguous_or_duplicate_fields() {
        assert!(matches!(
            serde_json::from_str::<Lock>(
                r#"{"schema_version":1,"wheel":"a.whl","sha256":"x","packages":[]}"#
            )
            .unwrap(),
            Lock::Single(_)
        ));
        assert!(matches!(
            serde_json::from_str::<Lock>(
                r#"{"schema_version":2,"wheels":[{"wheel":"b.whl","sha256":"x","packages":[]}]}"#
            )
            .unwrap(),
            Lock::Multiple(_)
        ));
        assert!(matches!(
            serde_json::from_str::<Lock>(
                r#"{"schema_version":3,"wheels":[{"wheel":"c.whl","sha256":"x","top_level":"demo","packages":[],"metadata":{"entry_point_groups":[]}}]}"#
            ).unwrap(),
            Lock::WithMetadata(_)
        ));
        assert!(serde_json::from_str::<Lock>(r#"{"schema_version":2,"schema_version":1,"wheel":"a.whl","sha256":"x","packages":[]}"#).is_err());
        assert!(
            serde_json::from_str::<Lock>(
                r#"{"schema_version":2,"wheel":"a.whl","sha256":"x","packages":[],"wheels":[]}"#
            )
            .is_err()
        );
        assert!(serde_json::from_str::<Lock>(r#"{"schema_version":2,"wheels":[{"wheel":"a.whl","wheel":"b.whl","sha256":"x","packages":[]}]}"#).is_err());
    }
}
