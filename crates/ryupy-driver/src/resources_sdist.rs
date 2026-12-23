//! Linux sdist 的静态数据合同：普通硬父包自己的字面 files() + 空直接子包 +
// 同根静态 package_data + 已导出清单。只解析，不执行 setup，不搜索目录或环境。
use super::{ModuleRequest, Request, ResourcePlan, paths};
use crate::manifest_files::plain_metadata;
use crate::modules::resource_discovery::{anchors, parse_empty};
use crate::modules::{ResourceDiscovery, SourceKind, SourceModule, logical_source, resolve_in};
use anyhow::{Context, Result, ensure};
use ryupy_syntax::ast;
use std::collections::{BTreeMap, BTreeSet};
use std::fs::{File, Metadata};
use std::io::Read;
use std::os::unix::fs::MetadataExt;
use std::path::{Component, Path, PathBuf};

const MAX_META: u64 = 1024 * 1024;

#[derive(Default)]
pub(crate) struct Inventory {
    modules: Vec<ModuleRequest>,
    evidence: Vec<(PathBuf, String)>,
}

fn literal(e: &ast::Expr) -> Option<&str> {
    let ast::Expr::StringLiteral(s) = e else {
        return None;
    };
    Some(s.value.to_str())
}

fn strings(e: &ast::Expr) -> Option<Vec<&str>> {
    let ast::Expr::List(items) = e else {
        return None;
    };
    items.elts.iter().map(literal).collect()
}

// 只采纳唯一顶层原名 setup；任何额外 setup 标识符（含重绑定）均不猜测。
// 其余参数只是语法，不能通过位置参数、** 或重复键覆盖声明。
fn suffixes(text: &str, parent: &str, anchor: &str) -> Option<BTreeSet<String>> {
    if !text.is_ascii()
        || text
            .split(|c: char| !(c.is_alphanumeric() || c == '_'))
            .filter(|s| *s == "setup")
            .count()
            != 2
    {
        return None;
    }
    let mut db = ryupy_base::SourceDb::default();
    let (m, errors) = ryupy_syntax::parse(db.add("setup.py", text), text);
    let [
        ast::Stmt::ImportFrom(import),
        middle @ ..,
        ast::Stmt::Expr(expr),
    ] = m.module.body.as_slice()
    else {
        return None;
    };
    let [alias] = import.names.as_slice() else {
        return None;
    };
    if !errors.is_empty()
        || import.level != 0
        || import.module.as_ref()?.as_str() != "setuptools"
        || alias.name.as_str() != "setup"
        || alias.asname.is_some()
    {
        return None;
    }
    // 拒绝嵌套通配导入和其它控制流；构建脚本本身不作为可执行配置。
    for stmt in middle {
        match stmt {
            ast::Stmt::Import(_) | ast::Stmt::Assign(_) | ast::Stmt::FunctionDef(_) => {}
            ast::Stmt::ImportFrom(i) if i.names.iter().all(|a| a.name.as_str() != "*") => {}
            ast::Stmt::If(i)
                if i.elif_else_clauses.is_empty()
                    && i.body.iter().all(|s| matches!(s, ast::Stmt::Expr(_))) => {}
            _ => return None,
        }
    }
    let ast::Expr::Call(call) = expr.value.as_ref() else {
        return None;
    };
    if !matches!(call.func.as_ref(), ast::Expr::Name(n) if n.id.as_str()=="setup")
        || !call.arguments.args.is_empty()
    {
        return None;
    }
    let mut args = BTreeMap::new();
    for kw in &call.arguments.keywords {
        if args.insert(kw.arg.as_ref()?.as_str(), &kw.value).is_some() {
            return None;
        }
    }
    let packages = strings(args.get("packages")?)?;
    if literal(args.get("name")?)? != parent
        || !packages.contains(&parent)
        || !packages.contains(&anchor)
        || args.contains_key("package_dir")
        || args.contains_key("exclude_package_data")
    {
        return None;
    }
    let ast::Expr::Dict(entries) = *args.get("package_data")? else {
        return None;
    };
    let [item] = entries.items.as_slice() else {
        return None;
    };
    if literal(item.key.as_ref()?)? != anchor {
        return None;
    }
    let mut accepted = BTreeSet::new();
    for pattern in strings(&item.value)? {
        // 格式准入而非库名特判；未知资源、递归 glob 或任意文本仍须显式声明。
        if !matches!(pattern, "*.flf" | "*.flc") || !accepted.insert(pattern[1..].to_owned()) {
            return None;
        }
    }
    (!accepted.is_empty()).then_some(accepted)
}

fn regular(path: &Path, executable_ok: bool) -> Result<Metadata> {
    ensure!(
        path.is_absolute() && !path.components().any(|c| c == Component::ParentDir),
        "自动资源路径含父级"
    );
    for dir in path.ancestors().skip(1) {
        ensure!(plain_metadata(dir)?.is_dir(), "自动资源父项不是普通目录");
    }
    let m = plain_metadata(path)?;
    ensure!(
        m.is_file() && m.nlink() == 1 && (executable_ok || m.mode() & 0o111 == 0),
        "自动资源不是独占普通文件或带可执行位"
    );
    Ok(m)
}

fn metadata(path: &Path) -> Result<String> {
    let before = regular(path, true)?;
    ensure!(before.len() <= MAX_META, "自动资源元数据超限");
    let mut s = String::new();
    let file = File::open(path)?;
    let opened = file.metadata()?;
    ensure!(
        before.dev() == opened.dev() && before.ino() == opened.ino(),
        "自动资源声明已替换"
    );
    file.take(MAX_META + 1).read_to_string(&mut s)?;
    ensure!(s.len() as u64 == before.len(), "自动资源声明大小变化");
    Ok(s)
}

pub(super) fn recheck(evidence: &[(PathBuf, String)]) -> Result<()> {
    for (path, text) in evidence {
        ensure!(metadata(path)? == *text, "自动资源依据已变化");
    }
    Ok(())
}

// 对实际 staging 快照验格式，不能用规划时的扩展名替代数据检查。
pub(super) fn check_data(path: &Path, opened: &Metadata, frozen: &Path) -> Result<()> {
    let m = regular(path, false)?;
    ensure!(
        m.dev() == opened.dev() && m.ino() == opened.ino(),
        "自动资源身份已变化"
    );
    let mut bytes = Vec::new();
    File::open(frozen)?
        .take(super::FILE_LIMIT + 1)
        .read_to_end(&mut bytes)?;
    ensure!(
        bytes.len() as u64 == opened.len() && bytes.len() as u64 <= super::FILE_LIMIT,
        "自动资源快照大小不符"
    );
    let (header, body) = bytes.split_at(
        bytes
            .iter()
            .position(|b| *b == b'\n')
            .context("缺 FIGlet 首行")?,
    );
    ensure!(
        header.len() <= 256 && body.len() > 1 && !bytes.contains(&0),
        "FIGlet 数据损坏"
    );
    let header = std::str::from_utf8(header)?.trim_end_matches('\r');
    let fields: Vec<_> = header.split_ascii_whitespace().collect();
    let ok = match path.extension().and_then(|s| s.to_str()) {
        Some("flf") => {
            (6..=9).contains(&fields.len())
                && header.starts_with("flf2a")
                && fields[0].len() == 6
                && fields[1].parse::<u32>().is_ok_and(|n| n > 0)
                && fields[1..].iter().all(|x| x.parse::<i32>().is_ok())
        }
        Some("flc") => header == "flc2a",
        _ => false,
    };
    ensure!(ok, "声明资源与 FIGlet 数据格式不符");
    Ok(())
}

fn exported(
    text: &str,
    parent: &str,
    child: &str,
    allowed: &BTreeSet<String>,
) -> Result<Vec<String>> {
    let mut seen = BTreeSet::new();
    let mut files = Vec::new();
    let prefix = format!("{parent}/{child}/");
    for line in text.lines() {
        paths::portable(line)?;
        ensure!(seen.insert(line), "sdist 导出清单含重复项");
        if let Some(name) = line.strip_prefix(&prefix)
            && allowed.iter().any(|ext| name.ends_with(ext))
        {
            ensure!(
                !name.contains('/') && !name.starts_with('.') && name.matches('.').count() == 1,
                "自动数据必须为普通直接子项"
            );
            files.push(name.to_owned());
            ensure!(files.len() <= 1024, "自动资源超过1024项");
        }
    }
    for required in [
        "setup.py".into(),
        format!("{parent}/__init__.py"),
        format!("{prefix}__init__.py"),
    ] {
        ensure!(
            seen.contains(required.as_str()),
            "sdist 缺少源身份：{required}"
        );
    }
    ensure!(!files.is_empty(), "sdist 未导出已声明数据");
    Ok(files)
}

pub(crate) fn discover(
    sess: &mut crate::Session,
    roots: &[PathBuf],
    sources: &mut Vec<SourceModule>,
) -> Result<Inventory> {
    let mut inventory = Inventory::default();
    let mut added = Vec::new();
    let mut total_files = 0;
    let mut total_meta = 0;
    for source in sources
        .iter()
        .filter(|m| m.kind == SourceKind::Package && !m.name.contains('.'))
    {
        let parent = &source.name;
        for anchor in anchors(source) {
            let Some((name, child)) = anchor.split_once('.') else {
                continue;
            };
            if name != parent || child.contains('.') || sources.iter().any(|m| m.name == anchor) {
                continue;
            }
            let Some((path, SourceKind::Package)) = resolve_in(roots, &anchor) else {
                continue;
            };
            let dir = source.resolved_source_path.parent().context("包缺目录")?;
            let init = dir.join(child).join("__init__.py");
            let root = dir.parent().context("包缺分发根")?;
            let egg = root.join(format!("{parent}.egg-info"));
            let setup = root.join("setup.py");
            let index = egg.join("SOURCES.txt");
            if std::path::absolute(path)? != init || !setup.try_exists()? || !index.try_exists()? {
                continue;
            }
            let text = metadata(&setup)?;
            let Some(allowed) = suffixes(&text, parent, &anchor) else {
                continue;
            };
            regular(&source.resolved_source_path, true)?;
            let empty = metadata(&init)?;
            let Some((body, mut parsed)) = parse_empty(&init, empty.as_bytes().to_vec()) else {
                continue;
            };
            let top = egg.join("top_level.txt");
            let info = egg.join("PKG-INFO");
            let top_text = metadata(&top)?;
            let info_text = metadata(&info)?;
            let names: Vec<_> = info_text
                .lines()
                .take_while(|s| !s.is_empty())
                .filter_map(|s| s.strip_prefix("Name: "))
                .collect();
            ensure!(
                top_text.lines().eq([parent.as_str()]) && names == [parent],
                "sdist 顶级身份不唯一"
            );
            let exported_text = metadata(&index)?;
            let files = exported(&exported_text, parent, child, &allowed)?;
            total_files += files.len();
            total_meta +=
                text.len() + top_text.len() + info_text.len() + exported_text.len() + empty.len();
            ensure!(
                inventory.modules.len() < 256
                    && total_files <= 1024
                    && total_meta <= 8 * 1024 * 1024,
                "静态分发声明总预算超限"
            );
            for file in &files {
                regular(&dir.join(child).join(file), false)?;
            }
            inventory.evidence.extend([
                (setup, text),
                (top, top_text),
                (info, info_text),
                (index, exported_text),
                (init.clone(), empty),
            ]);
            parsed.file = sess.sources.add(init.display().to_string(), body.clone());
            inventory.modules.push(ModuleRequest {
                module: anchor.clone(),
                files,
            });
            added.push(SourceModule {
                candidate: false,
                hard: true,
                catalog: None,
                parse_diagnostics: Vec::new(),
                kind: SourceKind::Package,
                resource_discovery: Some(ResourceDiscovery {
                    source: parent.clone(),
                    anchor: anchor.clone(),
                    reason: "sdist-literal-package-data",
                }),
                resolved_source_path: init,
                logical_source: logical_source(&anchor, "__init__.py", SourceKind::Package),
                name: anchor.clone(),
                package: anchor,
                file: "__init__.py".into(),
                parsed,
                text: body,
            });
        }
    }
    sources.extend(added);
    Ok(inventory)
}

impl Inventory {
    pub(crate) fn is_empty(&self) -> bool {
        self.modules.is_empty() && self.evidence.is_empty()
    }
    pub(crate) fn plan(self, sources: &[SourceModule]) -> Result<Option<ResourcePlan>> {
        if self.modules.is_empty() {
            return Ok(None);
        }
        let mut plan = ResourcePlan::from_request(
            Request {
                schema_version: 1,
                modules: self.modules,
            },
            sources,
        )?;
        plan.evidence = self.evidence;
        Ok(Some(plan))
    }
}

#[cfg(test)]
#[path = "resources_sdist_tests.rs"]
mod tests;
