//! 冷链接的物理源与路径证明。仅计算直接 from 站点的结构轨迹，不能据此发射或执行代码。
//! 未分析的模块正文可能改变全局对象、引发异常或执行别的导入；运行期仍须独立签收实际代码与身份。
use crate::{
    Session,
    modules::{self, SourceKind, SourceModule},
};
use anyhow::{Context, Result, ensure};
use ryupy_syntax::ast;
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    os::unix::fs::MetadataExt,
    path::Path,
};

mod schedule;
#[cfg(test)]
mod tests;

#[derive(Debug, Serialize)]
pub(crate) struct Origin {
    name: String,
    package: String,
    logical_source: String,
    file_id: u32,
    sha256: String,
    is_package: bool,
    // 由真正的 __init__.py 解析所得，绝非从路径文字假定对象已经存在。
    parent: Option<usize>,
    pub(crate) sites: Vec<Site>,
}
#[derive(Debug, Serialize)]
pub(crate) enum Target {
    Binding, // 本实例已有值的读取和发布，不是模块导入边。
    Source(usize),
    // 只表示磁盘及本次硬源图没找到同名文件；实际注册与键必须稍后由 Runtime 证明。
    NativeRequest(String),
}
#[derive(Debug, Serialize)]
pub(crate) struct Site {
    pub(crate) statement: usize,
    bytes: [usize; 2],
    pub(crate) level: u32,
    pub(crate) raw: Option<String>,
    pub(crate) target: Target,
    pub(crate) names: Vec<(String, String)>,
    // 自包 fromlist 的真实直接文件子项；顺序与重复保留。
    children: Vec<Option<usize>>,
}
/// 输出只含编译期来源与递归加载轨迹；没有执行凭证，不用于启用导入。
#[derive(Debug, Serialize)]
pub struct Origins {
    module_effects_verified: bool,
    runtime_verified: bool,
    pub(crate) root: usize,
    pub(crate) lineage: Vec<usize>,
    pub(crate) occupied: Option<Vec<String>>,
    // 键只在本次真实 resolved SourceModule 图内有效，不是可序列化的代码句柄。
    pub(crate) modules: BTreeMap<usize, Origin>,
    path_events: Vec<schedule::Event>,
}

fn one<'a>(
    sources: &'a [SourceModule],
    names: &BTreeMap<&str, usize>,
    root: &Path,
    name: &str,
    s: &Session,
) -> Result<(usize, &'a SourceModule)> {
    let i = *names.get(name).context("来源不在实际硬模块图内")?;
    let m = &sources[i];
    ensure!(
        m.kind != SourceKind::Entry
            && m.hard
            && !m.candidate
            && m.resource_discovery.is_none()
            && m.catalog.is_none()
            && m.parse_diagnostics.is_empty(),
        "来源域未证明：{name}"
    );
    let mut suffix = std::path::PathBuf::from(name.replace('.', "/"));
    if m.kind == SourceKind::Package {
        suffix.push("__init__.py")
    } else {
        suffix.set_extension("py");
    }
    let actual = &m.resolved_source_path;
    let (resolved, kind) =
        modules::resolve_in(&[root.to_owned()], name).context("实际分支不存在")?;
    let record = s.sources.get(m.parsed.file);
    ensure!(
        actual == &resolved
            && kind == m.kind
            && *actual == root.join(&suffix)
            && *actual == actual.canonicalize()?
            && name == m.name
            && m.package == modules::module_package(name, actual)
            && m.logical_source == format!("modules/{}", suffix.display())
            && *actual == std::path::absolute(&record.name)?,
        "来源路径或角色不一致：{name}"
    );
    let metadata = std::fs::symlink_metadata(actual)?;
    ensure!(
        metadata.is_file()
            && metadata.nlink() == 1
            && std::fs::read(actual)? == m.text.as_bytes()
            && record.text == m.text,
        "来源内容或文件身份不一致：{name}"
    );
    let (fresh, errors) = s.parse_python(m.parsed.file, &m.text)?;
    ensure!(
        errors.is_empty() && fresh.module == m.parsed.module,
        "语法树不属于所选文件：{name}"
    );
    Ok((i, m))
}

/// 从实际项目入口重新加载编译器模块图，严格验证给定根包内每个涉及的源及其真实父包。
/// 目前只描述顶层直接 from；其它语句原样留给未来的初始化器 MIR 效果证明，不将其视作无副作用。
pub fn inspect(entry: &Path, root_name: &str) -> Result<Origins> {
    ensure!(
        !root_name.is_empty() && !root_name.contains(['.', '/', '\\']),
        "需要顶层包名"
    );
    let entry = std::path::absolute(entry)?;
    let root = entry.parent().context("缺少入口目录")?;
    ensure!(entry == entry.canonicalize()?, "入口不是原始源路径");
    let mut sess = Session::default();
    let (sources, entry_idx) = modules::load_build_graph(&mut sess, &entry, &[], true)?;
    ensure!(
        entry_idx == 0 && !sess.diagnostics.has_errors(),
        "加载模块图失败：{}",
        sess.render_diagnostics(false)
    );
    collect(&sources, &sess, root, root_name, false, false, false)
}
pub(crate) fn collect(
    sources: &[SourceModule],
    sess: &Session,
    root: &Path,
    root_name: &str,
    native_requests: bool,
    structural: bool,
    registry: bool,
) -> Result<Origins> {
    let package_fromlist = sess.experimental_origin_package_fromlist.is_some();
    let track_values = package_fromlist
        || sess.experimental_origin_values.is_some()
        || sess.experimental_origin_registry_tree.is_some();
    let mut names = BTreeMap::new();
    let mut file_ids = BTreeSet::new();
    let mut paths = BTreeSet::new();
    for (i, m) in sources.iter().enumerate() {
        ensure!(
            names.insert(m.name.as_str(), i).is_none()
                && file_ids.insert(m.parsed.file)
                && paths.insert(&m.resolved_source_path),
            "源模块或文件 ID 不唯一"
        );
    }
    // 同一个端点无论被多少条站点或祖先路径引用，只读取并解析一次。
    let mut checked = BTreeSet::new();
    let mut get = |name: &str| -> Result<(usize, &SourceModule)> {
        let i = *names.get(name).context("来源不在实际硬模块图内")?;
        if checked.insert(i) {
            one(sources, &names, root, name, sess)?;
        }
        Ok((i, &sources[i]))
    };
    ensure!(
        structural == root_name.contains('.'),
        "限定根和结构祖先选择不一致"
    );
    let mut lineage = Vec::new();
    if structural {
        for (end, _) in root_name.match_indices('.') {
            let (ancestor, a) = get(&root_name[..end])?;
            ensure!(
                a.kind == SourceKind::Package && lineage.len() < 63,
                "祖先不是普通源码包"
            );
            lineage.push(ancestor);
        }
    }
    let (owner, r) = get(root_name)?;
    ensure!(r.kind == SourceKind::Package, "需要根包");
    let mut pending = vec![owner];
    let mut disk_names = None;
    let mut dir_entries = BTreeMap::new();
    let mut modules = BTreeMap::new();
    while let Some(i) = pending.pop() {
        if modules.contains_key(&i) {
            continue;
        }
        ensure!(modules.len() < 1024, "超出来源图预算");
        let (_, m) = get(&sources[i].name)?;
        let parent = if i == owner {
            None
        } else if let Some((p, _)) = m.name.rsplit_once('.') {
            let (j, parent) = get(p)?;
            ensure!(parent.kind == SourceKind::Package, "祖先不是普通源码包");
            pending.push(j);
            Some(j)
        } else {
            None
        };
        let mut sites = Vec::new();
        // 不把名字形状相似的普通赋值全部签成值复制；先在本模块找到可能真正发布过 RHS 的先行站点。
        // 星号只是现场候选，后端仍需目标键确实被写入。无此条件的正文保留原有诊断。
        let mut declared = BTreeSet::<String>::new();
        let mut wildcard = false;
        for (statement, stmt) in m.parsed.module.body.iter().enumerate() {
            if track_values
                && let ast::Stmt::Assign(a) = stmt
                && let Some(names) = ryupy_hir::legacy_star::binding_names(a)
                && (wildcard || declared.contains(&names[0].0))
            {
                declared.extend(names.iter().map(|(_, a)| a.clone()));
                sites.push(Site {
                    statement,
                    bytes: [a.range.start().to_usize(), a.range.end().to_usize()],
                    level: 0,
                    raw: None,
                    target: Target::Binding,
                    names,
                    children: Vec::new(),
                });
                continue;
            }
            let ast::Stmt::ImportFrom(f) = stmt else {
                continue;
            };
            if track_values {
                for alias in &f.names {
                    if alias.name.as_str() == "*" {
                        wildcard = true
                    } else {
                        declared.insert(
                            alias
                                .asname
                                .as_ref()
                                .unwrap_or(&alias.name)
                                .as_str()
                                .to_owned(),
                        );
                    }
                }
            }
            let raw = f.module.as_ref().map(|n| n.as_str());
            let target = ryupy_hir::imports::absolute_module(raw, f.level, &m.package)
                .context("相对导入越过根")?;
            let resolved = if target == root_name
                || target
                    .strip_prefix(root_name)
                    .is_some_and(|tail| tail.starts_with('.'))
            {
                let (j, _) = get(&target)?;
                pending.push(j);
                Target::Source(j)
            } else {
                ensure!(
                    native_requests
                        && f.level == 0
                        && (!target.contains('.')
                            || (registry
                                && (target.split('.').count() == 2
                                    || ((package_fromlist
                                        || sess.experimental_origin_registry_tree.is_some())
                                        && target.split('.').count() <= 64))))
                        && f.names.iter().all(|a| a.name.as_str() != "*")
                        && !names.contains_key(target.as_str())
                        && modules::resolve_in(&[root.to_owned()], &target).is_none(),
                    "站点引用根外源：{target}"
                );
                // 查实际搜索根而非按模块名猜标准库；即使是命名空间、断链或本地扩展也不抢占。
                if disk_names.is_none() {
                    let mut seen = BTreeSet::new();
                    for entry in std::fs::read_dir(root)? {
                        let file = entry?.file_name();
                        let bytes = file.as_encoded_bytes();
                        let head = bytes.split(|c| *c == b'.').next().unwrap_or_default();
                        if head.len() == bytes.len()
                            || [b".py".as_slice(), b".pyc", b".pyw", b".so", b".pyd"]
                                .iter()
                                .any(|ext| bytes.ends_with(ext))
                        {
                            seen.insert(head.to_vec());
                        }
                    }
                    disk_names = Some(seen);
                }
                ensure!(
                    !disk_names.as_ref().is_some_and(
                        |d| d.contains(target.split('.').next().unwrap_or_default().as_bytes())
                    ),
                    "存在同名搜索候选：{target}"
                );
                Target::NativeRequest(target)
            };
            let mut children = Vec::new();
            if let Target::Source(up) = resolved
                && sources[up].kind == SourceKind::Package
                && (package_fromlist
                    || ((up == i
                        || ((sess.experimental_origin_parents.is_some() || track_values)
                            && m.name.starts_with(&(sources[up].name.clone() + "."))))
                        && raw.is_none()
                        && f.level > 0))
                && f.names.iter().all(|n| n.name.as_str() != "*")
            {
                let parent = &sources[up];
                let dir = parent.resolved_source_path.parent().context("无包目录")?;
                let entries = match dir_entries.entry(up) {
                    std::collections::btree_map::Entry::Occupied(e) => e.into_mut(),
                    std::collections::btree_map::Entry::Vacant(e) => e.insert(
                        crate::default_package_globals::child_directory(dir)
                            .context("包目录扫描不完整")?,
                    ),
                };
                for alias in &f.names {
                    let key = alias.name.as_str();
                    let full = format!("{}.{}", parent.name, key);
                    if (package_fromlist || up != i) && !names.contains_key(full.as_str()) {
                        // 没有真实编译来源的键至多作为已发布属性读取；绝不推导文件或放行发现。
                        children.push(None);
                        continue;
                    }
                    let (j, child) = get(&full)
                        .with_context(|| format!("自包 fromlist 无唯一已编译硬源：{full}"))?;
                    let spelling = if child.kind == SourceKind::Package {
                        key.to_owned()
                    } else {
                        format!("{key}.py")
                    };
                    // 仅普通 .pyi 声明文件不是运行时源；自定义 finder 仍由实际加载事务拒绝。
                    // 不用后缀推断正授权：真实 .py 或包身份已经由 get/one 独立核验。
                    let stub = format!("{key}.pyi");
                    let harmless = entries.contains(&stub)
                        && std::fs::symlink_metadata(dir.join(&stub))
                            .is_ok_and(|meta| meta.is_file());
                    let mut alternatives = entries
                        .iter()
                        .filter(|v| v.split('.').next() == Some(key) && !(harmless && **v == stub));
                    ensure!(
                        alternatives.next() == Some(&spelling) && alternatives.next().is_none(),
                        "自包子项有其他运行时搜索候选：{full}"
                    );
                    pending.push(j);
                    children.push(Some(j));
                }
            }
            let aliases = f
                .names
                .iter()
                .map(|a| {
                    let n = a.name.as_str();
                    (
                        n.to_owned(),
                        a.asname.as_ref().map_or(n, |n| n.as_str()).to_owned(),
                    )
                })
                .collect();
            sites.push(Site {
                statement,
                bytes: [f.range.start().to_usize(), f.range.end().to_usize()],
                level: f.level,
                raw: raw.map(str::to_owned),
                target: resolved,
                children,
                names: aliases,
            });
        }
        modules.insert(
            i,
            Origin {
                name: m.name.clone(),
                package: m.package.clone(),
                logical_source: m.logical_source.clone(),
                file_id: m.parsed.file.into_raw().into_u32(),
                is_package: m.kind == SourceKind::Package,
                sha256: format!("{:x}", Sha256::digest(m.text.as_bytes())),
                parent,
                sites,
            },
        );
    }
    let path_events = schedule::build(owner, &modules, package_fromlist)?;
    Ok(Origins {
        module_effects_verified: false,
        runtime_verified: false,
        root: owner,
        occupied: if registry {
            let names: Vec<_> = disk_names
                .unwrap_or_default()
                .into_iter()
                .filter_map(|v| String::from_utf8(v).ok())
                .filter(|v| {
                    !v.is_empty()
                        && !v.as_bytes()[0].is_ascii_digit()
                        && v.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_')
                })
                .collect();
            ensure!(
                names.len() <= 8192 && names.iter().map(String::len).sum::<usize>() <= 65536,
                "项目顶层候选名称超限"
            );
            Some(names)
        } else {
            None
        },
        lineage,
        modules,
        path_events,
    })
}
