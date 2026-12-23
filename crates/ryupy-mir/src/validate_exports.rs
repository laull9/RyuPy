//! 链接后模块导出协议验证：在进入 CIL 字段索引之前拒绝无效或自相矛盾的元数据。
use crate::{ExportGuard, LinkedProgram, MirType};

#[path = "validate_ordered_star.rs"]
mod ordered_star;
#[path = "validate_ordinary_star.rs"]
mod ordinary_star;
#[path = "validate_package_star_dag.rs"]
mod star_dag;
#[path = "validate_package_star_graph.rs"]
mod star_graph;

/// 验证导出槽与绑定守卫。错误由 driver 在阶段边界报告，不留给后端索引 panic。
pub fn validate_linked_exports(program: &LinkedProgram) -> Result<(), Vec<String>> {
    let mut errors = Vec::new();
    let ordered_calls = validate_stable_star(program, &mut errors);
    if (ordered_calls
        || program.ordered_parent_read.is_some()
        || program.modules.iter().any(|(_, module)| {
            matches!(
                module.instance_capabilities.stable_star,
                ryupy_base::StableStarRole::OrderedOwner(_)
                    | ryupy_base::StableStarRole::OrderedLeaf(_)
            )
        }))
        && !ordered_star::validate(program)
    {
        errors.push("有序实例星号的顺序、端点或初始化路径与计划不一致".into());
    }
    crate::validate_generic_cores::validate(&program.functions, &program.globals, &mut errors);
    crate::source_provenance::validate_linked(program, &mut errors);
    crate::source_handler_contract::validate_functions(&program.functions, &mut errors);
    crate::direct_globals_contract::validate_functions(&program.functions, &mut errors);
    let anchors: rustc_hash::FxHashSet<_> = program
        .functions
        .iter()
        .flat_map(|(_, f)| {
            [
                f.signature_global,
                f.specialization_identity_global,
                f.dynamic_origin.and_then(|o| o.source_global),
            ]
        })
        .flatten()
        .collect();
    for (_, module) in program.modules.iter() {
        if program
            .functions
            .iter()
            .find(|(id, _)| *id == module.init)
            .is_none_or(|(_, f)| f.instance_capabilities != module.instance_capabilities)
        {
            errors.push(format!("模块 `{}` 的计划能力与实际入口不一致", module.name));
        }
        if module.instance_capabilities.package_globals
            && (!module.is_package
                || module.name != module.package
                || !module.instance_capabilities.direct_globals
                || module.execution != crate::ModuleExecutionKind::InstanceGlobals)
        {
            errors.push(format!("模块 `{}` 的实验包能力没有实例包身份", module.name));
        }
        if (module.instance_capabilities.direct_globals
            || module.instance_capabilities.relative_from_import
            || module.instance_capabilities.ordinary_name_handlers)
            && module.execution != crate::ModuleExecutionKind::InstanceGlobals
        {
            errors.push(format!(
                "模块 `{}` 的实例扩展能力不能属于Legacy",
                module.name
            ));
        }
        let instance = module.execution == crate::ModuleExecutionKind::InstanceGlobals;
        let state = program
            .functions
            .iter()
            .find(|(id, _)| *id == module.init)
            .and_then(|(_, function)| function.module_state);
        if instance != state.is_some() || (instance && !module.exports.is_empty()) {
            errors.push(format!(
                "模块 `{}` 的实例执行能力、state与静态导出不一致",
                module.name
            ));
        }
        for export in &module.exports {
            if anchors.contains(&export.value)
                || matches!(export.guard, crate::ExportGuard::BoundFlag(g) if anchors.contains(&g))
            {
                errors.push(format!(
                    "模块 `{}` 不能导出私有函数身份/来源槽",
                    module.name
                ));
            }
            let value = program.globals.iter().find(|(id, _)| *id == export.value);
            let Some((_, value)) = value else {
                errors.push(format!(
                    "模块 `{}` 导出 `{}` 引用不存在的值槽 {:?}",
                    module.name, export.name, export.value
                ));
                continue;
            };
            if !matches!(value.storage, crate::GlobalStorage::LegacyStatic) {
                errors.push(format!("模块 `{}` 不得静态导出实例字典名称", module.name));
            }
            match export.guard {
                ExportGuard::None => {}
                ExportGuard::ValueSentinel if value.ty != MirType::Dynamic => {
                    errors.push(format!(
                        "模块 `{}` 导出 `{}` 的值哨兵守卫要求 Dynamic 槽",
                        module.name, export.name
                    ));
                }
                ExportGuard::ValueSentinel => {}
                ExportGuard::BoundFlag(flag) => {
                    if flag == export.value {
                        errors.push(format!(
                            "模块 `{}` 导出 `{}` 的绑定标记不能引用自身值槽",
                            module.name, export.name
                        ));
                    }
                    match program.globals.iter().find(|(id, _)| *id == flag) {
                        Some((_, bound)) if bound.ty == MirType::Bool => {}
                        Some(_) => errors.push(format!(
                            "模块 `{}` 导出 `{}` 的绑定标记必须是 Bool",
                            module.name, export.name
                        )),
                        None => errors.push(format!(
                            "模块 `{}` 导出 `{}` 引用不存在的绑定标记 {:?}",
                            module.name, export.name, flag
                        )),
                    }
                }
            }
        }
    }
    if errors.is_empty() {
        Ok(())
    } else {
        Err(errors)
    }
}

// 只有同一次最终链接中的两个明确角色，才能组合为唯一的实例安全覆盖。
fn validate_stable_star(program: &LinkedProgram, errors: &mut Vec<String>) -> bool {
    // 利用原有遍历发现无端点的孤立新操作；默认程序不重复扫描全图指令。
    let mut ordered = false;
    let mut ordinary_calls = 0;
    let mut package_calls = 0;
    let mut graph_calls = 0;
    let mut dag_calls = 0;
    use crate::{
        Callee, Constant, InstanceStateSource, ModuleExecutionKind, Operand, RuntimeFn, Rvalue,
        Statement,
    };
    use ryupy_base::StableStarRole as Role;
    let mut owners = program
        .modules
        .iter()
        .filter(|(_, m)| m.instance_capabilities.stable_star == Role::Owner);
    let mut leaves = program
        .modules
        .iter()
        .filter(|(_, m)| m.instance_capabilities.stable_star == Role::Leaf);
    let pair = (owners.next(), leaves.next());
    let mut calls = 0;
    for (id, f) in program.functions.iter() {
        for (_, b) in f.body.blocks.iter() {
            for s in &b.stmts {
                let (Statement::Eval(v) | Statement::Assign { value: v, .. }) = s else {
                    continue;
                };
                if matches!(
                    v,
                    Rvalue::Call {
                        callee: Callee::Runtime(
                            RuntimeFn::InstanceImportPackageDagStar
                                | RuntimeFn::InstanceImportMixedSite
                                | RuntimeFn::InstancePublishQualifiedValue
                                | RuntimeFn::InstanceImportModuleObject
                        ),
                        ..
                    }
                ) {
                    dag_calls += 1;
                    continue;
                }
                if matches!(
                    v,
                    Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::InstanceImportPackageGraphStar),
                        ..
                    }
                ) {
                    graph_calls += 1;
                    continue;
                }
                if matches!(
                    v,
                    Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::InstanceImportPackagePairStar),
                        ..
                    }
                ) {
                    package_calls += 1;
                    continue;
                }
                if matches!(
                    v,
                    Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::InstanceImportOrdinaryStar),
                        ..
                    }
                ) {
                    ordinary_calls += 1;
                    continue;
                }
                if matches!(
                    v,
                    Rvalue::Call {
                        callee: Callee::Runtime(
                            RuntimeFn::InstanceImportOrderedStar
                                | RuntimeFn::InstancePublishOrderedName
                                | RuntimeFn::InstanceReadOrderedParent
                        ),
                        ..
                    }
                ) {
                    ordered = true;
                    continue;
                }
                let Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::InstanceImportStableStar),
                    args,
                } = v
                else {
                    continue;
                };
                calls += 1;
                let (Some((_, dst)), Some((_, src))) = pair else {
                    errors.push("实例安全覆盖缺少两端".into());
                    continue;
                };
                if id != dst.init
                    || dst.init == src.init
                    || !dst.is_package
                    || src.is_package
                    || dst.name != dst.package
                    || src.package != dst.name
                    || !dst.instance_capabilities.package_globals
                    || src.instance_capabilities.package_globals
                    || f.instance_capabilities != dst.instance_capabilities
                    || !matches!(s, Statement::Eval(_))
                    || !matches!(
                        f.module_state_source,
                        Some(InstanceStateSource::ModuleEntryParameter)
                    )
                    || !matches!(args.as_slice(),[Operand::Local(state),Operand::Const(Constant::Str(owner)),Operand::Const(Constant::Str(name))]
                        if Some(*state)==f.module_state && *owner==dst.name && *name==src.name
                        && name.rsplit_once('.').is_some_and(|(p,n)| p==owner && !n.is_empty()))
                    || [dst, src].iter().any(|m| {
                        let caps = m.instance_capabilities;
                        m.execution != ModuleExecutionKind::InstanceGlobals
                            || caps.provider_namespace
                            || caps.entry_namespace
                            || caps.aot_class_guards
                            || !caps.relative_from_import
                            || !caps.ordinary_name_handlers
                            || program.candidate_modules.contains(&m.name)
                            || program
                                .modules
                                .iter()
                                .filter(|(_, other)| other.name == m.name)
                                .count()
                                != 1
                    })
                {
                    errors.push("实例安全覆盖与实际链接模块或入口不一致".into());
                }
            }
        }
    }
    if (calls != 0 || pair.0.is_some() || pair.1.is_some())
        && (calls != 1
            || owners.next().is_some()
            || leaves.next().is_some()
            || program.external_provider.is_some())
    {
        errors.push("实例安全覆盖只允许一个原生有向边".into());
    }
    if (dag_calls > 0
        || program.package_star_dag.is_some()
        || program.modules.iter().any(|(_, m)| {
            matches!(
                m.instance_capabilities.stable_star,
                Role::PackageDagNode(_) | Role::PackageMixedNode(_) | Role::QualifiedOrigin(_)
            )
        }))
        && !star_dag::validate(program, dag_calls)
    {
        errors.push("DAG 来源、位置或控制流与冻结节点不一致".into());
    }
    if (graph_calls != 0
        || program.package_star_graph.is_some()
        || program.modules.iter().any(|(_, m)| {
            matches!(
                m.instance_capabilities.stable_star,
                Role::PackageGraphOwner(_) | Role::PackageGraphLeaf
            )
        }))
        && !star_graph::validate(program, graph_calls)
    {
        errors.push("包星号图的语句序号、来源实体或实际控制流与冻结源码图不一致".into());
    }
    let single = program.modules.iter().any(|(_, m)| {
        matches!(
            m.instance_capabilities.stable_star,
            Role::PackagePairOwner | Role::PackagePairLeaf
        )
    });
    let chain = program.modules.iter().any(|(_, m)| {
        matches!(
            m.instance_capabilities.stable_star,
            Role::PackageChainOwner | Role::PackageChainLeaf(_)
        )
    });
    if (single || chain || package_calls != 0)
        && !match (single, chain) {
            (true, false) => ordinary_star::validate(program, package_calls, true),
            (false, true) => ordinary_star::chain(program, package_calls),
            _ => false,
        }
    {
        errors.push("包星号无法验证实际实体、子模块顺序或操作".into());
    }
    if (ordinary_calls != 0
        || program.modules.iter().any(|(_, m)| {
            matches!(
                m.instance_capabilities.stable_star,
                Role::OrdinaryOwner | Role::OrdinarySource
            )
        }))
        && !ordinary_star::validate(program, ordinary_calls, false)
    {
        errors.push("普通实例星号端点或运行操作不匹配".into());
    }
    ordered
}
