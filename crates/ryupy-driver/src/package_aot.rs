//! Linux 单包 AOT。只认可已读入本次硬图、资源清单和最终链接中的同一源码身份。
use super::*;
use crate::module_environments::ModuleEnvironmentPolicy;
use crate::resources::{PREFIX, ResourcePlan};
use anyhow::{Context, ensure};
use ryupy_mir::ModuleLocation;
use ryupy_syntax::ast;
use ryupy_syntax::ast::visitor::{Visitor, walk_expr, walk_stmt};
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

pub(super) fn check(
    s: &Session,
    g: &[SourceModule],
    entry: usize,
    aot: bool,
    resources: bool,
    roots: &[PathBuf],
) -> Result<()> {
    ensure!(
        cfg!(target_os = "linux")
            && aot
            && resources
            && roots.len() == 1
            && entry == 0
            && s.instance_modules.len() == 1
            && Session::valid_package_selection(&s.instance_modules)
            && s.module_environment_policy == ModuleEnvironmentPolicy::ExplicitOnly
            && !s.detached_onefile
            && !s.fixed_binding_build
            && !s.instance_direct_globals
            && !s.experimental_package_globals
            && !s.experimental_stock_module_namespaces
            && !s.experimental_stock_thin_functions
            && !s.cpython_entry
            && s.cpython_provider.is_none()
            && s.cpython_provider_state.plan.is_none()
            && s.cpython_dynamic_modules.is_empty()
            && s.cpython_modules.is_empty()
            && s.cpython_native_components.is_none()
            && s.bundle_data.is_none()
            && s.native_locales.is_none()
            && s.distribution_metadata.is_none()
            && !s.trace_product_v1
            && s.include_modules.is_empty(),
        "需要 Linux 单根纯原生、显式单包和资源清单"
    );
    let target = &s.instance_modules[0];
    ensure!(
        !target.contains('.')
            && target != "__main__"
            && g.iter()
                .any(|m| m.kind == SourceKind::Package && m.name == *target && m.name == m.package),
        "未找到已声明的顶层包"
    );
    Ok(())
}

struct Owner {
    name: String,
    path: PathBuf,
    kind: SourceKind,
    package: String,
    location: ModuleLocation,
}

impl Owner {
    fn owns(&self, m: &SourceModule) -> bool {
        self.name == m.name
            && self.path == m.resolved_source_path
            && self.kind == m.kind
            && self.package == m.package
    }
}

// 不是可转授给任意模块的布尔开关。
pub(super) struct Proof {
    owners: Vec<Owner>,
}

impl Proof {
    pub(super) fn selects(&self, index: usize, m: &SourceModule) -> bool {
        m.kind == SourceKind::Package && self.owners.get(index).is_some_and(|o| o.owns(m))
    }

    pub(super) fn matches(&self, index: usize, m: &SourceModule, loc: &ModuleLocation) -> bool {
        self.owners
            .get(index)
            .is_some_and(|o| o.owns(m) && &o.location == loc)
    }
}

fn relative_source(m: &SourceModule, target: &str, is_entry: bool) -> Result<String> {
    match m.kind {
        SourceKind::Entry => {
            ensure!(is_entry, "入口重复");
            Ok(m.file.clone())
        }
        SourceKind::Package => {
            ensure!(m.name == target && m.package == target, "包身份错误");
            Ok(format!("{target}/__init__.py"))
        }
        SourceKind::ModuleFile => {
            ensure!(
                m.package == target
                    && m.name
                        .rsplit_once('.')
                        .is_some_and(|(parent, child)| parent == target && child != "__init__"),
                "仅允许包的直接普通子模块"
            );
            Ok(format!("{}.py", m.name.replace('.', "/")))
        }
    }
}

pub(super) fn freeze(
    s: &Session,
    g: &[SourceModule],
    entry: usize,
    plan: Option<&ResourcePlan>,
) -> Result<Proof> {
    let p = plan.context("缺少显式包资源")?;
    ensure!(
        p.declared
            && p.automatic.is_none()
            && p.locations.len() + 1 == g.len()
            && p.claims.is_empty()
            && p.selected.len() == p.locations.len()
            && p.source_files.len() == g.len()
            && p.source_bytes.len() == g.len(),
        "只接受完整闭图的元数据锚点，不发布额外资源"
    );
    let main = g.get(entry).context("缺少入口")?;
    ensure!(
        main.kind == SourceKind::Entry && main.name == "__main__" && main.package.is_empty(),
        "入口身份"
    );
    let root = main.resolved_source_path.parent().context("入口根")?;
    ensure!(root.canonicalize()? == root, "入口根含链接或非规范路径");
    let [target] = s.instance_modules.as_slice() else {
        anyhow::bail!("只允许一个包")
    };
    let mut seen = BTreeSet::new();
    let mut owners = Vec::new();
    for (i, m) in g.iter().enumerate() {
        ensure!(
            m.hard
                && !m.candidate
                && m.catalog.is_none()
                && m.resource_discovery.is_none()
                && m.parse_diagnostics.is_empty()
                && seen.insert(&m.name),
            "非硬来源或重复模块 {}",
            m.name
        );
        let relative = relative_source(m, target, i == entry)?;
        let path = root.join(&relative);
        ensure!(
            Path::new(&relative)
                .components()
                .all(|c| matches!(c, std::path::Component::Normal(_)))
                && path == m.resolved_source_path
                && path.canonicalize()? == path
                && path.file_name().and_then(|n| n.to_str()) == Some(m.file.as_str())
                && p.source_files[i] == path
                && p.source_bytes[i].as_slice() == m.text.as_bytes(),
            "模块来源不具备唯一规范属主 {}",
            m.name
        );
        let meta = crate::manifest_files::plain_metadata(&path)?;
        ensure!(meta.is_file(), "非文件来源");
        #[cfg(target_os = "linux")]
        {
            use std::os::unix::fs::MetadataExt;
            ensure!(meta.nlink() == 1, "拒绝多重硬链接来源");
        }
        ensure!(
            m.logical_source == crate::modules::logical_source(&m.name, &m.file, m.kind),
            "虚拟源码属主"
        );
        let location = if i == entry {
            ModuleLocation::LegacyDiagnostic
        } else {
            let expected = format!("{PREFIX}modules/{relative}");
            ensure!(
                p.selected.contains(&i)
                    && p.locations.iter().any(|l| {
                        l.module_id as usize == i
                            && l.module_name == m.name
                            && l.kind == "executable_relative"
                            && l.relative_file == expected
                    }),
                "模块 {} 锚点不匹配",
                m.name
            );
            ModuleLocation::ExecutableRelative(expected)
        };
        let mut scan = Scan {
            graph: g,
            module: m,
            target,
            ok: true,
            depth: 0,
        };
        for stmt in &m.parsed.module.body {
            scan.visit_stmt(stmt);
        }
        ensure!(
            scan.ok,
            "模块 {} 仅允许图内静态导入、普通函数与简单值操作",
            m.name
        );
        owners.push(Owner {
            name: m.name.clone(),
            path,
            kind: m.kind,
            package: m.package.clone(),
            location,
        });
    }
    ensure!(
        owners.iter().any(|o| o.kind == SourceKind::Package),
        "缺少选定包"
    );
    Ok(Proof { owners })
}

// collect_all_imports 省略星号和无法绝对化的相对边，须另查完整 AST，包括不可达分支。
struct Scan<'a> {
    graph: &'a [SourceModule],
    module: &'a SourceModule,
    target: &'a str,
    ok: bool,
    depth: usize,
}

impl Scan<'_> {
    fn allowed_call(&self, expr: &ast::Expr) -> bool {
        match expr {
            ast::Expr::Name(n) => n.id.as_str() == "print",
            ast::Expr::Attribute(a) => {
                a.attr.as_str() == "endswith" || (
                    self.module.kind == SourceKind::Entry
                    && matches!(a.value.as_ref(), ast::Expr::Name(n) if n.id.as_str() == self.target)
                    && self.graph.iter().any(|m| m.kind == SourceKind::Package
                        && m.parsed.module.body.iter().any(|stmt| {
                            matches!(stmt, ast::Stmt::FunctionDef(d) if d.name.as_str() == a.attr.as_str())
                        }))
                )
            }
            _ => false,
        }
    }
}

impl<'a> Visitor<'a> for Scan<'_> {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        self.ok &= match stmt {
            ast::Stmt::Import(i) => {
                self.depth == 0
                    && self.module.kind == SourceKind::Entry
                    && i.names
                        .iter()
                        .all(|a| a.asname.is_none() && a.name.as_str() == self.target)
            }
            ast::Stmt::ImportFrom(i) => {
                self.depth == 0
                    && self.module.kind == SourceKind::Package
                    && i.level == 1
                    && i.module.is_none()
                    && i.names.iter().all(|a| {
                        a.asname.is_none()
                            && !a.name.starts_with("__")
                            && a.name.as_str() != "*"
                            && self.graph.iter().any(|m| {
                                m.kind == SourceKind::ModuleFile
                                    && m.name == format!("{}.{}", self.target, a.name.as_str())
                            })
                    })
            }
            ast::Stmt::FunctionDef(d) => {
                self.depth == 0
                    && self.module.kind == SourceKind::Package
                    && !d.name.starts_with("__")
                    && !d.is_async
                    && d.decorator_list.is_empty()
                    && d.type_params.is_none()
                    && d.returns.is_none()
                    && d.parameters.vararg.is_none()
                    && d.parameters.kwarg.is_none()
                    && d.parameters.iter().all(|p| p.annotation().is_none())
            }
            ast::Stmt::If(_) | ast::Stmt::Return(_) | ast::Stmt::Expr(_) | ast::Stmt::Assign(_) => {
                true
            }
            _ => false,
        };
        self.depth += 1;
        walk_stmt(self, stmt);
        self.depth -= 1;
    }

    fn visit_expr(&mut self, e: &'a ast::Expr) {
        self.ok &= match e {
            ast::Expr::Call(c) => self.allowed_call(&c.func),
            ast::Expr::Name(n) => {
                !n.id.starts_with("__")
                    && !matches!(
                        n.id.as_str(),
                        "eval"
                            | "exec"
                            | "globals"
                            | "locals"
                            | "vars"
                            | "getattr"
                            | "setattr"
                            | "delattr"
                            | "open"
                            | "dir"
                            | "compile"
                    )
            }
            ast::Expr::Attribute(a) => {
                (!a.attr.starts_with("__")
                    || matches!(
                        a.attr.as_str(),
                        "__name__" | "__package__" | "__file__" | "__path__"
                    ))
                    && matches!(a.ctx, ast::ExprContext::Load)
            }
            ast::Expr::BinOp(_)
            | ast::Expr::BoolOp(_)
            | ast::Expr::Compare(_)
            | ast::Expr::StringLiteral(_)
            | ast::Expr::NumberLiteral(_) => true,
            _ => false,
        };
        walk_expr(self, e);
    }
}

#[cfg(test)]
#[path = "package_aot_tests.rs"]
mod tests;
