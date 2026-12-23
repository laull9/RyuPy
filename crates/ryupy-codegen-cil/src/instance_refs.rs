//! 实例模块的机械ABI：上下文由Execute显式传入，不查询ambient模块或猜测名称。
use dotnetdll::prelude::*;

pub(crate) struct InstanceRefs {
    pub class_guard: MethodRefIndex,
    pub create_class: MethodRefIndex,
    pub capture_definition: MethodRefIndex,
    pub definition_module: MethodRefIndex,
    pub load_name: MethodRefIndex,
    pub direct_globals: MethodRefIndex,
    pub setup_annotations: MethodRefIndex,
    pub store_name: MethodRefIndex,
    pub execution_source: MethodRefIndex,
    pub import_guard: MethodRefIndex,
    pub package_star: Option<(MethodRefIndex, MethodRefIndex)>,
    pub import_object: Option<MethodRefIndex>,
    pub publish_value: Option<MethodRefIndex>,
    pub mixed_dag: Option<(MethodRefIndex, MethodRefIndex)>,
    pub package_dag: Option<(MethodRefIndex, MethodRefIndex)>,
    pub package_graph: Option<(MethodRefIndex, MethodRefIndex)>,
    pub ordinary_star: Option<(MethodRefIndex, MethodRefIndex)>,
    pub import_star: Option<MethodRefIndex>,
    pub import_stable_star: Option<MethodRefIndex>,
    pub import_ordered_star: Option<MethodRefIndex>,
    pub bind_ordered_star: Option<MethodRefIndex>,
    pub bind_parent_read: Option<MethodRefIndex>,
    pub publish_name: Option<MethodRefIndex>,
    pub read_parent: Option<MethodRefIndex>,
    pub import_name: MethodRefIndex,
    pub import_attribute: MethodRefIndex,
    pub relative_import: MethodRefIndex,
    pub frozen_relative: MethodRefIndex,
    pub read_frozen_relative: MethodRefIndex,
    pub relative_attribute: MethodRefIndex,
    pub execute_ctor: MethodRefIndex,
    pub register: MethodRefIndex,
    pub register_stock_entry: MethodRefIndex,
    pub register_stock_module: MethodRefIndex,
}

impl InstanceRefs {
    pub(crate) fn build(res: &mut Resolution<'static>, runtime: AssemblyRefIndex) -> Self {
        let instances =
            res.push_type_reference(type_ref! { RyuPy.Runtime.PyModuleInstances in #runtime });
        let instances: MethodType = BaseType::class(instances).into();
        let modules = res.push_type_reference(type_ref! { RyuPy.Runtime.PyModules in #runtime });
        let modules: MethodType = BaseType::class(modules).into();
        let execute =
            res.push_type_reference(type_ref! { RyuPy.Runtime.PyModuleExecute in #runtime });
        let execute: MethodType = BaseType::class(execute).into();
        Self {
            class_guard: res.push_method_reference(method_ref! { static void @instances::ClassGuard(object) }),
            create_class: res.push_method_reference(method_ref! { static object @instances::CreateClass(object, string, object[]) }),
            capture_definition: res.push_method_reference(method_ref! { static object @instances::CaptureDefinitionContext(object) }),
            definition_module: res.push_method_reference(method_ref! { static object @instances::DefinitionModule(object) }),
            direct_globals: res.push_method_reference(method_ref! { static object @instances::CallDirectGlobals(object, object) }),
            setup_annotations: res.push_method_reference(method_ref! { static void @instances::SetupAnnotations(object) }),
            load_name: res.push_method_reference(method_ref! { static object @instances::LoadName(object, string) }),
            store_name: res.push_method_reference(method_ref! { static void @instances::StoreName(object, string, object) }),
            execution_source: res.push_method_reference(method_ref! { static object @instances::ExecutionSource(object) }),
            relative_import: res.push_method_reference(method_ref! { static object @instances::RelativeImport(object, string, long, object[]) }),
            frozen_relative: res.push_method_reference(method_ref! { static object @instances::FrozenRelativeFromList(object, string, long, object[], string, object[]) }),
            read_frozen_relative: res.push_method_reference(method_ref! { static object @instances::ReadFrozenRelative(object, object, string) }),
            relative_attribute: res.push_method_reference(method_ref! { static object @instances::RelativeImportAttr(object, object, string) }),
            import_name: res.push_method_reference(method_ref! { static object @instances::ImportName(object, string, long, object, bool) }),
            import_attribute: res.push_method_reference(method_ref! { static object @instances::ImportAttribute(object, object, string) }),
            ordinary_star: None,
            package_star:None,
            package_graph:None,
            package_dag:None,
            import_object:None,
            publish_value:None,
            mixed_dag:None,
            import_star: None,
            import_stable_star: None,
            import_ordered_star: None,
            bind_ordered_star: None,
            bind_parent_read: None,
            publish_name: None,
            read_parent: None,
            import_guard: res.push_method_reference(method_ref! { static void @instances::ImportGuard(object) }),
            execute_ctor: res.push_method_reference(method_ref! { void @execute::.ctor(object, nint) }),
            register: res.push_method_reference(method_ref! { static void @modules::RegisterInstanceSourceLocated(string, string, string, long, string, bool, @execute) }),
            register_stock_entry: res.push_method_reference(method_ref! { static void @modules::RegisterStockEntrySourceLocated(string, string, string, long, string, bool, @execute) }),
            register_stock_module: res.push_method_reference(method_ref! { static void @modules::RegisterStockModuleSourceLocated(string, string, string, long, string, bool, @execute) }),
        }
    }
}

/// 登记代码描述只构建委托，不执行源码正文，不分配实例全局字段。
pub(crate) fn append_registration(
    instructions: &mut Vec<Instruction>,
    module: &ryupy_mir::ModuleDef,
    execute: MethodIndex,
    refs: &InstanceRefs,
    candidate_register: Option<MethodRefIndex>,
    stock_entry: bool,
    provider_namespace: bool,
) {
    let (kind, location) = match &module.location {
        ryupy_mir::ModuleLocation::LegacyDiagnostic => (0, ""),
        ryupy_mir::ModuleLocation::SourceAbsolute(value) => (1, value.as_str()),
        ryupy_mir::ModuleLocation::ExecutableRelative(value) => (2, value.as_str()),
        ryupy_mir::ModuleLocation::BundleRelative(value) => (3, value.as_str()),
    };
    instructions.extend([
        Instruction::load_string(&module.name),
        Instruction::load_string(&module.package),
        Instruction::load_string(&module.file),
        Instruction::LoadConstantInt64(kind),
        Instruction::load_string(location),
        Instruction::LoadConstantInt32(i32::from(module.is_package)),
        Instruction::LoadNull,
        Instruction::LoadMethodPointer(MethodSource::User(UserMethod::Definition(execute))),
        Instruction::NewObject(UserMethod::Reference(refs.execute_ctor)),
        Instruction::call(if provider_namespace {
            refs.register_stock_module
        } else {
            candidate_register.unwrap_or(if stock_entry {
                refs.register_stock_entry
            } else {
                refs.register
            })
        }),
    ]);
}

/// 仅实例模块建立新引用，未选择程序的既有metadata token顺序保持不变。
pub(crate) fn for_program(
    res: &mut Resolution<'static>,
    program: &ryupy_mir::LinkedProgram,
    runtime: AssemblyRefIndex,
) -> Option<InstanceRefs> {
    program
        .modules
        .iter()
        .any(|(_, module)| module.execution == ryupy_mir::ModuleExecutionKind::InstanceGlobals)
        .then(|| {
            let mut refs = InstanceRefs::build(res, runtime);
            if program.modules.iter().any(|(_,m)|m.instance_capabilities.stable_star==ryupy_base::StableStarRole::OrdinaryOwner) {
                let t=res.push_type_reference(type_ref!{RyuPy.Runtime.PyModuleInstances in #runtime}); let t:MethodType=BaseType::class(t).into();
                refs.ordinary_star=Some((res.push_method_reference(method_ref!{static void @t::BindOrdinaryStar(string,string)}),res.push_method_reference(method_ref!{static void @t::ImportOrdinaryStar(object,string,string)})));
            }
            if program.modules.iter().any(|(_,m)|m.instance_capabilities.stable_star==ryupy_base::StableStarRole::PackagePairOwner) {let t=res.push_type_reference(type_ref!{RyuPy.Runtime.PyModuleInstances in #runtime}); let t:MethodType=BaseType::class(t).into(); refs.package_star=Some((res.push_method_reference(method_ref!{static void @t::BindPackageStarPair(string,string)}), res.push_method_reference(method_ref!{static void @t::ImportPackageStarPair(object,string,string)})));}
            if program.modules.iter().any(|(_,m)|m.instance_capabilities.stable_star==ryupy_base::StableStarRole::PackageChainOwner) {
                let t=res.push_type_reference(type_ref!{RyuPy.Runtime.PyModuleInstances in #runtime}); let t:MethodType=BaseType::class(t).into();
                refs.package_star=Some((res.push_method_reference(method_ref!{static void @t::BindPackageStarChain(string,string,string)}),res.push_method_reference(method_ref!{static void @t::ImportPackageStarChain(object,string,string)})));
            }
            if program.package_star_dag.as_ref().is_some_and(|g|g.mixed.is_some()){
                let t=res.push_type_reference(type_ref!{RyuPy.Runtime.PyModuleInstances in #runtime}); let t:MethodType=BaseType::class(t).into();
                if program.package_star_dag.as_ref().is_some_and(|g|g.qualified && g.value_flow){
                    if program.package_star_dag.as_ref().is_some_and(|g|g.module_values){refs.import_object=Some(res.push_method_reference(method_ref!{static void @t::ImportQualifiedModuleObject(object,string,string,long,string)}));}
                    refs.publish_value=Some(res.push_method_reference(method_ref!{static void @t::PublishQualifiedValueSite(object,string,string,long,string)}));
                    let bind=if program.package_star_dag.as_ref().is_some_and(|g|g.module_values) {res.push_method_reference(method_ref!{static void @t::BindQualifiedModuleObjects(string,string)})} else if program.package_star_dag.as_ref().is_some_and(|g|g.package_fromlist) {res.push_method_reference(method_ref!{static void @t::BindQualifiedPackageFromList(string,string)})} else if program.package_star_dag.as_ref().is_some_and(|g|g.registry_tree) {res.push_method_reference(method_ref!{static void @t::BindQualifiedRegistryTree(string,string)})} else {res.push_method_reference(method_ref!{static void @t::BindQualifiedValueFlow(string,string)})};
                    refs.mixed_dag=Some((bind,res.push_method_reference(method_ref!{static void @t::ImportQualifiedSite(object,string,string,long,string)})));
                }else if program.package_star_dag.as_ref().is_some_and(|g|g.qualified && g.ancestor_search){
                    refs.mixed_dag=Some((res.push_method_reference(method_ref!{static void @t::BindQualifiedParentSearch(string,string)}),res.push_method_reference(method_ref!{static void @t::ImportQualifiedSite(object,string,string,long,string)})));
                } else if program.package_star_dag.as_ref().is_some_and(|g|g.qualified && g.registry_occupancy.is_some()){
                    refs.mixed_dag=Some((res.push_method_reference(method_ref!{static void @t::BindQualifiedRegistry(string,string)}),res.push_method_reference(method_ref!{static void @t::ImportQualifiedSite(object,string,string,long,string)})));
                }else if program.package_star_dag.as_ref().is_some_and(|g|g.qualified && !g.structural_ancestors.is_empty()){
                    refs.mixed_dag=Some((res.push_method_reference(method_ref!{static void @t::BindQualifiedLineage(string,string)}),res.push_method_reference(method_ref!{static void @t::ImportQualifiedSite(object,string,string,long,string)})));
                }else if program.package_star_dag.as_ref().is_some_and(|g|g.qualified && !g.native_sites.is_empty()){
                    refs.mixed_dag=Some((res.push_method_reference(method_ref!{static void @t::BindQualifiedNativeNames(string,string)}),res.push_method_reference(method_ref!{static void @t::ImportQualifiedSite(object,string,string,long,string)})));
                } else if program.package_star_dag.as_ref().is_some_and(|g|g.qualified){refs.mixed_dag=Some((res.push_method_reference(method_ref!{static void @t::BindQualifiedOrigins(string,string)}),res.push_method_reference(method_ref!{static void @t::ImportQualifiedSite(object,string,string,long,string)})));}else{refs.mixed_dag=Some((res.push_method_reference(method_ref!{static void @t::BindPackageMixedDag(string,string)}),res.push_method_reference(method_ref!{static void @t::ImportMixedSite(object,string,string,long,string)})));}
            } else if program.package_star_dag.is_some(){
                let t=res.push_type_reference(type_ref!{RyuPy.Runtime.PyModuleInstances in #runtime});let t:MethodType=BaseType::class(t).into();
                refs.package_dag=Some((res.push_method_reference(method_ref!{static void @t::BindPackageStarDag(string,string)}),res.push_method_reference(method_ref!{static void @t::ImportPackageStarDag(object,string,string,long)})));
            }
            if program.package_star_graph.is_some(){
                let t=res.push_type_reference(type_ref!{RyuPy.Runtime.PyModuleInstances in #runtime});let t:MethodType=BaseType::class(t).into();
                refs.package_graph=Some((res.push_method_reference(method_ref!{static void @t::BindPackageStarGraph(string,string)}),res.push_method_reference(method_ref!{static void @t::ImportPackageStarGraph(object,string,string,long)})));
            }
            // 普通实例程序不新增引用或改变现有 token。
            if program.functions.iter().any(|(_, f)| {
                f.instance_capabilities.package_globals && f.body.blocks.iter().any(|(_, b)| {
                    b.stmts.iter().any(|s| matches!(s,
                        ryupy_mir::Statement::Eval(ryupy_mir::Rvalue::Call {
                            callee: ryupy_mir::Callee::Runtime(ryupy_mir::RuntimeFn::InstanceImportStar),
                            ..
                        })
                    ))
                })
            }) {
                let instances = res.push_type_reference(type_ref! { RyuPy.Runtime.PyModuleInstances in #runtime });
                let instances: MethodType = BaseType::class(instances).into();
                refs.import_star = Some(res.push_method_reference(method_ref! { static void @instances::ImportInstanceStar(object, string, string) }));
            }
            if program.modules.iter().any(|(_, m)| m.instance_capabilities.stable_star == ryupy_base::StableStarRole::Owner) {
                let instances = res.push_type_reference(type_ref! { RyuPy.Runtime.PyModuleInstances in #runtime });
                let instances: MethodType = BaseType::class(instances).into();
                refs.import_stable_star = Some(res.push_method_reference(method_ref! { static void @instances::ImportInstanceStarWithStableOverlap(object, string, string) }));
            }
            if program.modules.iter().any(|(_, m)| matches!(
                m.instance_capabilities.stable_star,
                ryupy_base::StableStarRole::OrderedOwner(_)
            )) {
                let instances = res.push_type_reference(type_ref! { RyuPy.Runtime.PyModuleInstances in #runtime });
                let instances: MethodType = BaseType::class(instances).into();
                refs.import_ordered_star = Some(res.push_method_reference(method_ref! { static void @instances::ImportOrderedInstanceStar(object, string, string) }));
                refs.bind_ordered_star = Some(res.push_method_reference(method_ref! { static void @instances::BindOrderedStarPlan(string, string) }));
                if let Some(edge) = &program.ordered_parent_read {
                    refs.bind_parent_read = Some(match edge.site {
                        ryupy_base::PublicationSite::BeforeIssuerStar => res.push_method_reference(method_ref! { static void @instances::BindNamedBeforeStar(string, string) }),
                        ryupy_base::PublicationSite::AfterIssuerStar => res.push_method_reference(method_ref! { static void @instances::BindOrderedParentRead(string, string) }),
                    });
                    refs.publish_name = Some(res.push_method_reference(method_ref! { static void @instances::PublishOrderedName(object, string, string) }));
                    refs.read_parent = Some(res.push_method_reference(method_ref! { static void @instances::ReadOrderedParent(object, string, string) }));
                }
            }
            refs
        })
}

pub(crate) fn required(refs: &crate::stackify_refs::RuntimeRefs) -> &InstanceRefs {
    refs.instances
        .as_ref()
        .expect("validated instance module ABI")
}

// 由链接验证过的站点序号发射；只在全部真实注册后绑定代码，不触发正文或填充名称。
pub(crate) fn bind_ordered_stars(
    ins: &mut Vec<Instruction>,
    program: &ryupy_mir::LinkedProgram,
    refs: Option<&InstanceRefs>,
) {
    use ryupy_base::StableStarRole as Role;
    if let Some((bind, _)) = refs.and_then(|r| r.mixed_dag)
        && let Some(d) = &program.package_star_dag
        && let Some(spec) = &d.mixed
    {
        let tags: std::collections::HashMap<_, _> = spec.iter().map(|(i, s)| (*i, s)).collect();
        let rows = d
            .nodes
            .iter()
            .map(|(i, s, _)| {
                format!(
                    "{}{}|{}",
                    if d.qualified {
                        if program.modules[*i].is_package {
                            "p|"
                        } else {
                            "m|"
                        }
                    } else {
                        ""
                    },
                    program.modules[*i].name,
                    d.qualified_targets(*i, s, tags[i].len())
                        .expect("verified original import identities")
                        .into_iter()
                        .zip(&tags[i][..])
                        .map(|(t, k)| match t {
                            ryupy_mir::QualifiedTarget::Source(id) =>
                                format!("{}!{}", program.modules[id].name, k.tape()),
                            ryupy_mir::QualifiedTarget::Dictionary(n) =>
                                format!("#{n}!{}", k.tape()),
                        })
                        .collect::<Vec<_>>()
                        .join(",")
                )
            })
            .collect::<Vec<_>>()
            .join(";");
        let rows = if d.structural_ancestors.is_empty() {
            rows
        } else {
            let chain = d
                .structural_ancestors
                .iter()
                .map(|id| program.modules[*id].name.as_str())
                .collect::<Vec<_>>()
                .join(",");
            format!("{chain}/{rows}")
        };
        ins.push(Instruction::load_string(&program.modules[d.root].name));
        ins.push(Instruction::load_string(&rows));
        ins.push(Instruction::call(bind));
    }
    if let Some((bind, _)) = refs.and_then(|r| r.package_dag)
        && let Some(dag) = &program.package_star_dag
    {
        ins.push(Instruction::load_string(&program.modules[dag.root].name));
        let tape = dag
            .nodes
            .iter()
            .map(|(i, s, _)| {
                format!(
                    "{}|{}",
                    program.modules[*i].name,
                    s.iter()
                        .map(|j| program.modules[*j].name.as_str())
                        .collect::<Vec<_>>()
                        .join(",")
                )
            })
            .collect::<Vec<_>>()
            .join(";");
        ins.push(Instruction::load_string(&tape));
        ins.push(Instruction::call(bind));
    }
    if let Some((bind, _)) = refs.and_then(|r| r.package_graph)
        && let Some(graph) = &program.package_star_graph
    {
        ins.push(Instruction::load_string(&program.modules[graph.owner].name));
        let sequence = graph
            .sites
            .iter()
            .map(|id| program.modules[*id].name.as_str())
            .collect::<Vec<_>>()
            .join(",");
        ins.push(Instruction::load_string(&sequence));
        ins.push(Instruction::call(bind));
    }
    if let Some((bind, _)) = refs.and_then(|r| r.ordinary_star) {
        for role in [Role::OrdinaryOwner, Role::OrdinarySource] {
            let (_, m) = program
                .modules
                .iter()
                .find(|(_, m)| m.instance_capabilities.stable_star == role)
                .expect("validated ordinary endpoint");
            ins.push(Instruction::load_string(&m.name));
        }
        ins.push(Instruction::call(bind));
    }
    if let Some((bind, _)) = refs.and_then(|r| r.package_star) {
        let single = [Role::PackagePairOwner, Role::PackagePairLeaf];
        let chain = [
            Role::PackageChainOwner,
            Role::PackageChainLeaf(0),
            Role::PackageChainLeaf(1),
        ];
        let roles: &[_] = if program
            .modules
            .iter()
            .any(|(_, m)| m.instance_capabilities.stable_star == Role::PackageChainOwner)
        {
            &chain
        } else {
            &single
        };
        for &role in roles {
            let (_, m) = program
                .modules
                .iter()
                .find(|(_, m)| m.instance_capabilities.stable_star == role)
                .expect("validated package star endpoint");
            ins.push(Instruction::load_string(&m.name));
        }
        ins.push(Instruction::call(bind));
    }
    let Some(bind) = refs.and_then(|r| r.bind_ordered_star) else {
        return;
    };
    let mut leaves = Vec::new();
    let mut owner = None;
    for (_, m) in program.modules.iter() {
        match m.instance_capabilities.stable_star {
            Role::OrderedOwner(_) => owner = Some(m.name.as_str()),
            Role::OrderedLeaf(index) => leaves.push((index, m.name.as_str())),
            _ => {}
        }
    }
    leaves.sort_by_key(|(index, _)| *index);
    let names = leaves.into_iter().map(|(_, name)| name).collect::<Vec<_>>();
    ins.push(Instruction::load_string(
        owner.expect("validated star owner"),
    ));
    ins.push(Instruction::load_string(names.join(",")));
    ins.push(Instruction::call(bind));
    if let Some(edge) = &program.ordered_parent_read {
        ins.push(Instruction::load_string(&program.modules[edge.owner].name));
        ins.push(Instruction::load_string(&edge.key));
        ins.push(Instruction::call(
            refs.and_then(|r| r.bind_parent_read)
                .expect("validated named read"),
        ));
    }
}
