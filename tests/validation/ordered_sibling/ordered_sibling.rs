//! 有序同包导入的 HIR 合同。绝不依据被导入模块的末态键集分配绑定。
use crate::{Module, ModuleInfo, Stmt, StmtKind};
use std::sync::Arc;
use ryupy_base::{FileId, Span, TextRange};

#[derive(Debug)]
pub enum Star {
    Legacy(bool),
    Ordered(Box<Site>),
}

// arena FileId 只在当前 SourceDb 内唯一。即使另一个图的所有编号和范围相同，
// 它也不能向本次图转交 HIR。token 只用于隔离试验，不作为模块运行时身份。
pub struct Graph<'a> {
    db: &'a ryupy_base::SourceDb,
    lease: Arc<()>,
}

impl<'a> Graph<'a> {
    #[cfg(feature = "ordered-sibling-contract")]
    pub fn new(db: &'a ryupy_base::SourceDb) -> Self {
        Self { db, lease: Arc::new(()) }
    }

    pub fn owns(&self, site: &Site) -> bool {
        Arc::ptr_eq(&self.lease, &site.lease)
            && self.db.iter().any(|(f, _)| f == site.owner.file)
            && self.db.iter().any(|(f, _)| f == site.source)
    }
}

#[derive(Clone, Debug)]
pub struct Site {
    lease: Arc<()>,
    owner: Span,
    info: ModuleInfo,
    source: FileId,
    member: String,
}

pub(crate) type Sites = rustc_hash::FxHashMap<TextRange, Box<Site>>;

pub fn member_name(name: &str) -> bool {
    name != "__init__"
        && name.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_')
        && name.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_')
}

impl Site {
    pub fn member(&self) -> &str {
        &self.member
    }

    pub fn edge(&self) -> (Span, FileId) {
        (self.owner, self.source)
    }

    pub fn matches(&self, hir: &Module, stmt: &Stmt) -> bool {
        self.owner == Span::new(hir.file, stmt.range)
            && self.info == hir.info
            && self.source != hir.file
            && matches!(&stmt.kind, StmtKind::ImportFrom {
                star_explicit: Some(Star::Ordered(site)),
                relative: Some((1, member)), module, names,
            } if std::ptr::eq(site.as_ref(), self) && names.is_empty() && self.member == *member
                && *module == format!("{}.{member}", self.info.package))
    }
}

// driver 持有不可变的真实来源与完整图；这里只重新核对本文件语法，不能凭范围签发。
// 此 API 即使被直接调用也不能发射产品。无匹配边仍返回原有 E0100。
#[cfg(feature = "ordered-sibling-contract")]
pub(crate) fn sites(
    parsed: &ryupy_syntax::ParsedModule,
    info: &ModuleInfo,
    source: &str,
    graph: &Graph<'_>,
    siblings: &[(String, FileId)],
) -> Sites {
    use ryupy_syntax::ast;
    let db = graph.db;
    let mut sites = Sites::default();
    let package = info.name == info.package;
    let caps = info.instance_capabilities;
    let (fresh, diagnostics) = ryupy_syntax::parse(parsed.file, source);
    if !diagnostics.is_empty()
        || fresh.module != parsed.module
        || !info.instance_globals
        || !info.resolve_file_at_runtime
        || info.stock_thin_functions
        || info.foreign_class_construction
        || info.introspection_profile
        || !member_name(&info.package)
        || caps.provider_namespace
        || caps.entry_namespace
        || caps.aot_class_guards
        || !caps.relative_from_import
        || !caps.ordinary_name_handlers
        || caps.package_globals != package
        || caps.direct_globals != package
        || (package && info.file != "__init__.py")
        || (!package && !info.name.split_once('.').is_some_and(|(parent, child)| {
            parent == info.package && member_name(child) && info.file == format!("{child}.py")
        }))
    {
        return sites;
    }
    // 即使试验调用者提供了同一图中两个有效 ID，也不信任自行拼装的关联。
    // 位置由 SourceDb 的原始路径逐字比对；物理文件和 resolver 只由 driver 核实。
    let Some((_, owner)) = db.iter().find(|(id, _)| *id == parsed.file) else {
        return Sites::default();
    };
    let path = std::path::Path::new(&owner.name);
    let Some(parent) = path.parent() else { return Sites::default() };
    if !path.is_absolute()
        || parent.file_name().and_then(|n| n.to_str()) != Some(info.package.as_str())
        || parent.join(&info.file).to_str() != Some(owner.name.as_str())
        || owner.text != source
    {
        return Sites::default();
    }
    for (i, (name, id)) in siblings.iter().enumerate() {
        if !member_name(name)
            || *id == parsed.file
            || !db.iter().any(|(file, registered)| file == *id
                && parent.join(format!("{name}.py")).to_str() == Some(registered.name.as_str()))
            || format!("{}.{name}", info.package) == info.name
            || siblings[..i].iter().any(|(n, f)| n == name || f == id)
        {
            return Sites::default();
        }
    }
    for stmt in &parsed.module.body {
        let ast::Stmt::ImportFrom(from) = stmt else {
            continue;
        };
        if !from.names.iter().any(|a| a.name.as_str() == "*") {
            continue;
        }
        let Some(member) = from.module.as_ref().map(|m| m.as_str()) else {
            return Sites::default();
        };
        let Some((_, target)) = siblings.iter().find(|(name, _)| name == member) else {
            return Sites::default();
        };
        if from.level != 1
            || !matches!(&from.names[..], [a] if a.name.as_str() == "*" && a.asname.is_none())
            || sites.contains_key(&from.range)
        {
            return Sites::default();
        }
        sites.insert(from.range, Box::new(Site {
            lease: graph.lease.clone(),
            owner: Span::new(parsed.file, from.range),
            info: info.clone(),
            source: *target,
            member: member.to_owned(),
        }));
    }
    sites
}
