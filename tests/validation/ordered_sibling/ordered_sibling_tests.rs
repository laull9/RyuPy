//! 独立、不可执行的源码图 → HIR → MIR 试验。不是 CLI 或 AOT 选择权。
use crate::modules::{self, SourceKind, SourceModule};
use crate::{ModuleEnvironmentPolicy, Session, module_environments, test_temp::Root};
use anyhow::{Context, Result, ensure};
use ryupy_base::{FileId, Span};
use ryupy_hir::{Module, ModuleInfo, StmtKind, ordered_sibling::{Graph, Star, member_name}};
use ryupy_mir::{self as mir, Callee, Constant, Operand, Program, RuntimeFn, Rvalue, Statement};
use ryupy_syntax::ast;
use std::collections::{BTreeSet, HashSet};
use std::fs;
use std::os::unix::fs::MetadataExt;

struct Trial {
    root: Root,
    package: String,
    session: Session,
    sources: Vec<SourceModule>,
}

impl Trial {
    // 测试显式列出源码，绝不列出导出键。仅此私有图同时选择包和普通直接子文件。
    fn load(root: Root, package: &str, members: &[&str]) -> Result<Self> {
        ensure!(member_name(package) && members.iter().all(|n| member_name(n)));
        let includes: Vec<_> = std::iter::once(package.to_owned())
            .chain(members.iter().map(|n| format!("{package}.{n}")))
            .collect();
        let mut session = Session {
            experimental_package_globals: true,
            instance_modules: includes.clone(),
            module_environment_policy: ModuleEnvironmentPolicy::ExplicitOnly,
            ..Default::default()
        };
        let (sources, entry) =
            modules::load_program_including(&mut session, &root.join("main.py"), &[], &includes)?;
        ensure!(entry == 0);
        Ok(Self { root, package: package.to_owned(), session, sources })
    }

    fn freeze(&self) -> Result<Frozen<'_>> {
        let s = &self.session;
        ensure!(s.cpython_provider.is_none() && s.cpython_provider_state.plan.is_none()
            && !s.cpython_entry && s.cpython_modules.is_empty() && s.cpython_dynamic_modules.is_empty()
            && !s.fixed_binding_build && !s.native_aot_package && !s.trace_product_v1
            && !s.experimental_stock_module_namespaces && !s.experimental_stock_thin_functions
            && s.experimental_package_globals && !s.instance_direct_globals
            && s.module_environment_policy == ModuleEnvironmentPolicy::ExplicitOnly
            && !s.diagnostics.has_errors(), "试验域不匹配");
        let package = self.package.as_str();
        let expected: BTreeSet<_> = s.instance_modules.iter().map(String::as_str).collect();
        ensure!(member_name(package) && expected.contains(package)
            && expected.len() == s.instance_modules.len()
            && self.sources.len() == expected.len() + 1
            && s.sources.iter().count() == self.sources.len(), "不完整或重复的模块计划");
        let mut keys = HashSet::new();
        let mut files = HashSet::new();
        let mut inodes = HashSet::new();
        let roots = [self.root.to_path_buf()];
        for (i, m) in self.sources.iter().enumerate() {
            ensure!(!m.candidate && m.hard && m.catalog.is_none() && m.resource_discovery.is_none()
                && m.parse_diagnostics.is_empty() && keys.insert(&m.name)
                && files.insert(m.parsed.file), "源身份缺失或重复");
            let (path, kind) = if i == 0 {
                ensure!(m.name == "__main__" && m.package.is_empty());
                (self.root.join("main.py"), SourceKind::Entry)
            } else {
                ensure!(m.package == package && expected.contains(m.name.as_str()));
                let plan = module_environments::plan(s, m, false);
                ensure!(plan.instance_globals() && !plan.automatic
                    && plan.capabilities.package_globals == (m.name == package));
                let (path, kind) = if m.name == package {
                    (self.root.join(package).join("__init__.py"), SourceKind::Package)
                } else {
                    let (parent, member) = m.name.split_once('.').context("模块名缺少父包")?;
                    ensure!(parent == package && member_name(member));
                    let dir = self.root.join(parent);
                    ensure!(!dir.join(member).join("__init__.py").try_exists()?, "包与文件歧义");
                    (dir.join(format!("{member}.py")), SourceKind::ModuleFile)
                };
                ensure!(modules::resolve_in(&roots, &m.name)
                    .is_some_and(|(p,k)| p.as_os_str() == path.as_os_str() && k == kind));
                (path, kind)
            };
            ensure!(path.as_os_str() == m.resolved_source_path.as_os_str()
                && path.as_os_str() == fs::canonicalize(&path)?.as_os_str()
                && m.kind == kind
                && path.file_name().and_then(|n| n.to_str()) == Some(m.file.as_str())
                && m.logical_source == modules::logical_source(&m.name, &m.file, kind),
                "非原始源码路径或角色");
            let stat = fs::symlink_metadata(&path)?;
            ensure!(stat.is_file() && stat.nlink() == 1 && inodes.insert((stat.dev(), stat.ino())));
            let db = s.sources.iter().find(|(id, _)| *id == m.parsed.file)
                .context("没有对应的文件登记")?.1;
            ensure!(path.to_str() == Some(db.name.as_str()) && db.text == m.text
                && fs::read(&path)? == db.text.as_bytes(), "文件登记或内容不一致");
            let (fresh, diagnostics) = s.parse_python(m.parsed.file, &db.text)?;
            ensure!(diagnostics.is_empty() && fresh.module == m.parsed.module, "AST 不属于实际源码");
        }
        Ok(Frozen(self, Graph::new(&s.sources)))
    }
}

// 只接受本次图中的索引，不提供 (owner, range, source) 的自由组合接口。
struct Frozen<'a>(&'a Trial, Graph<'a>);

#[derive(Debug, PartialEq, Eq)]
struct Edge {
    span: Span,
    target: FileId,
    line: u32,
    member: String,
}

impl Frozen<'_> {
    fn unit(&self, name: &str) -> Result<(&SourceModule, ModuleInfo)> {
        let s = self.0.sources.iter().skip(1).find(|s| s.name == name).context("未选中模块")?;
        let plan = module_environments::plan(&self.0.session, s, false);
        Ok((s, ModuleInfo {
            name: s.name.clone(), file: s.file.clone(), package: s.package.clone(),
            resolve_file_at_runtime: true, instance_globals: plan.instance_globals(),
            instance_capabilities: plan.capabilities, ..Default::default()
        }))
    }

    fn expected(&self, owner: &SourceModule) -> Result<Vec<Edge>> {
        use ryupy_syntax::ast::visitor::{Visitor, walk_stmt};
        #[derive(Default)]
        struct Count(usize);
        impl<'a> Visitor<'a> for Count {
            fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
                if matches!(stmt, ast::Stmt::ImportFrom(from)
                    if from.names.iter().any(|a| a.name.as_str() == "*")) {
                    self.0 += 1;
                }
                walk_stmt(self, stmt);
            }
        }
        let mut count = Count::default();
        let mut edges = Vec::new();
        for statement in &owner.parsed.module.body {
            count.visit_stmt(statement);
            let ast::Stmt::ImportFrom(from) = statement else { continue };
            if !from.names.iter().any(|a| a.name.as_str() == "*") { continue; }
            let member = from.module.as_ref().context("星号缺少同级目标")?.as_str();
            ensure!(from.level == 1 && member_name(member)
                && matches!(&from.names[..], [a] if a.name.as_str() == "*" && a.asname.is_none()));
            let (target, _) = self.unit(&format!("{}.{member}", owner.package))?;
            ensure!(target.kind == SourceKind::ModuleFile && owner.parsed.file != target.parsed.file);
            let line = owner.text[..from.range.start().to_usize()].bytes()
                .filter(|c| *c == b'\n').count() + 1;
            edges.push(Edge {
                span: Span::new(owner.parsed.file, from.range),
                target: target.parsed.file, member: member.to_owned(), line: u32::try_from(line)?,
            });
        }
        ensure!(count.0 == edges.len(), "只接受模块体直属星号语句");
        Ok(edges)
    }

    fn lower(&self, name: &str) -> Result<(Module, Vec<Edge>)> {
        let (owner, info) = self.unit(name)?;
        let edges = self.expected(owner)?;
        let peers: Vec<_> = self.0.sources.iter().filter(|s| s.kind == SourceKind::ModuleFile
            && s.parsed.file != owner.parsed.file).map(|s|
                (s.file.trim_end_matches(".py").to_owned(), s.parsed.file)).collect();
        let (hir, d) = ryupy_hir::lower::lower_ordered_contract(&owner.parsed, &info, &owner.text, &self.1, &peers);
        ensure!(d.is_empty(), "{d:?}");
        self.verify(name, &hir)?;
        Ok((hir, edges))
    }

    fn verify(&self, name: &str, hir: &Module) -> Result<()> {
        let (owner, info) = self.unit(name)?;
        ensure!(hir.info == info && hir.file == owner.parsed.file && !hir.legacy_facade);
        let body = &hir.functions[hir.main].body;
        let total = hir.functions.iter().map(|(_, f)| f.body.stmts.iter()
            .filter(|(_, s)| matches!(&s.kind, StmtKind::ImportFrom { star_explicit: Some(_), .. }))
            .count()).sum::<usize>();
        let mut observed = Vec::new();
        for &id in &body.root {
            let stmt = &body.stmts[id];
            if let StmtKind::ImportFrom { star_explicit: Some(star), .. } = &stmt.kind {
                let Star::Ordered(site) = star else { anyhow::bail!("混入 Legacy 槽计划") };
                ensure!(self.1.owns(site) && site.matches(hir, stmt));
                let (span, target) = site.edge();
                observed.push(Edge { span, target, member: site.member().to_owned(), line: stmt.line });
            }
        }
        ensure!(total == observed.len() && observed == self.expected(owner)?, "原图与有序导入凭据不符");
        Ok(())
    }
}

fn check_calls(program: &Program, expected: &[Edge]) -> Result<()> {
    mir::validate::validate(program).map_err(|e| anyhow::anyhow!("{e:?}"))?;
    let mut seen = Vec::new();
    for (id, f) in program.functions.iter() {
        for (block_id, block) in f.body.blocks.iter() {
            let mut line = 0;
            for stmt in &block.stmts {
                if let Statement::Line(n) = stmt {
                    line = *n;
                }
                if let Statement::Assign { value, .. } | Statement::Eval(value) = stmt
                    && let Rvalue::Call { callee: Callee::Runtime(op), args } = value
                {
                    ensure!(*op != RuntimeFn::ImportStar);
                    if *op == RuntimeFn::InstanceOrderedSibling {
                        ensure!(id == program.entry && block_id == f.body.entry,
                            "仅签发同一入口直线基本块");
                        let [Operand::Local(state), Operand::Const(Constant::Str(member))] =
                            args.as_slice() else { anyhow::bail!("有序导入 ABI 不匹配") };
                        ensure!(Some(*state) == f.module_state);
                        seen.push((line, member.as_str()));
                    }
                }
            }
        }
    }
    ensure!(seen == expected.iter().map(|e| (e.line, e.member.as_str())).collect::<Vec<_>>(),
        "MIR 丢失、伪造或重排了星号导入");
    Ok(())
}

fn compile(frozen: &Frozen<'_>, name: &str) -> Result<(Program, Vec<Edge>)> {
    let (hir, edges) = frozen.lower(name)?;
    let (types, d) = ryupy_ty::check_module(&hir);
    ensure!(d.is_empty(), "{d:?}");
    let (mut program, exports, d) = mir::build_program(&hir, &types);
    ensure!(d.is_empty() && exports.is_empty(), "{d:?}");
    check_calls(&program, &edges)?;
    mir::passes::run_pipeline(&mut program, &mir::passes::default_pipeline())
        .map_err(|e| anyhow::anyhow!("{e:?}"))?;
    check_calls(&program, &edges)?;
    Ok((program, edges))
}

#[path = "ordered_sibling_checks.rs"]
mod checks;
