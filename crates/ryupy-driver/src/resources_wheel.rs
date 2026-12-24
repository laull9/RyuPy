//! 已安装 wheel 的精确字节资源证明；显式选择，不执行安装脚本、不扩源码图。
#[path = "resources_wheel_archive.rs"]
mod archive;
#[path = "resources_wheel_publish.rs"]
mod publish;
pub(crate) use publish::WheelSeal;
pub(in crate::resources) use publish::WheelStaged;

use super::{FILE_LIMIT, ModuleRequest, Request, ResourcePlan, TOTAL_LIMIT, paths};
use crate::modules::{SourceKind, SourceModule, resolve_in};
use anyhow::{Context, Result, ensure};
use base64::{Engine, engine::general_purpose::URL_SAFE_NO_PAD};
use serde::Deserialize;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fs::{File, Metadata};
use std::io::Read;
use std::os::unix::fs::MetadataExt;
use std::path::{Component, Path, PathBuf};
use std::time::SystemTime;

const META_LIMIT: u64 = 1024 * 1024;
const ROW_LIMIT: usize = 4096;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct WheelRequest {
    schema_version: u32,
    wheel: WheelInput,
    anchors: Vec<AnchorRequest>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct WheelInput {
    search_root_index: usize,
    archive: String,
    archive_sha256: String,
    dist_info: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct AnchorRequest {
    module: String,
    byte_data_files: Vec<String>,
}

fn sha(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

#[derive(Clone, Debug, PartialEq, Eq)]
struct Evidence {
    path: PathBuf,
    digest: String,
    size: u64,
    device: u64,
    inode: u64,
    mode: u32,
    modified: SystemTime,
}
impl Evidence {
    fn from_bytes(path: &Path, meta: &Metadata, bytes: &[u8]) -> Result<Self> {
        ensure!(
            meta.is_file() && meta.nlink() == 1,
            "wheel 拒绝非独占普通文件"
        );
        ensure!(meta.len() == bytes.len() as u64, "wheel 文件长度变化");
        Ok(Self {
            path: path.to_owned(),
            digest: sha(bytes),
            size: meta.len(),
            device: meta.dev(),
            inode: meta.ino(),
            mode: meta.mode(),
            modified: meta.modified()?,
        })
    }
    fn same_identity(&self, meta: &Metadata) -> Result<()> {
        ensure!(
            meta.is_file()
                && meta.nlink() == 1
                && meta.dev() == self.device
                && meta.ino() == self.inode
                && meta.mode() == self.mode
                && meta.len() == self.size
                && meta.modified()? == self.modified,
            "wheel 文件身份、权限或长度变化"
        );
        Ok(())
    }
    fn check_bytes(&self, bytes: &[u8]) -> Result<()> {
        ensure!(
            self.size == bytes.len() as u64 && self.digest == sha(bytes),
            "wheel 文件真实摘要变化"
        );
        Ok(())
    }
    fn recheck(&self) -> Result<Vec<u8>> {
        let (bytes, observed) = read_plain(&self.path, self.size)?;
        ensure!(&observed == self, "wheel 已冻结文件证明变化");
        Ok(bytes)
    }
}

fn plain_ancestors(path: &Path) -> Result<()> {
    ensure!(
        path.is_absolute() && !path.components().any(|p| matches!(p, Component::ParentDir)),
        "wheel 根/文件必须是无父级的绝对路径"
    );
    for ancestor in path.ancestors().skip(1) {
        ensure!(
            crate::manifest_files::plain_metadata(ancestor)?.is_dir(),
            "wheel 文件祖先不是普通目录"
        );
    }
    Ok(())
}
// APFS 可用不同大小写打开同一实际文件；逐真实目录项核原 spelling，
// 仅冷 wheel 证明使用，不 canonicalize、fold 或改变普通解析身份。
#[cfg(target_os = "macos")]
fn exact_spelling(path: &Path) -> Result<()> {
    ensure!(path.is_absolute(), "wheel macOS 路径必须为绝对路径");
    let mut current = PathBuf::new();
    for component in path.components() {
        match component {
            Component::RootDir => current.push(component.as_os_str()),
            Component::Normal(name) => {
                let mut found = false;
                for (index, entry) in std::fs::read_dir(&current)?.enumerate() {
                    ensure!(index < 100_000, "wheel macOS 实际目录枚举超过预算");
                    if entry?.file_name() == name {
                        found = true;
                        break;
                    }
                }
                ensure!(
                    found,
                    "wheel macOS 实际路径拼写不符：{}",
                    current.join(name).display()
                );
                current.push(name);
                crate::manifest_files::plain_metadata(&current)?;
            }
            _ => anyhow::bail!("wheel macOS 路径含未证明组件"),
        }
    }
    Ok(())
}

#[cfg(target_os = "macos")]
fn root_identity(path: &Path) -> Result<(u64, u64)> {
    exact_spelling(path)?;
    let before = crate::manifest_files::plain_metadata(path)?;
    ensure!(before.is_dir(), "wheel macOS 根不是普通目录");
    let file = File::open(path)?;
    let opened = file.metadata()?;
    let after = crate::manifest_files::plain_metadata(path)?;
    exact_spelling(path)?;
    ensure!(
        opened.is_dir()
            && after.is_dir()
            && before.dev() == opened.dev()
            && before.ino() == opened.ino()
            && after.dev() == opened.dev()
            && after.ino() == opened.ino(),
        "wheel macOS 实际根目录身份变化"
    );
    Ok((opened.dev(), opened.ino()))
}

fn read_plain(path: &Path, limit: u64) -> Result<(Vec<u8>, Evidence)> {
    plain_ancestors(path)?;
    #[cfg(target_os = "macos")]
    exact_spelling(path)?;
    let before = crate::manifest_files::plain_metadata(path)?;
    ensure!(
        before.is_file() && before.nlink() == 1 && before.len() <= limit,
        "wheel 文件不存在、含硬链接或超过预算"
    );
    let file = File::open(path)?;
    let opened = file.metadata()?;
    ensure!(
        opened.is_file()
            && opened.nlink() == 1
            && opened.dev() == before.dev()
            && opened.ino() == before.ino()
            && opened.mode() == before.mode()
            && opened.len() == before.len()
            && opened.modified()? == before.modified()?,
        "wheel 文件打开时身份改变"
    );
    let mut bytes = Vec::new();
    (&file)
        .take(limit.checked_add(1).context("wheel 读取预算溢出")?)
        .read_to_end(&mut bytes)?;
    let evidence = Evidence::from_bytes(path, &before, &bytes)?;
    evidence.same_identity(&file.metadata()?)?;
    evidence.same_identity(&crate::manifest_files::plain_metadata(path)?)?;
    plain_ancestors(path)?;
    #[cfg(target_os = "macos")]
    exact_spelling(path)?;
    Ok((bytes, evidence))
}

#[derive(Clone, Debug, PartialEq, Eq)]
struct RecordRow {
    digest: Option<String>,
    size: Option<u64>,
}
impl RecordRow {
    fn verify(&self, path: &str, data: &[u8]) -> Result<()> {
        ensure!(
            self.size == Some(data.len() as u64)
                && self.digest.as_deref() == Some(sha(data).as_str()),
            "wheel RECORD 字节/大小不符: {path}"
        );
        Ok(())
    }
}
type Records = BTreeMap<String, RecordRow>;
fn parse_records(bytes: &[u8], own: &str) -> Result<Records> {
    ensure!(bytes.len() as u64 <= META_LIMIT, "wheel RECORD 超限");
    let text = std::str::from_utf8(bytes)?;
    ensure!(text.lines().all(|l| !l.is_empty()), "wheel RECORD 含空行");
    let mut reader = csv::ReaderBuilder::new()
        .has_headers(false)
        .from_reader(bytes);
    let mut rows = BTreeMap::new();
    let mut folded = BTreeSet::new();
    for item in reader.records() {
        let item = item?;
        ensure!(
            item.len() == 3 && rows.len() < ROW_LIMIT,
            "wheel RECORD 字段/数量无效"
        );
        let name = &item[0];
        paths::portable(name)?;
        ensure!(
            folded.insert(name.to_ascii_lowercase()) && !rows.contains_key(name),
            "wheel RECORD 重复目标: {name}"
        );
        let row = if name == own {
            ensure!(
                item[1].is_empty() && item[2].is_empty(),
                "wheel RECORD 自行摘要无效"
            );
            RecordRow {
                digest: None,
                size: None,
            }
        } else {
            let text = item[1]
                .strip_prefix("sha256=")
                .context("wheel RECORD 缺 SHA256")?;
            let decoded = URL_SAFE_NO_PAD
                .decode(text)
                .map_err(|e| anyhow::anyhow!("{e}"))?;
            ensure!(
                decoded.len() == 32 && URL_SAFE_NO_PAD.encode(&decoded) == text,
                "wheel RECORD 非规范SHA256"
            );
            let digest = decoded
                .iter()
                .map(|b| format!("{b:02x}"))
                .collect::<String>();
            let size = item[2].parse::<u64>().context("wheel RECORD 缺大小")?;
            ensure!(
                size.to_string() == item[2] && size <= FILE_LIMIT,
                "wheel RECORD 大小无效/超限"
            );
            RecordRow {
                digest: Some(digest),
                size: Some(size),
            }
        };
        rows.insert(name.to_owned(), row);
    }
    ensure!(rows.contains_key(own), "wheel RECORD 自身缺失");
    Ok(rows)
}

#[derive(Clone)]
struct SourceProof {
    module_id: u32,
    module_name: String,
    logical_source: String,
    record_path: String,
    evidence: Evidence,
}
#[derive(Clone)]
struct DataProof {
    module_id: u32,
    record_path: String,
    evidence: Evidence,
}
#[derive(Clone)]
struct NoticeProof {
    target: String,
    record_path: String,
    role: &'static str,
    evidence: Evidence,
}

pub(super) struct WheelProof {
    root: PathBuf,
    roots: Vec<PathBuf>,
    #[cfg(target_os = "macos")]
    root_ids: Vec<(u64, u64)>,
    root_index: usize,
    dist_info: String,
    archive_name: String,
    archive_sha: String,
    archive_record_sha: String,
    installed_record_sha: String,
    archive_rows: usize,
    installed_rows: usize,
    name: String,
    version: String,
    tags: Vec<String>,
    dist_infos: BTreeSet<String>,
    // 非本轮已验证实际文件的内存字节不会在发布阶段充当来源。
    evidence: BTreeMap<PathBuf, Evidence>,
    prefixes: BTreeMap<String, BTreeSet<String>>,
    sources: BTreeMap<u32, SourceProof>,
    data: BTreeMap<String, DataProof>,
    notices: Vec<NoticeProof>,
}

fn remember(evidence: &mut BTreeMap<PathBuf, Evidence>, value: Evidence) -> Result<()> {
    if let Some(old) = evidence.get(&value.path) {
        ensure!(old == &value, "wheel 同一文件的真实证明变化");
    } else {
        evidence.insert(value.path.clone(), value);
    }
    Ok(())
}
fn lexical_root(path: &Path) -> Result<PathBuf> {
    let absolute = std::path::absolute(if path.as_os_str().is_empty() {
        Path::new(".")
    } else {
        path
    })?;
    plain_ancestors(&absolute)?;
    #[cfg(target_os = "macos")]
    exact_spelling(&absolute)?;
    ensure!(
        crate::manifest_files::plain_metadata(&absolute)?.is_dir(),
        "wheel -I 根不是普通目录"
    );
    Ok(absolute)
}
fn inventory(root: &Path) -> Result<BTreeSet<String>> {
    let mut names = BTreeSet::new();
    let mut count = 0;
    for child in std::fs::read_dir(root)? {
        count += 1;
        ensure!(count <= ROW_LIMIT, "wheel 显式根条目超限");
        let child = child?;
        let name = child
            .file_name()
            .into_string()
            .map_err(|_| anyhow::anyhow!("wheel 根名非UTF8"))?;
        // 仅拒绝同类非规范metadata后缀；不能以fold授予实际来源身份。
        let folded = name.to_ascii_lowercase();
        ensure!(
            ![".egg-info", ".egg", ".pth", ".zip"]
                .iter()
                .any(|ext| folded.ends_with(ext)),
            "wheel 显式根含无法证明归属的安装元数据"
        );
        if folded.ends_with(".dist-info") {
            ensure!(
                name.ends_with(".dist-info"),
                "wheel 拒绝非规范大小写的dist-info目录"
            );
            paths::portable(&name)?;
            ensure!(names.len() < 256, "wheel 显式根发行数超限");
            ensure!(
                crate::manifest_files::plain_metadata(&child.path())?.is_dir(),
                "wheel dist-info 不是普通目录"
            );
            ensure!(names.insert(name), "wheel dist-info 重复");
        }
    }
    Ok(names)
}
fn prefix_files(root: &Path, prefix: &str) -> Result<BTreeSet<String>> {
    fn walk(
        root: &Path,
        directory: &Path,
        depth: usize,
        count: &mut usize,
        files: &mut BTreeSet<String>,
    ) -> Result<()> {
        ensure!(depth <= 64, "wheel 数据目录过深");
        ensure!(
            crate::manifest_files::plain_metadata(directory)?.is_dir(),
            "wheel 数据目录不是普通目录"
        );
        for child in std::fs::read_dir(directory)? {
            *count += 1;
            ensure!(*count <= ROW_LIMIT, "wheel 数据目录条目超限");
            let path = child?.path();
            let meta = crate::manifest_files::plain_metadata(&path)?;
            if meta.is_dir() {
                walk(root, &path, depth + 1, count, files)?;
            } else {
                ensure!(meta.nlink() == 1, "wheel 数据目录含硬链接");
                let relative = path
                    .strip_prefix(root)?
                    .to_str()
                    .context("wheel 数据路径非UTF8")?;
                paths::portable(relative)?;
                ensure!(files.insert(relative.to_owned()), "wheel 数据目录重复");
            }
        }
        Ok(())
    }
    let mut files = BTreeSet::new();
    let mut count = 0;
    walk(root, &root.join(prefix), 0, &mut count, &mut files)?;
    Ok(files)
}

// 精确用户选择的是字节数据，不从文件后缀推断格式或可执行语义。
// 拒绝可执行权限/已知代码、原生镜像和未授权的嵌套归档；不把未知 opaque 前缀自动视为资源。
fn byte_data(
    path: &str,
    bytes: &[u8],
    archive_mode: Option<u32>,
    installed_mode: u32,
) -> Result<()> {
    let mode = archive_mode.context("wheel 数据缺少原始文件权限")?;
    ensure!(
        mode & 0o7111 == 0 && installed_mode & 0o7111 == 0,
        "wheel 数据具有可执行/特殊权限"
    );
    let ext = Path::new(path)
        .extension()
        .and_then(|s| s.to_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    ensure!(
        !matches!(
            ext.as_str(),
            "py" | "pyw"
                | "pyc"
                | "pyo"
                | "so"
                | "dylib"
                | "dll"
                | "exe"
                | "com"
                | "a"
                | "lib"
                | "o"
                | "obj"
                | "sh"
                | "bash"
                | "zsh"
                | "fish"
                | "bat"
                | "cmd"
                | "ps1"
                | "js"
                | "mjs"
                | "cjs"
                | "pl"
                | "rb"
                | "lua"
                | "jar"
                | "class"
                | "wasm"
                | "pth"
                | "pyd"
        ),
        "wheel 数据不能部署代码或原生文件"
    );
    let blocked: &[&[u8]] = &[
        b"\x7fELF",
        b"MZ",
        b"\x00asm",
        b"\xca\xfe\xba\xbe",
        b"\xca\xfe\xba\xbf",
        b"\xcf\xfa\xed\xfe",
        b"\xfe\xed\xfa\xcf",
        b"\xce\xfa\xed\xfe",
        b"\xfe\xed\xfa\xce",
        b"!<arch>\n",
        b"#!",
        b"PK\x03\x04",
        b"PK\x05\x06",
        b"\x1f\x8b",
        b"\xfd7zXZ\x00",
        b"7z\xbc\xaf\x27\x1c",
    ];
    ensure!(
        !blocked.iter().any(|m| bytes.starts_with(m))
            && bytes.get(2..4) != Some(&b"\r\n"[..])
            && object::FileKind::parse(bytes).is_err(),
        "wheel 数据疑似代码、原生镜像或归档"
    );
    Ok(())
}

impl WheelProof {
    pub(super) fn recheck(&self) -> Result<()> {
        #[cfg(target_os = "macos")]
        {
            ensure!(
                self.roots.len() == self.root_ids.len(),
                "wheel macOS 根证明数量变化"
            );
            for (root, expected) in self.roots.iter().zip(&self.root_ids) {
                ensure!(
                    root_identity(root)? == *expected,
                    "wheel macOS 实际根目录不再是已冻结身份"
                );
            }
        }
        ensure!(
            inventory(&self.root)? == self.dist_infos,
            "wheel 同根发行库存变化"
        );
        for source in self.sources.values() {
            plan::verify_resolution(
                &self.roots,
                self.root_index,
                &source.module_name,
                &source.evidence.path,
            )?;
        }
        for value in self.evidence.values() {
            value.recheck()?;
        }
        for (prefix, expected) in &self.prefixes {
            ensure!(
                prefix_files(&self.root, prefix)? == *expected,
                "wheel 资源包目录变化"
            );
        }
        Ok(())
    }
    pub(super) fn verify_source(
        &self,
        module_id: usize,
        meta: &Metadata,
        bytes: &[u8],
    ) -> Result<()> {
        if let Some(source) = self.sources.get(&u32::try_from(module_id)?) {
            source.evidence.same_identity(meta)?;
            source.evidence.check_bytes(bytes)?;
        }
        Ok(())
    }
    pub(super) fn resource_digest(
        &self,
        target: &str,
        meta: &Metadata,
        frozen: &Path,
        consumers: &BTreeSet<u32>,
    ) -> Result<String> {
        let expected = self
            .data
            .get(target)
            .context("wheel 资源没有真实来源证明")?;
        ensure!(
            consumers == &BTreeSet::from([expected.module_id]),
            "wheel consumer 身份不符"
        );
        expected.evidence.same_identity(meta)?;
        let (bytes, _) = read_plain(frozen, expected.evidence.size)?;
        expected.evidence.check_bytes(&bytes)?;
        Ok(expected.evidence.digest.clone())
    }
}

#[path = "resources_wheel_plan.rs"]
mod plan;
pub(crate) use plan::read;

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn explicit_bytes_do_not_grant_code_or_archive_authority() {
        for (name, bytes, mode) in [
            ("opaque", &b"arbitrary bytes"[..], 0o644),
            ("opaque", &b"\x00\x01\x02\x03"[..], 0o644),
        ] {
            byte_data(name, bytes, Some(mode), mode).unwrap();
        }
        for (name, bytes, mode) in [
            ("module.py", &b"text"[..], 0o644),
            ("unknown", &b"#!/bin/sh"[..], 0o644),
            ("unknown", &b"\x7fELF"[..], 0o644),
            ("unknown", &b"PK\x03\x04"[..], 0o644),
            ("data", &b"text"[..], 0o755),
        ] {
            assert!(byte_data(name, bytes, Some(mode), mode).is_err());
        }
        assert!(byte_data("data", b"text", None, 0o644).is_err());
    }

    #[test]
    fn record_exact_bytes_and_exclusive_snapshot() {
        let root = crate::test_temp::Root::new("wheel-record");
        let path = root.join("resource");
        std::fs::write(&path, b"actual bytes").unwrap();
        let (_, evidence) = read_plain(&path, 64).unwrap();
        let digest = URL_SAFE_NO_PAD.encode(Sha256::digest(b"actual bytes"));
        let text = format!("resource,sha256={digest},12\nexample.dist-info/RECORD,,\n");
        let records = parse_records(text.as_bytes(), "example.dist-info/RECORD").unwrap();
        records["resource"]
            .verify("resource", b"actual bytes")
            .unwrap();
        assert!(
            parse_records(
                format!("{text}{text}").as_bytes(),
                "example.dist-info/RECORD"
            )
            .is_err()
        );
        std::fs::write(&path, b"other bytes!").unwrap();
        assert!(evidence.recheck().is_err());
        std::fs::hard_link(&path, root.join("alias")).unwrap();
        assert!(read_plain(&path, 64).is_err());
    }
    #[test]
    fn explicit_wheel_session_rejects_unproved_profiles_before_output() {
        use crate::{BuildOptions, ModuleEnvironmentPolicy, Session};
        let root = crate::test_temp::Root::new("wheel-session");
        let entry = root.join("main.py");
        let request = root.join("wheel.json");
        std::fs::write(&entry, "print(1)\n").unwrap();
        std::fs::write(&request, "{}").unwrap();
        let opts = BuildOptions {
            input: entry,
            out_dir: root.join("dist"),
            aot: true,
            search_paths: vec![],
        };
        let profiles: [fn(&mut Session); 12] = [
            |s| s.legacy_onefile_layout = true,
            |s| s.fixed_binding_build = true,
            |s| s.native_aot_package = true,
            |s| s.experimental_foreach_accumulator = true,
            |s| s.experimental_direct_accumulator = true,
            |s| s.module_environment_policy = ModuleEnvironmentPolicy::OrdinaryDynamicPilot,
            |s| s.trace_product_v1 = true,
            |s| s.cpython_provider = Some("foreign.json".into()),
            |s| s.native_locales = Some("locales.json".into()),
            |s| s.distribution_metadata = Some("metadata.json".into()),
            |s| s.bundle_data = Some("data.json".into()),
            |s| s.instance_modules.push("ordinary".into()),
        ];
        for profile in profiles {
            let mut session = Session {
                wheel_resources: true,
                ..Session::default()
            };
            profile(&mut session);
            let result = crate::build_with_resources(&mut session, &opts, Some(&request));
            let error = result.unwrap_err();
            assert!(error.to_string().contains("wheel"), "{error:#}");
            assert!(!opts.out_dir.exists());
        }
        let mut session = Session {
            wheel_resources: true,
            ..Session::default()
        };
        assert!(
            crate::build_configured(&mut session, &opts, Some(&request), Some(&request))
                .unwrap_err()
                .to_string()
                .contains("wheel")
        );
        assert!(
            crate::build_onefile(&mut session, &opts, Some(&request), None)
                .unwrap_err()
                .to_string()
                .contains("wheel")
        );
        assert!(!opts.out_dir.exists());
    }

    #[test]
    fn actual_casefolded_metadata_suffix_never_grants_ownership() {
        let root = crate::test_temp::Root::new("wheel-case-metadata");
        std::fs::create_dir(root.join("ordinary")).unwrap();
        std::fs::create_dir(root.join("known.dist-info")).unwrap();
        assert_eq!(
            inventory(&root).unwrap(),
            BTreeSet::from(["known.dist-info".to_owned()])
        );
        std::fs::rename(root.join("known.dist-info"), root.join("intermediate")).unwrap();
        std::fs::rename(root.join("intermediate"), root.join("known.DIST-INFO")).unwrap();
        assert!(inventory(&root).is_err());
        std::fs::remove_dir(root.join("known.DIST-INFO")).unwrap();
        for name in [
            "unsupported.PTH",
            "unsupported.EGG",
            "unsupported.EGG-INFO",
            "unsupported.ZIP",
        ] {
            std::fs::write(root.join(name), b"inert metadata").unwrap();
            assert!(inventory(&root).is_err());
            std::fs::remove_file(root.join(name)).unwrap();
        }
        assert!(inventory(&root).unwrap().is_empty());
    }
    #[cfg(target_os = "macos")]
    #[test]
    fn exact_spelling_and_live_root_identity_are_not_casefolded() {
        let root = crate::test_temp::Root::new("wheel-mac-case");
        let actual = root.join("package");
        std::fs::create_dir(&actual).unwrap();
        let original = root_identity(&actual).unwrap();
        std::fs::write(actual.join("LICENSE"), b"plain text").unwrap();
        exact_spelling(&actual.join("LICENSE")).unwrap();
        assert!(exact_spelling(&root.join("PACKAGE")).is_err());
        assert!(read_plain(&actual.join("license"), 32).is_err());
        std::fs::rename(&actual, root.join("previous-package")).unwrap();
        std::fs::create_dir(&actual).unwrap();
        assert_ne!(root_identity(&actual).unwrap(), original);
    }
}
