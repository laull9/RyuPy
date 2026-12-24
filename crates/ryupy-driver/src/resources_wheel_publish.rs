//! 同次 owned publish 的资源 sidecar 与独立实物封印；主清单仍为旧 schema2。
use super::*;
use crate::manifest_files::FileDigest;
use crate::resources::{ModuleLocationRecord, ResourceRecord};
use serde::Serialize;
use serde_json::{Value, json};
use std::io::Write;

const INVENTORY_PREFIX: &str = "wheel-inventory/v1/";
const MANIFEST_LIMIT: u64 = 32 * 1024 * 1024;

#[derive(Clone, Debug, Serialize)]
struct Published {
    relative_path: String,
    record_path: String,
    size: u64,
    sha256: String,
    role: &'static str,
    consumer_module_ids: Vec<u32>,
}
impl Published {
    fn physical(&self) -> String {
        crate::application_layout::physical_path(&self.relative_path, "")
    }
    fn artifact_role(&self) -> &'static str {
        if self.role == "byte_data" {
            "declared_resource"
        } else {
            "unclassified_sidecar"
        }
    }
    fn check(&self, path: &Path) -> Result<()> {
        let (_, evidence) = read_plain(path, self.size)?;
        ensure!(
            evidence.size == self.size
                && evidence.digest == self.sha256
                && evidence.mode & 0o7111 == 0,
            "wheel 冻结/发布文件摘要、大小或权限不符：{}",
            self.relative_path
        );
        Ok(())
    }
}

#[derive(Clone, Debug, Serialize)]
struct SourceReceipt {
    module_id: u32,
    module_name: String,
    logical_source: String,
    record_path: String,
    compiled_sha256: String,
}
#[derive(Clone, Debug)]
pub(crate) struct WheelSeal {
    products: Vec<Published>,
    sources: Vec<SourceReceipt>,
}

struct Aux {
    item: Published,
    frozen: PathBuf,
}
pub(crate) struct WheelStaged {
    seal: WheelSeal,
    auxiliary: Vec<Aux>,
}

fn freeze_aux(stage: &Path, index: usize, item: Published, bytes: &[u8]) -> Result<Aux> {
    ensure!(
        item.size == bytes.len() as u64 && item.sha256 == sha(bytes),
        "wheel sidecar 来源字节不符"
    );
    let frozen = stage.join(format!("wheel-{index}"));
    let mut file = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&frozen)?;
    file.write_all(bytes)?;
    file.sync_all()?;
    drop(file);
    item.check(&frozen)?;
    Ok(Aux { item, frozen })
}

impl WheelProof {
    pub(in crate::resources) fn stage_aux(
        &self,
        stage: &Path,
        records: &[ResourceRecord],
        locations: &[ModuleLocationRecord],
    ) -> Result<WheelStaged> {
        ensure!(
            records.len() == self.data.len() && locations.len() == self.sources.len(),
            "wheel 已冻结资源/来源集合不符"
        );
        let mut sources = Vec::new();
        for source in self.sources.values() {
            let location = locations
                .iter()
                .find(|loc| loc.module_id == source.module_id)
                .context("wheel 缺实际源锚点")?;
            ensure!(
                location.module_name == source.module_name
                    && location.kind == "executable_relative"
                    && location.relative_file
                        == format!("{}{}", super::super::PREFIX, source.logical_source),
                "wheel 实际锚点身份不符"
            );
            sources.push(SourceReceipt {
                module_id: source.module_id,
                module_name: source.module_name.clone(),
                logical_source: source.logical_source.clone(),
                record_path: source.record_path.clone(),
                compiled_sha256: source.evidence.digest.clone(),
            });
        }
        let mut products = Vec::new();
        for record in records {
            let actual = self
                .data
                .get(&record.relative_path)
                .context("wheel 未证明资源记录")?;
            ensure!(
                record.size == actual.evidence.size
                    && record.sha256 == actual.evidence.digest
                    && record.consumer_module_ids == [actual.module_id],
                "wheel 已冻结资源实际摘要/owner不符"
            );
            products.push(Published {
                relative_path: record.relative_path.clone(),
                record_path: actual.record_path.clone(),
                size: record.size,
                sha256: record.sha256.clone(),
                role: "byte_data",
                consumer_module_ids: record.consumer_module_ids.clone(),
            });
        }
        let mut auxiliary = Vec::new();
        for notice in &self.notices {
            let bytes = notice.evidence.recheck()?;
            let item = Published {
                relative_path: notice.target.clone(),
                record_path: notice.record_path.clone(),
                size: notice.evidence.size,
                sha256: notice.evidence.digest.clone(),
                role: notice.role,
                consumer_module_ids: Vec::new(),
            };
            auxiliary.push(freeze_aux(stage, auxiliary.len(), item.clone(), &bytes)?);
            products.push(item);
        }
        // 记录最终canonical路径，从不泄露宿主绝对路径。主清单仍用旧角色。
        let mut receipt_rows = products.clone();
        for row in &mut receipt_rows {
            row.relative_path = row.physical();
        }
        let receipt = json!({
            "schema_version": 1,
            "kind": "ryupy-wheel-byte-data",
            "archive": {"filename":self.archive_name,"sha256":self.archive_sha,
                "record_sha256":self.archive_record_sha,"record_rows":self.archive_rows},
            "installation": {"search_root_index":self.root_index - 1,"dist_info":self.dist_info,
                "record_sha256":self.installed_record_sha,"record_rows":self.installed_rows},
            "distribution": {"name":self.name,"version":self.version,"tags":self.tags},
            "sources": sources,
            "files": receipt_rows,
            "scope":{"exact_selected_byte_data":true,"dynamic_dependency_closure_complete":false,"code_or_native_authority":false}
        });
        let mut bytes = serde_json::to_vec_pretty(&receipt)?;
        bytes.push(b'\n');
        ensure!(bytes.len() as u64 <= META_LIMIT, "wheel receipt 超限");
        let item = Published {
            relative_path: format!("{INVENTORY_PREFIX}{}/receipt.json", self.dist_info),
            record_path: String::new(),
            size: bytes.len() as u64,
            sha256: sha(&bytes),
            role: "wheel_receipt",
            consumer_module_ids: Vec::new(),
        };
        auxiliary.push(freeze_aux(stage, auxiliary.len(), item.clone(), &bytes)?);
        products.push(item);
        Ok(WheelStaged {
            seal: WheelSeal { products, sources },
            auxiliary,
        })
    }
}

impl WheelStaged {
    pub(in crate::resources) fn insert_targets(&self, targets: &mut paths::Targets) -> Result<()> {
        for aux in &self.auxiliary {
            targets.insert(&aux.item.relative_path, paths::Kind::Published)?;
        }
        Ok(())
    }
    pub(in crate::resources) fn publish(&self, root: &Path) -> Result<()> {
        for item in self
            .seal
            .products
            .iter()
            .filter(|row| row.role == "byte_data")
        {
            item.check(&root.join(&item.relative_path))?;
        }
        for aux in &self.auxiliary {
            aux.item.check(&aux.frozen)?;
            let (bytes, _) = read_plain(&aux.frozen, aux.item.size)?;
            let destination = root.join(&aux.item.relative_path);
            let parent = destination.parent().context("wheel sidecar 目标无父目录")?;
            let mut current = root.to_owned();
            for part in parent.strip_prefix(root)?.components() {
                current.push(part);
                if current.try_exists()? {
                    ensure!(
                        crate::manifest_files::plain_metadata(&current)?.is_dir(),
                        "wheel sidecar 祖先不是普通目录"
                    );
                } else {
                    std::fs::create_dir(&current)?;
                }
            }
            let mut file = std::fs::OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&destination)?;
            file.write_all(&bytes)?;
            file.sync_all()?;
            drop(file);
            aux.item.check(&destination)?;
        }
        Ok(())
    }
    pub(in crate::resources) fn mark_artifacts(&self, artifacts: &mut [FileDigest]) -> Result<()> {
        for item in &self.seal.products {
            let actual = artifacts
                .iter_mut()
                .find(|a| a.relative_path == item.relative_path)
                .context("wheel 主清单缺已冻结发布项")?;
            ensure!(
                actual.size == item.size && actual.role == item.artifact_role(),
                "wheel 主清单发布角色/大小不一致"
            );
            actual.sha256 = item.sha256.clone();
        }
        Ok(())
    }
    pub(in crate::resources) fn seal(&self) -> WheelSeal {
        self.seal.clone()
    }
}

impl WheelSeal {
    pub(crate) fn verify(&self, root: &Path) -> Result<()> {
        let manifest_path = root
            .join("internal")
            .join(crate::manifest_files::MANIFEST_NAME);
        let (bytes, _) = read_plain(&manifest_path, MANIFEST_LIMIT)?;
        let manifest: Value = serde_json::from_slice(&bytes)?;
        ensure!(
            manifest["schema_version"] == 2
                && manifest["kind"] == "ryupy-native-aot-artifact"
                && manifest["scope"]["declared_resources_complete"] == true
                && manifest["scope"]["dynamic_dependency_closure_complete"] == false
                && manifest["scope"]["native_retention_proven"] == false,
            "wheel 主清单不符旧schema2隔离合同"
        );
        let artifacts = manifest["artifacts"]
            .as_array()
            .context("wheel 主清单缺artifacts")?;
        let resources = manifest["resources"]
            .as_array()
            .context("wheel 主清单缺resources")?;
        let sources = manifest["sources"]
            .as_array()
            .context("wheel 主清单缺sources")?;
        let modules = manifest["modules"]
            .as_array()
            .context("wheel 主清单缺modules")?;
        let locations = manifest["module_locations"]
            .as_array()
            .context("wheel 主清单缺module_locations")?;
        ensure!(
            resources.len()
                == self
                    .products
                    .iter()
                    .filter(|item| item.role == "byte_data")
                    .count()
                && locations.len() == self.sources.len(),
            "wheel 主清单数据或源锚点集合不符"
        );
        let expected_sidecars = self
            .products
            .iter()
            .filter(|p| p.role != "byte_data")
            .map(Published::physical)
            .collect::<BTreeSet<_>>();
        let observed_sidecars = artifacts
            .iter()
            .filter_map(|row| row["relative_path"].as_str())
            .filter(|path| path.starts_with("internal/wheel-inventory/"))
            .map(str::to_owned)
            .collect::<BTreeSet<_>>();
        ensure!(
            expected_sidecars == observed_sidecars,
            "wheel sidecar 清单集合不符"
        );
        for item in &self.products {
            let physical = item.physical();
            let mut rows = artifacts
                .iter()
                .filter(|row| row["relative_path"] == physical);
            let row = rows.next().context("wheel 主清单实际发布项缺失")?;
            ensure!(
                rows.next().is_none()
                    && row["size"] == item.size
                    && row["sha256"] == item.sha256
                    && row["role"] == item.artifact_role(),
                "wheel 主清单实际发布项不符"
            );
            item.check(&root.join(&physical))?;
            if item.role == "byte_data" {
                let mut rows = resources
                    .iter()
                    .filter(|row| row["relative_path"] == physical);
                let row = rows.next().context("wheel 主清单缺数据项")?;
                ensure!(
                    rows.next().is_none()
                        && row["size"] == item.size
                        && row["sha256"] == item.sha256
                        && row["consumer_module_ids"] == json!(item.consumer_module_ids),
                    "wheel 资源清单数据/owner不符"
                );
            }
        }
        for source in &self.sources {
            let actual = sources
                .iter()
                .find(|row| row["module_id"] == source.module_id)
                .context("wheel 实际已发射源ID缺失")?;
            let module = modules
                .iter()
                .find(|row| row["id"] == source.module_id)
                .context("wheel 实际已发射模块ID缺失")?;
            let location = locations
                .iter()
                .find(|row| row["module_id"] == source.module_id)
                .context("wheel 实际源锚点ID缺失")?;
            ensure!(
                actual["module_name"] == source.module_name
                    && actual["logical_source"] == source.logical_source
                    && module["name"] == source.module_name
                    && !module["getter"].is_null()
                    && !module["setter"].is_null()
                    && location["kind"] == "executable_relative"
                    && location["module_name"] == source.module_name
                    && location["relative_file"]
                        == format!("internal/resources/v1/{}", source.logical_source),
                "wheel 实际已发射普通源/模块/锚点不符"
            );
        }
        Ok(())
    }
}
