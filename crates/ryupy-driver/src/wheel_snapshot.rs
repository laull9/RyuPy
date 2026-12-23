//! opt-in 固定纯 wheel 快照：用户锁定 archive + 明示资源根，不能从 RECORD 自行获得授权。
use crate::{
    aot_layout::OwnedAttempt,
    modules::{SourceKind, SourceModule},
};
use anyhow::{Context, Result, ensure};
use rustix::{
    fd::OwnedFd,
    fs::{self, AtFlags, Mode, OFlags},
};
use std::{
    collections::BTreeMap,
    fs::{File, Metadata, OpenOptions},
    io::{Read, Write},
    os::unix::fs::MetadataExt,
    path::{Component, Path, PathBuf},
};
#[path = "wheel_snapshot_archive.rs"]
mod archive;

#[path = "wheel_snapshot_lock.rs"]
mod lock;

pub(crate) struct Plan {
    root: PathBuf,
    inputs: lock::VerifiedInputs,
}
fn absolute(path: &Path) -> Result<PathBuf> {
    let p = if path.is_absolute() {
        path.to_path_buf()
    } else {
        std::env::current_dir()?.join(path)
    };
    let mut out = PathBuf::from("/");
    for part in p.components() {
        match part {
            Component::RootDir | Component::CurDir => {}
            Component::Normal(name) => out.push(name),
            _ => anyhow::bail!("wheel 输入不接受父级或别名路径"),
        }
    }
    ensure!(
        out.is_absolute() && out.file_name().is_some(),
        "wheel 输入须为具体文件"
    );
    Ok(out)
}
fn open_dir(start: &OwnedFd, path: &std::ffi::OsStr) -> Result<OwnedFd> {
    Ok(fs::openat(
        start,
        path,
        OFlags::RDONLY | OFlags::DIRECTORY | OFlags::NOFOLLOW | OFlags::CLOEXEC,
        Mode::empty(),
    )?)
}
/// 持有逐层真实父目录句柄，不追随中间/末端符号链接；打开后才确定普通文件。
pub(crate) fn open_regular(path: &Path) -> Result<File> {
    let p = absolute(path)?;
    let mut ancestors = vec![fs::open(
        "/",
        OFlags::RDONLY | OFlags::DIRECTORY | OFlags::NOFOLLOW | OFlags::CLOEXEC,
        Mode::empty(),
    )?];
    let parent = p.parent().context("wheel 输入缺父级")?;
    for part in parent.components() {
        if let Component::Normal(name) = part {
            let next = open_dir(ancestors.last().context("空父链")?, name)?;
            ancestors.push(next);
        }
    }
    let dir = ancestors.last().context("空父链")?;
    let leaf = p.file_name().context("wheel 输入缺文件名")?;
    let before = fs::statat(dir, leaf, AtFlags::SYMLINK_NOFOLLOW)?;
    ensure!(
        fs::FileType::from_raw_mode(before.st_mode) == fs::FileType::RegularFile
            && before.st_nlink == 1,
        "wheel 输入须为独占普通文件"
    );
    let file = File::from(fs::openat(
        dir,
        leaf,
        OFlags::RDONLY | OFlags::NONBLOCK | OFlags::NOFOLLOW | OFlags::CLOEXEC,
        Mode::empty(),
    )?);
    let after = file.metadata()?;
    // Darwin dev_t 为有符号32位，MetadataExt提供同一设备的u64表示；Linux已经是u64。
    #[cfg(target_os = "macos")]
    let before_dev = before.st_dev as u64;
    #[cfg(target_os = "linux")]
    let before_dev = before.st_dev;
    ensure!(
        after.is_file()
            && after.nlink() == 1
            && after.dev() == before_dev
            && after.ino() == before.st_ino,
        "wheel 输入身份变化"
    );
    Ok(file)
}
fn stable(a: &Metadata, b: &Metadata) -> bool {
    a.dev() == b.dev()
        && a.ino() == b.ino()
        && a.len() == b.len()
        && a.nlink() == b.nlink()
        && a.mtime() == b.mtime()
        && a.mtime_nsec() == b.mtime_nsec()
        && a.ctime() == b.ctime()
        && a.ctime_nsec() == b.ctime_nsec()
}
fn read_snapshot(path: &Path, limit: usize) -> Result<Vec<u8>> {
    let file = open_regular(path)?;
    let before = file.metadata()?;
    ensure!(before.len() <= limit as u64, "wheel 输入超过上限");
    let mut bytes = Vec::new();
    (&file).take(limit as u64 + 1).read_to_end(&mut bytes)?;
    ensure!(
        bytes.len() as u64 == before.len()
            && stable(&before, &file.metadata()?)
            && stable(&before, &open_regular(path)?.metadata()?),
        "wheel 输入读取期间变化"
    );
    Ok(bytes)
}
fn ordinary_name(name: &str) -> bool {
    name.split('.').all(|p| {
        let mut b = p.bytes();
        b.next()
            .is_some_and(|x| x.is_ascii_alphabetic() || x == b'_')
            && b.all(|x| x.is_ascii_alphanumeric() || x == b'_')
    }) && !name.is_empty()
        && name.split('.').next() != Some("__main__")
}
fn source_path(name: &str, kind: SourceKind) -> Result<String> {
    let base = name.replace('.', "/");
    match kind {
        SourceKind::Package => Ok(format!("{base}/__init__.py")),
        SourceKind::ModuleFile => Ok(format!("{base}.py")),
        _ => anyhow::bail!("wheel 不能声明入口模块"),
    }
}
pub(crate) fn create_private_root(attempt: &Path) -> Result<(PathBuf, OwnedFd)> {
    let p = absolute(attempt)?;
    let mut dirs = vec![fs::open(
        "/",
        OFlags::RDONLY | OFlags::DIRECTORY | OFlags::NOFOLLOW | OFlags::CLOEXEC,
        Mode::empty(),
    )?];
    for part in p.components() {
        if let Component::Normal(name) = part {
            dirs.push(open_dir(dirs.last().context("空父链")?, name)?);
        }
    }
    let parent = dirs.last().context("空 attempt 父链")?;
    fs::mkdirat(
        parent,
        "ryupy-wheel-0",
        Mode::RUSR | Mode::WUSR | Mode::XUSR,
    )?;
    let fd = open_dir(parent, std::ffi::OsStr::new("ryupy-wheel-0"))?;
    ensure!(
        fs::fstat(&fd)?.st_mode & 0o077 == 0,
        "wheel 快照目录必须私有"
    );
    Ok((p.join("ryupy-wheel-0"), fd))
}
pub(crate) fn prepare(lock_path: &Path, owned: &OwnedAttempt, attempt: &Path) -> Result<Plan> {
    // 验证整份锁和全部分发来源、聚合限额后才创建本轮私有快照。
    let inputs = lock::verify(lock_path)?;
    let (root, root_fd) = owned.create_private_wheel_root(attempt)?;
    let mut dirs = BTreeMap::from([(String::new(), root_fd)]);
    for (rel, b) in &inputs.bytes {
        let mut parts: Vec<_> = rel.split('/').collect();
        let leaf = parts.pop().context("空快照文件名")?;
        let mut parent = String::new();
        for part in parts {
            let next = if parent.is_empty() {
                part.to_owned()
            } else {
                format!("{parent}/{part}")
            };
            if !dirs.contains_key(&next) {
                let dir = dirs.get(&parent).context("快照父级丢失")?;
                fs::mkdirat(dir, part, Mode::RUSR | Mode::WUSR | Mode::XUSR)?;
                let child = open_dir(dir, std::ffi::OsStr::new(part))?;
                dirs.insert(next.clone(), child);
            }
            parent = next;
        }
        let dir = dirs.get(&parent).context("快照父级丢失")?;
        let fd = fs::openat(
            dir,
            leaf,
            OFlags::WRONLY | OFlags::CREATE | OFlags::EXCL | OFlags::NOFOLLOW | OFlags::CLOEXEC,
            Mode::RUSR | Mode::WUSR,
        )?;
        let mut file = File::from(fd);
        file.write_all(b)?;
        file.sync_all()?;
    }
    Ok(Plan { root, inputs })
}
impl Plan {
    pub(crate) fn root(&self) -> &Path {
        &self.root
    }
    pub(crate) fn anchors(&self) -> Vec<String> {
        let mut names: Vec<String> = self
            .inputs
            .selections
            .iter()
            .map(|(a, _)| a.clone())
            .collect();
        for name in &self.inputs.metadata_modules {
            if !names.contains(name) {
                names.push(name.clone());
            }
        }
        names
    }
    pub(crate) fn metadata_payload(&self) -> Option<&str> {
        self.inputs.metadata_payload.as_deref()
    }
    pub(crate) fn selections(&self) -> &[(String, Vec<String>)] {
        &self.inputs.selections
    }
    pub(crate) fn source_text(
        &self,
        name: &str,
        path: &Path,
        kind: SourceKind,
    ) -> Result<Option<String>> {
        let absolute = absolute(path)?;
        if !self.inputs.owns(name)? {
            ensure!(
                !absolute.starts_with(&self.root),
                "未授权模块使用 wheel 快照根"
            );
            return Ok(None);
        }
        let rel = source_path(name, kind)?;
        ensure!(
            absolute == self.root.join(&rel),
            "wheel 源码被其他搜索根遮蔽"
        );
        let bytes = self
            .inputs
            .bytes
            .get(&rel)
            .context("wheel 源码不在审核快照")?;
        Ok(Some(String::from_utf8(bytes.clone())?))
    }
    pub(crate) fn validate_sources(&self, sources: &[SourceModule]) -> Result<()> {
        let mut verified = Vec::new();
        let mut catalog = Vec::new();
        for source in sources {
            if let Some(expected) =
                self.source_text(&source.name, &source.resolved_source_path, source.kind)?
            {
                ensure!(
                    source.hard && !source.candidate && expected == source.text,
                    "wheel 编译源码不是审核硬源码"
                );
                if self.inputs.metadata_payload.is_some() {
                    verified.push(serde_json::json!({
                        "module": source.name,
                        "archive_path": source_path(&source.name, source.kind)?,
                        "compiled_sha256": archive::sha256(source.text.as_bytes())
                    }));
                }
            } else if self.inputs.metadata_payload.is_some() && source.candidate {
                // 只容许既有编译器目录实际签发的候选；普通项目/锁轮候选不获得权限。
                let member = source
                    .catalog
                    .as_ref()
                    .and_then(|token| {
                        token.authenticated_member(
                            &source.name,
                            source.kind,
                            &source.resolved_source_path,
                            source.text.as_bytes(),
                        )
                    })
                    .context("可信 wheel 候选不是已认证编译器catalog源码")?;
                catalog.push(serde_json::json!({
                    "module": source.name, "catalog_path": member,
                    "compiled_sha256": archive::sha256(source.text.as_bytes()),
                    "hard": source.hard
                }));
            }
        }
        for name in &self.inputs.metadata_modules {
            ensure!(
                sources
                    .iter()
                    .any(|source| source.name == *name && source.hard && !source.candidate),
                "可信 wheel 入口点未进入认证硬源码图"
            );
        }
        for (anchor, _) in &self.inputs.selections {
            ensure!(
                sources
                    .iter()
                    .any(|s| s.name == *anchor && s.kind == SourceKind::Package && s.hard),
                "wheel anchor 未进入真实源码图"
            );
        }
        // schema3 单独记录实际硬源码字节的验证，不把预先计划的目标冒作已解析模块。
        if self.inputs.metadata_payload.is_some() {
            let attempt = self.root.parent().context("缺可信 wheel 私有 attempt")?;
            let mut receipt = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(attempt.join("wheel-verified-sources.json"))?;
            receipt.write_all(&serde_json::to_vec_pretty(&serde_json::json!({
                "schema_version": 1, "phase": "hard_graph_verified", "sources": verified,
                "catalog_version": crate::source_catalog::VERSION, "catalog_sources": catalog
            }))?)?;
        }
        Ok(())
    }
    pub(crate) fn resource_hashes(&self) -> Result<BTreeMap<PathBuf, String>> {
        let mut result = BTreeMap::new();
        for (anchor, files) in &self.inputs.selections {
            for file in files {
                let rel = format!("{}/{file}", anchor.replace('.', "/"));
                let hash =
                    archive::sha256(self.inputs.bytes.get(&rel).context("资源没有审核字节")?);
                ensure!(
                    result.insert(self.root.join(rel), hash).is_none(),
                    "重复资源路径"
                );
            }
        }
        Ok(result)
    }
    pub(crate) fn write_report(&self, out: &Path) -> Result<()> {
        let report = self.inputs.report()?;
        let mut file = OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(out.join("wheel-resource-snapshot.json"))?;
        file.write_all(&serde_json::to_vec_pretty(&report)?)?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn resolved_source_must_match_audited_name_path_and_bytes() {
        let temp = std::env::current_dir().unwrap().join("known-wheel");
        let plan = Plan {
            root: temp.clone(),
            inputs: lock::VerifiedInputs::test_fixture(BTreeMap::from([
                ("pkg/__init__.py".into(), b"pass\n".to_vec()),
                ("other_pkg/__init__.py".into(), b"other = 1\n".to_vec()),
            ])),
        };
        assert_eq!(
            plan.source_text("pkg", &temp.join("pkg/__init__.py"), SourceKind::Package)
                .unwrap()
                .as_deref(),
            Some("pass\n")
        );
        assert_eq!(
            plan.source_text(
                "other_pkg",
                &temp.join("other_pkg/__init__.py"),
                SourceKind::Package
            )
            .unwrap()
            .as_deref(),
            Some("other = 1\n")
        );
        assert!(
            plan.source_text("PKG", &temp.join("PKG/__init__.py"), SourceKind::Package)
                .is_err()
        );
        assert!(
            plan.source_text("pkg", &temp.join("other/__init__.py"), SourceKind::Package)
                .is_err()
        );
        assert!(
            plan.source_text("other", &temp.join("pkg/__init__.py"), SourceKind::Package)
                .is_err()
        );
        assert!(
            plan.source_text(
                "pkg.missing",
                &temp.join("pkg/missing.py"),
                SourceKind::ModuleFile
            )
            .is_err()
        );
    }
}
