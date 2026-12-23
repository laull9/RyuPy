//! 隔离 PE 候选。入口只接收本次图的 HIR；不让调用方替换底层 MIR、实参或代码来源。
use crate::{
    Callee, Constant, InstanceStateSource, LinkedProgram, ModuleExecutionKind, ModuleLocation,
    Operand, RuntimeFn, Rvalue, Statement, UnitMeta,
};
use ryupy_hir::ordered_sibling::{Graph, Star};
use ryupy_hir::{Module, StmtKind};
use std::collections::HashSet;

pub struct Trial(LinkedProgram);

impl Trial {
    pub fn linked(&self) -> &LinkedProgram {
        &self.0
    }

    pub fn build(graph: &Graph<'_>, modules: &[Module]) -> Result<Self, String> {
        let fresh = modules.iter()
            .map(|m| graph.rebuild(m, modules).ok_or("冻结图无法重现原始有序边"))
            .collect::<Result<Vec<_>, _>>()?;
        let modules = fresh.as_slice();
        let mut units = Vec::new();
        let mut expected = Vec::new();
        let mut names = HashSet::new();
        let mut ids = HashSet::new();
        let mut packages = HashSet::new();
        for (index, hir) in modules.iter().enumerate() {
            let info = &hir.info;
            let caps = info.instance_capabilities;
            let package = info.name == info.package;
            let entry = index == 0;
            let file = graph.registered(hir.file).ok_or("源码未登记")?;
            let path = std::path::Path::new(&file.name);
            let exact = path.is_absolute()
                && path.file_name().and_then(|p| p.to_str()) == Some(info.file.as_str());
            let ordinary = !info.stock_thin_functions
                && !info.foreign_class_construction
                && !info.introspection_profile
                && info.resolve_file_at_runtime
                && !hir.legacy_facade
                && hir.protected_exports.is_empty()
                && hir.functions.len() == 1
                && hir.classes.is_empty();
            if !ordinary || !exact || !ids.insert(hir.file) || !names.insert(&info.name) {
                return Err("仅接受单一来源的普通直线模块".into());
            }
            if entry {
                if info.instance_globals || info.name != "__main__" || !info.package.is_empty()
                    || caps != Default::default()
                {
                    return Err("无效入口域".into());
                }
            } else {
                packages.insert(info.package.as_str());
                if !info.instance_globals || info.package.is_empty()
                    || caps.provider_namespace || caps.entry_namespace || caps.aot_class_guards
                    || !caps.relative_from_import || !caps.ordinary_name_handlers
                    || caps.package_globals != package || caps.direct_globals != package
                {
                    return Err("非原生显式实例域".into());
                }
            }
            let body = &hir.functions[hir.main].body;
            let mut calls = Vec::new();
            for &id in &body.root {
                let stmt = &body.stmts[id];
                if let StmtKind::ImportFrom { star_explicit: Some(star), .. } = &stmt.kind {
                    let Star::Ordered(site) = star else { return Err("不准混入 Legacy 星号".into()) };
                    if entry || !graph.owns(site) || !site.matches(hir, stmt) {
                        return Err("当前图不拥有有序导入".into());
                    }
                    let member = site.member();
                    let name = format!("{}.{member}", info.package);
                    if !modules.iter().skip(1).any(|peer| {
                        peer.info.name == name && peer.file == site.edge().1
                            && peer.info.package == info.package && peer.info.name != info.name
                            && peer.info.file == format!("{member}.py")
                    }) {
                        return Err("缺少原始同包目标".into());
                    }
                    calls.push((stmt.line, member.to_owned()));
                }
            }
            expected.push(calls);
            let (types, d) = ryupy_ty::check_module(hir);
            if !d.is_empty() {
                return Err(format!("类型诊断 {d:?}"));
            }
            let (mut p, exports, d) = crate::build_program(hir, &types);
            if !d.is_empty() {
                return Err(format!("构建诊断 {d:?}"));
            }
            crate::source_provenance::require_program(&p).map_err(|e| e.join("\n"))?;
            crate::passes::run_pipeline(&mut p, &crate::passes::default_pipeline())?;
            crate::source_provenance::require_program(&p).map_err(|e| e.join("\n"))?;
            units.push((p, UnitMeta {
                instance_capabilities: caps,
                execution: if entry { ModuleExecutionKind::LegacySingleton }
                    else { ModuleExecutionKind::InstanceGlobals },
                environment_reason: if entry { "legacy".into() } else { "explicit-instance".into() },
                location: ModuleLocation::SourceAbsolute(file.name.clone()),
                file_backed_by_global: true,
                is_package: package,
                protected_exports: vec![],
                name: info.name.clone(),
                package: info.package.clone(),
                file: info.file.clone(),
                exports,
            }));
        }
        if packages.len() != 1 || !modules.iter().skip(1).any(|h| h.info.name == h.info.package)
            || expected.iter().all(Vec::is_empty)
        {
            return Err("非有序单包图".into());
        }
        let linked = crate::link(units, 0);
        crate::validate_exports::validate_shape(&linked, Vec::new()).map_err(|e| e.join("\n"))?;
        verify(&linked, &expected)?;
        Ok(Self(linked))
    }
}

// 在最终链接表上重验各语句的初始化函数、真实形参、行号、单成员和顺序。
fn verify(program: &LinkedProgram, expected: &[Vec<(u32, String)>]) -> Result<(), String> {
    if program.modules.len() != expected.len() || program.functions.len() != expected.len()
        || program.external_provider.is_some() || program.trace_product.is_some()
        || !program.candidate_modules.is_empty()
    {
        return Err("试验图不得新增来源或执行域".into());
    }
    let mut seen = HashSet::new();
    for ((_, module), wanted) in program.modules.iter().zip(expected) {
        let init = module.init;
        let count = program.globals.iter().filter(|(_, g)| matches!(&g.storage,
            crate::GlobalStorage::CodeSource { entry, .. } if *entry == init)).count();
        if !seen.insert(init) || count != 1 {
            return Err("入口丢失或重用".into());
        }
        let f = &program.functions[init];
        let mut observed = Vec::new();
        for (id, block) in f.body.blocks.iter() {
            let mut line = 0;
            for stmt in &block.stmts {
                if let Statement::Line(n) = stmt {
                    line = *n;
                }
                let (Statement::Eval(value) | Statement::Assign { value, .. }) = stmt else { continue };
                match value {
                    Rvalue::CallWithArgs { callee: RuntimeFn::InstanceOrderedSibling | RuntimeFn::ImportStar, .. }
                    | Rvalue::Call { callee: Callee::Runtime(RuntimeFn::ImportStar), .. } => {
                        return Err("有序导入不能使用可变参数或旧槽".into());
                    }
                    Rvalue::Call { callee: Callee::Runtime(RuntimeFn::InstanceOrderedSibling), args } => {
                        let [Operand::Local(state), Operand::Const(Constant::Str(member))] = args.as_slice()
                            else { return Err("参数必须是实例与单成员常量".into()) };
                        if !matches!(stmt, Statement::Eval(_)) || id != f.body.entry
                            || f.module_state_source != Some(InstanceStateSource::ModuleEntryParameter)
                            || f.params != [*state] || f.module_state != Some(*state)
                            || module.execution != ModuleExecutionKind::InstanceGlobals
                        {
                            return Err("不是实际模块入口实例".into());
                        }
                        observed.push((line, member.clone()));
                    }
                    _ => {}
                }
            }
        }
        if &observed != wanted {
            return Err("链接改变原始调用".into());
        }
    }
    Ok(())
}
