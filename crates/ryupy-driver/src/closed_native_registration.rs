//! 有限数值/列表硬源图的静态注册根实验；拒未知，非通用Python可达性分析或沙箱。
use crate::{
    Session,
    modules::{self, SourceKind, SourceModule},
};
use anyhow::{Context, Result, ensure};
use ryupy_mir::{
    ClosedGraphEdge, ClosedGraphNode, ClosedGraphTarget, ClosedNativeRegistrationPlan,
    ClosedNativeRoots,
};
use ryupy_syntax::ast::{
    self,
    visitor::{Visitor, walk_expr, walk_stmt},
};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

pub(crate) enum Proof {
    Single(ClosedNativeRoots),
    Graph(ClosedNativeRoots, Vec<ClosedGraphNode>),
    Package(PackageSourceProof),
}
impl Proof {
    pub(crate) fn finish(
        self,
        linked: &ryupy_mir::LinkedProgram,
        sources: &[SourceModule],
        resources_absent: bool,
    ) -> Result<ClosedNativeRegistrationPlan> {
        ensure!(resources_absent, "静态原生注册根：实际资源计划不为空");
        match self {
            Self::Package(proof) => return proof.finish(linked, sources),
            Self::Single(roots) => ClosedNativeRegistrationPlan::check_linked_source(roots, linked),
            Self::Graph(roots, nodes) => {
                ensure!(
                    nodes.len() == sources.len()
                        && nodes.iter().zip(sources).all(|(node, src)| {
                            node.name == src.name
                                && node.file == src.file
                                && node.logical == src.logical_source
                                && node.source_sha256
                                    == format!("{:x}", Sha256::digest(src.text.as_bytes()))
                        }),
                    "静态原生注册根：实际编译源身份或字节发生变化"
                );
                ClosedNativeRegistrationPlan::check_linked_graph(roots, nodes, linked)
            }
        }
        .map_err(anyhow::Error::msg)
    }
}

pub(crate) fn freeze(
    sess: &Session,
    sources: &[SourceModule],
    entry: usize,
    roots: &[PathBuf],
    search_paths: &[PathBuf],
    aot: bool,
    resource_request: Option<&Path>,
) -> Result<Option<Proof>> {
    if !sess.experimental_closed_native_registration
        && !sess.experimental_closed_native_package_registration
    {
        return Ok(None);
    }
    #[cfg(feature = "native-forward")]
    ensure!(
        sess.frozen_forward_bank.is_none(),
        "静态原生注册根：不接受forward实验"
    );
    #[cfg(feature = "native-text-abi")]
    ensure!(
        !sess.experimental_native_text_abi,
        "静态原生注册根：不接受外部ABI实验"
    );
    ensure!(
        aot && !sess.legacy_onefile_layout
            && !sess.detached_onefile
            && resource_request.is_none()
            && search_paths.is_empty()
            && roots.len() == 1
            && sess.include_modules.is_empty()
            && !sess.fixed_binding_build
            && sess.cpython_provider.is_none()
            && sess.cpython_provider_state.plan.is_none()
            && !sess.cpython_entry
            && sess.cpython_modules.is_empty()
            && sess.cpython_dynamic_modules.is_empty()
            && sess.cpython_native_components.is_none()
            && sess.bundle_data.is_none()
            && sess.native_locales.is_none()
            && sess.distribution_metadata.is_none()
            && !sess.require_cil_import_plan
            && !sess.omit_compiled_sources
            && !sess.trace_product_v1
            && sess.instance_modules.is_empty()
            && !sess.instance_direct_globals
            && !sess.experimental_package_globals
            && !sess.native_aot_package
            && !sess.experimental_stock_module_namespaces
            && !sess.experimental_stock_thin_functions
            && !sess.experimental_instance_star_overlap
            && sess.experimental_instance_star_source.is_none()
            && sess.experimental_instance_star_plan.is_none()
            && !sess.experimental_direct_accumulator
            && !sess.experimental_records_increment
            && !sess.experimental_foreach_accumulator
            && !sess.experimental_leaf_inline
            && !sess.diagnostic_scalar_slp
            && !sess.experimental_packed_slp,
        "静态原生注册根：仅支持无provider/绑定/资源/并行实验的单硬源直接目录AOT"
    );
    if sess.experimental_closed_native_package_registration {
        ensure!(
            !sess.experimental_closed_native_registration
                && sess.module_environment_policy == crate::ModuleEnvironmentPolicy::CatalogOnly,
            "显式包静态注册根：保持已证普通父子硬源域，不接受旧profile或其它module authority"
        );
        return PackageSourceProof::freeze(sources, entry, roots).map(|p| Some(Proof::Package(p)));
    }
    if sources.len() > 1 {
        return freeze_graph(sources, entry, roots).map(Some);
    }
    ensure!(
        sources.len() == 1 && entry == 0,
        "静态原生注册根：实际来源不唯一（含本地遮蔽或候选）"
    );
    let source = &sources[entry];
    ensure!(
        source.hard
            && !source.candidate
            && source.catalog.is_none()
            && source.resource_discovery.is_none()
            && source.parse_diagnostics.is_empty()
            && source.kind == SourceKind::Entry
            && source.name == "__main__"
            && source.package.is_empty()
            && source.logical_source == format!("entry/{}", source.file),
        "静态原生注册根：真实入口owner不符合合同"
    );
    let body = &source.parsed.module.body;
    let imports = ryupy_hir::imports::collect_all_imports(body, "");
    let math = !imports.is_empty();
    if math {
        ensure!(
            imports.len() == 1
                && imports[0].module == "math"
                && imports[0].bind == "math"
                && imports[0].name.is_none()
                && !imports[0].bind_root
                && modules::resolve_in(roots, "math").is_none(),
            "静态原生注册根：未知导入或真实同名源码遮蔽"
        );
    }
    let mut functions = BTreeSet::new();
    for stmt in body {
        if let ast::Stmt::FunctionDef(f) = stmt {
            ensure!(
                !reserved(f.name.as_str()) && functions.insert(f.name.as_str().to_owned()),
                "静态原生注册根：重复或保留名函数"
            );
        }
    }
    let mut scan = Scan {
        functions,
        graph: None,
        all_metadata: false,
        math,
        imports: 0,
        depth: 0,
        valid: true,
    };
    for stmt in body {
        scan.visit_stmt(stmt);
    }
    ensure!(
        scan.valid && scan.imports == if math { 1 } else { 0 },
        "静态原生注册根：不在已证的数值、列表与普通直调源码域（未知、别名、反射或外部文件能力）"
    );
    Ok(Some(Proof::Single(if math {
        ClosedNativeRoots::CoreMath
    } else {
        ClosedNativeRoots::Core
    })))
}

fn freeze_graph(sources: &[SourceModule], entry: usize, roots: &[PathBuf]) -> Result<Proof> {
    ensure!(
        entry == 0 && sources.len() <= 256,
        "静态原生注册根：多硬源入口或来源预算不符"
    );
    let cwd = std::env::current_dir()?;
    let mut by_name = BTreeMap::new();
    let mut functions = Vec::new();
    for (i, src) in sources.iter().enumerate() {
        let flat_name = !src.name.is_empty()
            && src.name.bytes().enumerate().all(|(n, b)| {
                if n == 0 {
                    b.is_ascii_alphabetic() || b == b'_'
                } else {
                    b.is_ascii_alphanumeric() || b == b'_'
                }
            });
        ensure!(
            src.hard
                && !src.candidate
                && src.catalog.is_none()
                && src.resource_discovery.is_none()
                && src.parse_diagnostics.is_empty()
                && src.package.is_empty()
                && flat_name
                && if i == entry {
                    src.kind == SourceKind::Entry && src.name == "__main__"
                } else {
                    src.kind == SourceKind::ModuleFile
                        && !reserved(&src.name)
                        && !crate::source_probe::runtime_registered_name(&src.name)
                        && modules::resolve_in(roots, &src.name).is_some_and(|(path, kind)| {
                            (if path.is_absolute() {
                                path
                            } else {
                                cwd.join(path)
                            }) == src.resolved_source_path
                                && kind == src.kind
                        })
                },
            "静态原生注册根：实际多硬源owner不符合合同（包、候选、遮蔽或未知来源）: {}",
            src.name
        );
        ensure!(
            by_name.insert(src.name.clone(), i).is_none(),
            "静态原生注册根：多硬源身份重复"
        );
        let mut names = BTreeSet::new();
        for stmt in &src.parsed.module.body {
            if let ast::Stmt::FunctionDef(f) = stmt {
                ensure!(
                    !reserved(f.name.as_str()) && names.insert(f.name.as_str().to_owned()),
                    "静态原生注册根：重复或保留名函数"
                );
            }
        }
        functions.push(names);
    }
    let mut nodes = Vec::new();
    let mut math_root = false;
    for (i, src) in sources.iter().enumerate() {
        let requests = ryupy_hir::imports::collect_all_imports(&src.parsed.module.body, "");
        let mut edges = Vec::new();
        let mut bindings = BTreeMap::new();
        let mut math = false;
        for req in &requests {
            ensure!(
                req.module == req.bind
                    && req.name.is_none()
                    && !req.bind_root
                    && !functions[i].contains(&req.bind),
                "静态原生注册根：多硬源未知导入、别名或函数遮蔽: {} → {}",
                src.name,
                req.module
            );
            let (target, members) = if req.module == "math" {
                ensure!(
                    modules::resolve_in(roots, "math").is_none() && !math,
                    "静态原生注册根：math真实同名源码遮蔽或重复绑定"
                );
                math_root = true;
                math = true;
                (ClosedGraphTarget::Math, BTreeSet::new())
            } else if let Some(&target) = by_name.get(&req.module) {
                ensure!(
                    target != entry && target != i,
                    "静态原生注册根：多硬源自导入或入口导入"
                );
                (
                    ClosedGraphTarget::Source(target as u32),
                    functions[target].clone(),
                )
            } else {
                anyhow::bail!(
                    "静态原生注册根：多硬源未知native/源码导入: {} → {}",
                    src.name,
                    req.module
                );
            };
            ensure!(
                bindings.insert(req.bind.clone(), members).is_none(),
                "静态原生注册根：多硬源重复导入绑定"
            );
            edges.push(ClosedGraphEdge {
                binding: req.bind.clone(),
                target,
            });
        }
        let mut scan = Scan {
            functions: functions[i].clone(),
            graph: Some(&bindings),
            all_metadata: false,
            math,
            imports: 0,
            depth: 0,
            valid: true,
        };
        for stmt in &src.parsed.module.body {
            scan.visit_stmt(stmt);
        }
        ensure!(
            scan.valid && scan.imports == requests.len(),
            "静态原生注册根：多硬源未知能力（别名、回调、反射、文件、状态观察或未证源码域）: {}",
            src.name
        );
        nodes.push(ClosedGraphNode {
            name: src.name.clone(),
            file: src.file.clone(),
            logical: src.logical_source.clone(),
            source_sha256: format!("{:x}", Sha256::digest(src.text.as_bytes())),
            functions: functions[i].clone(),
            imports: edges,
        });
    }
    let roots = if math_root {
        ClosedNativeRoots::CoreMath
    } else {
        ClosedNativeRoots::Core
    };
    // 在真实链接前也拒绝普通闭图之外的循环、不可达源和错误边。
    ryupy_mir::validate_closed_graph_structure(roots, &nodes).map_err(anyhow::Error::msg)?;
    Ok(Proof::Graph(roots, nodes))
}

// Python内建由实际HIR解析表确认；补充特殊内建槽与未支持动态请求的名字。
// 不能将这些值保存/覆盖后经动态调用或默认fallback获得模块、反射、文件权限。
fn reserved(name: &str) -> bool {
    name == "math"
        || name.starts_with("__")
        || ryupy_hir::known_builtin_name(name)
        || matches!(
            name,
            "globals"
                | "exec"
                | "eval"
                | "compile"
                | "breakpoint"
                | "help"
                | "license"
                | "copyright"
                | "credits"
                | "aiter"
                | "anext"
                | "memoryview"
                | "sys"
                | "builtins"
                | "importlib"
                | "inspect"
                | "sqlite3"
                | "os"
        )
}

struct Scan<'a> {
    functions: BTreeSet<String>,
    graph: Option<&'a BTreeMap<String, BTreeSet<String>>>,
    all_metadata: bool,
    math: bool,
    imports: usize,
    depth: usize,
    valid: bool,
}
impl Scan<'_> {
    fn variable(&self, name: &str) -> bool {
        !reserved(name)
            && !self.functions.contains(name)
            && self
                .graph
                .is_none_or(|bindings| !bindings.contains_key(name))
    }
    fn allowed_builtin(&self, name: &str) -> bool {
        ryupy_mir::closed_numeric_builtin(name)
            || (self.graph.is_some() && ryupy_mir::closed_graph_builtin(name))
    }
    fn module_member(&self, expr: &ast::Expr, call: bool) -> bool {
        if self.math_member(expr, call) {
            return true;
        }
        call && matches!(expr, ast::Expr::Attribute(a) if a.ctx == ast::ExprContext::Load
            && matches!(a.value.as_ref(), ast::Expr::Name(n) if n.ctx == ast::ExprContext::Load
                && self.graph.and_then(|g| g.get(n.id.as_str())).is_some_and(|members| members.contains(a.attr.as_str()))))
    }
    fn math_member(&self, expr: &ast::Expr, call: bool) -> bool {
        self.math
            && matches!(expr, ast::Expr::Attribute(a)
            if a.ctx == ast::ExprContext::Load && matches!(a.value.as_ref(), ast::Expr::Name(n)
                if n.ctx == ast::ExprContext::Load && n.id.as_str() == "math")
                && if call { ryupy_mir::closed_math_function(a.attr.as_str()) }
                   else { ryupy_mir::closed_math_constant(a.attr.as_str()) })
    }
}

impl<'a> Visitor<'a> for Scan<'_> {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        match stmt {
            ast::Stmt::Import(i) => {
                self.valid &= self.depth == 0
                    && i.names.len() == 1
                    && i.names[0].asname.is_none()
                    && if let Some(bindings) = self.graph {
                        bindings.contains_key(i.names[0].name.as_str())
                    } else {
                        self.math && i.names[0].name.as_str() == "math"
                    };
                self.imports += 1;
                return;
            }
            ast::Stmt::FunctionDef(d) => {
                self.valid &= self.depth == 0
                    && !d.is_async
                    && d.decorator_list.is_empty()
                    && d.type_params.is_none()
                    && d.returns.is_none()
                    && d.parameters.vararg.is_none()
                    && d.parameters.kwarg.is_none()
                    && d.parameters
                        .iter()
                        .all(|p| p.annotation().is_none() && self.variable(p.name().as_str()))
                    && d.parameters
                        .posonlyargs
                        .iter()
                        .chain(&d.parameters.args)
                        .chain(&d.parameters.kwonlyargs)
                        .all(|p| p.default.is_none());
                self.depth += 1;
                for child in &d.body {
                    self.visit_stmt(child);
                }
                self.depth -= 1;
                return;
            }
            ast::Stmt::Assign(a)
                if self.graph.is_some()
                    && self.depth == 0
                    && a.targets.len() == 1
                    && matches!(&a.targets[0], ast::Expr::Name(n) if n.id.as_str() == "__all__") =>
            {
                // 无星号/模块对象逃逸的闭图中，仅纯字面量函数导出表不扩大能力。
                let values = match a.value.as_ref() {
                    ast::Expr::List(v) => &v.elts,
                    ast::Expr::Tuple(v) => &v.elts,
                    _ => {
                        self.valid = false;
                        return;
                    }
                };
                self.valid &= !self.all_metadata && values.iter().all(|v| matches!(v, ast::Expr::StringLiteral(s) if self.functions.contains(s.value.to_str())));
                self.all_metadata = true;
                return;
            }
            ast::Stmt::Assign(_)
            | ast::Stmt::AugAssign(_)
            | ast::Stmt::Expr(_)
            | ast::Stmt::If(_)
            | ast::Stmt::While(_)
            | ast::Stmt::Return(_)
            | ast::Stmt::Break(_)
            | ast::Stmt::Continue(_)
            | ast::Stmt::Pass(_) => {}
            ast::Stmt::For(s) => self.valid &= !s.is_async,
            _ => {
                self.valid = false;
                return;
            }
        }
        self.depth += 1;
        walk_stmt(self, stmt);
        self.depth -= 1;
    }

    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        match expr {
            ast::Expr::Call(c) => {
                self.valid &= match c.func.as_ref() {
                    ast::Expr::Name(n) => {
                        n.ctx == ast::ExprContext::Load
                            && (self.functions.contains(n.id.as_str())
                                || self.allowed_builtin(n.id.as_str()))
                    }
                    target => self.module_member(target, true),
                };
                self.valid &= c.arguments.keywords.is_empty();
                // 不遍历callee作为普通值；只认可这里已验证的真实直接调用语法。
                for arg in &c.arguments.args {
                    self.visit_expr(arg);
                }
                return;
            }
            ast::Expr::Attribute(_) => {
                self.valid &= self.math_member(expr, false);
                return;
            }
            ast::Expr::Name(n) => {
                self.valid &= self.variable(n.id.as_str())
                    && matches!(n.ctx, ast::ExprContext::Load | ast::ExprContext::Store)
            }
            ast::Expr::NumberLiteral(n) => {
                self.valid &= matches!(n.value, ast::Number::Int(_) | ast::Number::Float(_))
            }
            ast::Expr::StringLiteral(_)
            | ast::Expr::BooleanLiteral(_)
            | ast::Expr::NoneLiteral(_)
            | ast::Expr::List(_)
            | ast::Expr::Tuple(_)
            | ast::Expr::Subscript(_)
            | ast::Expr::BinOp(_)
            | ast::Expr::UnaryOp(_)
            | ast::Expr::BoolOp(_)
            | ast::Expr::Compare(_) => {}
            _ => {
                self.valid = false;
                return;
            }
        }
        walk_expr(self, expr);
    }
}

#[cfg(test)]
#[path = "closed_graph_tests.rs"]
mod closed_graph_tests;

// Source half: exact hard owner, real parser requests and resolver absence.
// Linked effect and publication proof is independently re-run by MIR/codegen.
type ImportRequest = (String, Option<String>, bool);
pub(crate) struct PackageSourceProof {
    owners: Vec<ryupy_mir::ClosedPackageOwner>,
    requests: Vec<Vec<ImportRequest>>,
    absent: BTreeSet<String>,
    runtime_sha256: String,
}
fn package_name_ok(name: &str) -> bool {
    !name.is_empty()
        && name.split('.').all(|p| {
            !p.is_empty()
                && p.bytes().enumerate().all(|(i, b)| {
                    if i == 0 {
                        b.is_ascii_alphabetic() || b == b'_'
                    } else {
                        b.is_ascii_alphanumeric() || b == b'_'
                    }
                })
        })
}
fn summary(source: &SourceModule) -> ryupy_mir::ClosedPackageOwner {
    ryupy_mir::ClosedPackageOwner {
        name: source.name.clone(),
        file: source.file.clone(),
        package: source.package.clone(),
        is_package: source.kind == SourceKind::Package,
        logical_source: source.logical_source.clone(),
        source_sha256: format!("{:x}", Sha256::digest(source.text.as_bytes())),
    }
}
impl PackageSourceProof {
    fn freeze(sources: &[SourceModule], entry: usize, roots: &[PathBuf]) -> Result<Self> {
        let cert = crate::closed_registry_certificate::require()?;
        ensure!(
            entry == 0 && (2..=256).contains(&sources.len()) && roots.len() == 1,
            "显式包静态注册根：硬源入口或预算不符"
        );
        let cwd = std::env::current_dir()?;
        let mut names = BTreeMap::new();
        let mut owners = Vec::new();
        let mut requests = Vec::new();
        for (i, src) in sources.iter().enumerate() {
            ensure!(
                src.hard
                    && !src.candidate
                    && src.catalog.is_none()
                    && src.resource_discovery.is_none()
                    && src.parse_diagnostics.is_empty()
                    && package_name_ok(&src.name)
                    && src.logical_source
                        == modules::logical_source(&src.name, &src.file, src.kind),
                "显式包静态注册根：未认证硬源码来源 {}",
                src.name
            );
            if i == entry {
                ensure!(
                    src.kind == SourceKind::Entry
                        && src.name == "__main__"
                        && src.package.is_empty(),
                    "显式包静态注册根：实际入口错误"
                );
            } else {
                ensure!(
                    src.kind != SourceKind::Entry
                        && !crate::source_probe::runtime_registered_name(&src.name)
                        && !ryupy_mir::CLOSED_PACKAGE_NATIVE_NAMES.contains(&src.name.as_str())
                        && modules::resolve_in(roots, &src.name).is_some_and(
                            |(path, kind)| (if path.is_absolute() {
                                path
                            } else {
                                cwd.join(path)
                            }) == src.resolved_source_path
                                && kind == src.kind
                        ),
                    "显式包静态注册根：实际源码遮蔽或resolver身份不符 {}",
                    src.name
                );
            }
            ensure!(
                names.insert(src.name.clone(), i).is_none(),
                "显式包静态注册根：重复源码名字"
            );
            owners.push(summary(src));
            requests.push(
                ryupy_hir::imports::collect_all_imports(&src.parsed.module.body, &src.package)
                    .into_iter()
                    .map(|r| (r.module, r.name, r.bind_root))
                    .collect::<Vec<_>>(),
            );
        }
        let mut absent = BTreeSet::new();
        let is_native = |n: &str| ryupy_mir::CLOSED_PACKAGE_NATIVE_NAMES.contains(&n);
        for reqs in &requests {
            for (module, member, _) in reqs {
                ensure!(
                    package_name_ok(module)
                        && member
                            .as_ref()
                            .is_none_or(|n| package_name_ok(n) && !n.contains('.')),
                    "显式包静态注册根：未知Python导入身份"
                );
                let mut objects = vec![module.clone()];
                for (i, _) in module.match_indices('.') {
                    objects.push(module[..i].to_owned());
                }
                if let Some(n) = member {
                    let child = format!("{module}.{n}");
                    if modules::resolve_in(roots, &child).is_some()
                        || names.contains_key(&child)
                        || is_native(&child)
                    {
                        objects.push(child);
                    }
                }
                for n in objects {
                    if let Some((path, kind)) = modules::resolve_in(roots, &n) {
                        let i = *names.get(&n).ok_or_else(|| {
                            anyhow::anyhow!("显式包静态注册根：resolver可见但未编译的源码 {n}")
                        })?;
                        ensure!(
                            (if path.is_absolute() {
                                path
                            } else {
                                cwd.join(path)
                            }) == sources[i].resolved_source_path
                                && kind == sources[i].kind,
                            "显式包静态注册根：实际resolver身份变化 {n}"
                        );
                    } else if !names.contains_key(&n) && !is_native(&n) {
                        let root = n.split('.').next().context("空导入根")?;
                        // A registered native root/unknown child is never
                        // asserted absent; MIR conservatively refuses it.
                        if !names.contains_key(root)
                            && !ryupy_mir::CLOSED_PACKAGE_NATIVE_NAMES
                                .iter()
                                .any(|x| *x == root || x.starts_with(&format!("{root}.")))
                            && modules::resolve_in(roots, root).is_none()
                        {
                            absent.insert(root.to_owned());
                        }
                    }
                }
            }
        }
        Ok(Self {
            owners,
            requests,
            absent,
            runtime_sha256: cert.runtime_sha256,
        })
    }
    fn finish(
        self,
        p: &ryupy_mir::LinkedProgram,
        sources: &[SourceModule],
    ) -> Result<ClosedNativeRegistrationPlan> {
        ensure!(
            self.owners.len() == sources.len()
                && sources.iter().map(summary).eq(self.owners.iter().cloned()),
            "显式包静态注册根：实际源码字节或身份变化"
        );
        let cert = crate::closed_registry_certificate::require()?;
        ensure!(
            cert.runtime_sha256 == self.runtime_sha256,
            "显式包静态注册根：编译期间证书身份变化"
        );
        ensure!(
            self.requests.len() == p.source_fn_ranges.len(),
            "显式包静态注册根：真实源码函数分区变化"
        );
        let mut seen = self
            .requests
            .iter()
            .map(|r| vec![false; r.len()])
            .collect::<Vec<_>>();
        use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
        for (fid, f) in p.functions.iter() {
            let owner = p
                .source_fn_ranges
                .iter()
                .position(|r| r.contains(&(fid.into_raw().into_u32() as usize)))
                .context("未映射实际源码函数")?;
            for (_, block) in f.body.blocks.iter() {
                for s in &block.stmts {
                    let r = match s {
                        Statement::Assign { value, .. } | Statement::Eval(value) => value,
                        _ => continue,
                    };
                    let (module, member) = match r {
                        Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::ImportModule),
                            args,
                        } => match args.as_slice() {
                            [Operand::Const(Constant::Str(n))] => (n.as_str(), None),
                            _ => anyhow::bail!("实际非字面导入"),
                        },
                        Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::ImportAttr),
                            args,
                        } => match args.as_slice() {
                            [
                                Operand::Const(Constant::Str(n)),
                                Operand::Const(Constant::Str(a)),
                            ] => (n.as_str(), Some(a.as_str())),
                            _ => anyhow::bail!("实际非字面导入属性"),
                        },
                        Rvalue::CallWithArgs {
                            callee: RuntimeFn::ImportModule | RuntimeFn::ImportAttr,
                            ..
                        } => anyhow::bail!("实际非字面导入ABI"),
                        _ => continue,
                    };
                    let mut matching = false;
                    for (i, (name, attr, bind_root)) in self.requests[owner].iter().enumerate() {
                        if name == module && attr.as_deref() == member {
                            seen[owner][i] = true;
                            matching = true;
                        } else if member.is_none()
                            && *bind_root
                            && name.split('.').next() == Some(module)
                        {
                            matching = true;
                        }
                    }
                    ensure!(
                        matching,
                        "显式包静态注册根：真实导入无对应源码请求 {module}"
                    );
                }
            }
        }
        ensure!(
            seen.iter().all(|x| x.iter().all(|v| *v)),
            "显式包静态注册根：源码请求与真实导入未一一覆盖"
        );
        let plan = ryupy_mir::ClosedNativePackagePlan::check_linked(
            self.owners,
            self.absent,
            self.runtime_sha256,
            p,
        )
        .map_err(anyhow::Error::msg)?;
        ClosedNativeRegistrationPlan::check_linked_package(plan, p).map_err(anyhow::Error::msg)
    }
}
