//! 同一次模块闭图的编译与链接；默认AOT双索引和旧入口在同一流水线中分支。
use super::*;

pub(super) fn compile_linked_traced(
    sess: &mut Session,
    entry: &Path,
    search_paths: &[PathBuf],
    collect_manifest: bool,
    resource_request: Option<&Path>,
    aot_locations: bool,
    trace: &stage_trace::StageTrace,
) -> Result<(
    ryupy_mir::LinkedProgram,
    Vec<manifest::SourceSummary>,
    Option<resources::ResourcePlan>,
)> {
    accumulator_options::validate(sess)?;
    let distribution_payload = distribution_metadata::prepare(sess)?;
    sess.module_environment_report.clear();
    trace.mark("begin", "graph-load", "-");
    let (mut sources, entry_index) =
        modules::load_build_graph(sess, entry, search_paths, !aot_locations)?;
    let roots: Vec<_> = std::iter::once(entry.parent().unwrap_or(Path::new(".")).to_path_buf())
        .chain(search_paths.iter().cloned())
        .collect();
    #[cfg(target_os = "linux")]
    let inventory = if aot_locations
        && resource_request.is_none()
        && !sess.fixed_binding_build
        && sess.default_source_state.aot_request
        && !sess.experimental_stock_module_namespaces
        && default_aot::eligible(sess, true, false)
    {
        resources::sdist::discover(sess, &roots, &mut sources)?
    } else {
        resources::sdist::Inventory::default()
    };
    optional_sources::extend(
        sess,
        entry,
        &roots,
        &mut sources,
        distribution_payload,
        aot_locations,
    )?;
    let checked_imports = cil_import_plan::check(sess, &sources)?;
    stock_module_namespaces::validate(sess, &sources)?;
    stock_thin::validate(sess, &sources)?;
    crate::source_probe::write(sess, entry, &roots, &sources)?;
    // 加载函数返回不等于无语法诊断：沿用原有逐模块 stop_if_errors 边界。
    trace.mark("end", "graph-load", "-");
    // 一次闭图只扫描一次。JIT/AOT 共用完整语法资格，AOT 另须确认部署位置。
    let packages = default_package_globals::select(sess, &sources, &roots);
    let escaped = escaping_initialization::select(sess, &sources, &roots);
    let cycles = escaping_initialization::select_cycles(sess, &sources, &roots);
    let retries = escaping_initialization::recoverable(sess, &sources, &roots);
    let reflections = reflection_namespaces::select(sess, &sources, &roots);
    let nested_direct = crate::nested_direct_globals::select(sess, &sources, &roots);
    let mut explicit_owned =
        crate::nested_direct_globals::select_explicit(sess, &sources, entry_index, &roots)?;
    let direct_globals: Vec<_> = sources
        .iter()
        .enumerate()
        .filter_map(|(i, source)| {
            (packages.contains(&i)
                || module_environments::direct_globals_candidate(sess, source)
                || nested_direct.contains_key(&i))
            .then_some(i)
        })
        .collect();
    let existing_auto_owner = !direct_globals.is_empty()
        || !escaped.is_empty()
        || !cycles.is_empty()
        || !retries.is_empty()
        || !reflections.is_empty();
    let prior_automatic = default_aot::needed(sess, &sources);
    anyhow::ensure!(
        !sess.wheel_resources
            || (!existing_auto_owner
                && !prior_automatic
                && explicit_owned.is_empty()
                && resource_request.is_some()),
        "wheel 资源首切不授权自动/显式实例、候选源码或缺请求"
    );
    let receiver_incompatible = prior_automatic
        || resource_request.is_some()
        || (0..sources.len()).any(|i| packages.contains(&i))
        || !escaped.is_empty()
        || !cycles.is_empty()
        || !retries.is_empty()
        || !reflections.is_empty()
        || !nested_direct.is_empty()
        || !explicit_owned.is_empty();
    #[cfg(target_os = "linux")]
    let receiver_incompatible = receiver_incompatible || !inventory.is_empty();
    let receiver_star = receiver_star::Plan::select(
        sess,
        &sources,
        entry_index,
        &roots,
        &direct_globals,
        receiver_incompatible,
    )?;
    // 新真实发布/接收角色在旧Legacy资源、具名和其它自动域签发前进入唯一owner选择。
    let has_auto_owner = existing_auto_owner || !receiver_star.is_empty();
    let needs_glob_locations = aot_locations && has_auto_owner;
    if sess.discover_owned_closures && (has_auto_owner || prior_automatic) {
        sess.diagnostics.push(
            ryupy_base::Diagnostic::error(
                ryupy_base::Span::new(
                    sources[entry_index].parsed.file,
                    ryupy_base::TextRange::default(),
                ),
                "返回函数所有者发现不能混用旧自动实例或候选源码计划",
            )
            .with_code("E0100"),
        );
        stop_if_errors(sess)?;
    }
    let discovered =
        crate::nested_direct_globals::select_discovered(sess, &sources, entry_index, &roots)?;
    if let Some((ticket, proof)) = discovered.as_ref() {
        explicit_owned.insert(proof.index(), *ticket);
    }
    #[cfg(target_os = "linux")]
    let package_flow_graph =
        resource_request.is_none() && !prior_automatic && !has_auto_owner && inventory.is_empty();
    #[cfg(target_os = "linux")]
    let hard_locations = if aot_locations
        && resource_request.is_none()
        && !prior_automatic
        && !has_auto_owner
        && inventory.is_empty()
    {
        hard_package_locations::plan(sess, &sources, &roots, entry_index)
    } else {
        None
    };
    #[cfg(not(target_os = "linux"))]
    let hard_locations: Option<resources::ResourcePlan> = None;
    #[cfg(target_os = "linux")]
    let raw_named = hard_named_sites::collect(&sources);
    // 新嵌套实例选择不能使本来能签发的普通硬导入悄悄退回静态旧路。
    // 仅检查原无自动owner、当前唯一新增域为真实嵌套实例的同一图；
    // 不借用 hard_active（它仍要求无 Instance），也不发布额外来源权限。
    #[cfg(target_os = "linux")]
    if !raw_named.is_empty()
        && !nested_direct.is_empty()
        && direct_globals.iter().all(|i| {
            nested_direct.contains_key(i)
                && !packages.contains(i)
                && !module_environments::direct_globals_candidate(sess, &sources[*i])
        })
        && escaped.is_empty()
        && cycles.is_empty()
        && retries.is_empty()
        && reflections.is_empty()
        && !prior_automatic
        && resource_request.is_none()
        && inventory.is_empty()
    {
        let legacy_sources = if aot_locations {
            let plan = hard_package_locations::plan(sess, &sources, &roots, entry_index);
            plan.map(|plan| plan.selected)
        } else {
            hard_package_locations::candidates(sess, &sources, &roots, entry_index)
        };
        let legacy_sites =
            hard_named_sites::analyze(&sources, raw_named.clone(), legacy_sources.as_ref());
        if let Some(&(caller, site)) = raw_named.iter().find(|(caller, site)| {
            legacy_sites.callers.get(*caller).is_some_and(|sites| {
                sites.contains_key(&(site.range.start().to_usize(), site.range.end().to_usize()))
            })
        }) {
            let source = sources
                .iter()
                .find(|source| source.name == caller)
                .expect("硬导入站点的真实调用源码");
            sess.diagnostics.push(
                ryupy_base::Diagnostic::error(
                    ryupy_base::Span::new(source.parsed.file, site.range),
                    "普通嵌套 globals 与已认证具名/相对导入的同图执行尚未证明",
                )
                .with_code("E0100"),
            );
            stop_if_errors(sess)?;
        }
    }
    #[cfg(target_os = "linux")]
    let mut named_plan = if !raw_named.is_empty()
        && !prior_automatic
        && !has_auto_owner
        && resource_request.is_none()
    {
        let jit_locations = if !aot_locations {
            hard_package_locations::candidates(sess, &sources, &roots, entry_index)
        } else {
            None
        };
        hard_named_sites::analyze(
            &sources,
            raw_named,
            hard_locations
                .as_ref()
                .map(|p| &p.selected)
                .or(jit_locations.as_ref()),
        )
    } else {
        hard_named_sites::Plan::default()
    };
    #[cfg(not(target_os = "linux"))]
    let mut named_plan = hard_named_sites::Plan::default();
    let hard_active = hard_locations.is_some();
    let automatic = prior_automatic || hard_active;
    anyhow::ensure!(
        explicit_owned.is_empty() || (!automatic && !has_auto_owner),
        "显式普通公开cell不能借用其它自动来源计划"
    );
    anyhow::ensure!(
        !sess.native_aot_package || !automatic,
        "显式包不能复用自动来源计划"
    );
    // 仅真正产生新默认域时排除旧trace准入；无需求None路径仍传原布尔。
    // 翻译目录走静态载荷，不把新注册协议误计入 trace V1 的封闭入口。
    let locale_requested = crate::native_locales::requested(&sources);
    let trace_request = trace_product::graph(
        sess,
        sources[entry_index].parsed.file,
        sources.len(),
        entry_index,
        resource_request.is_some() || automatic || needs_glob_locations || locale_requested,
    )?;
    instance_modules::validate_selection(
        sess,
        &sources,
        entry_index,
        aot_locations,
        resource_request.is_some(),
        &roots,
    )?;
    let instance_star =
        legacy_star::instance::validate(sess, &sources, entry_index, aot_locations)?;
    let mut resource_plan = if sess.wheel_resources {
        #[cfg(any(
            all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
            all(target_os = "macos", target_arch = "aarch64")
        ))]
        {
            Some(resources::wheel::read(
                resource_request.context("wheel 资源缺请求")?,
                &sources,
                &roots,
                &sess.include_modules,
            )?)
        }
        #[cfg(not(any(
            all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
            all(target_os = "macos", target_arch = "aarch64")
        )))]
        anyhow::bail!("wheel 资源仅支持 Linux glibc x64 或 macOS arm64");
    } else {
        resource_request
            .map(|path| resources::ResourcePlan::read(path, &sources))
            .transpose()?
    };
    #[cfg(target_os = "linux")]
    if resource_plan.is_none() {
        resource_plan = inventory.plan(&sources)?;
    }
    let mut selected = if automatic {
        default_aot::selected(sess, &sources)?
    } else {
        Vec::new()
    };
    if needs_glob_locations {
        selected.extend_from_slice(&direct_globals);
        selected.extend(receiver_star.indices());
        let owned: std::collections::BTreeSet<usize> = escaped
            .iter()
            .chain(&cycles)
            .chain(&retries)
            .chain(reflections.keys())
            .copied()
            .collect();
        selected.extend(owned.into_iter().filter(|i| !direct_globals.contains(i)));
    }
    if let Some(plan) = hard_locations {
        resource_plan = Some(plan);
    } else if automatic || needs_glob_locations {
        if let Some(plan) = resource_plan.as_mut() {
            plan.add_automatic_locations(&sources)?;
        } else {
            resource_plan = Some(resources::ResourcePlan::automatic(&sources)?);
        }
    }
    let mut direct_capability = direct_globals.clone();
    direct_capability.extend(receiver_star.direct_indices());
    let validated_aot = if hard_active {
        // 此路无 Instance。原 validate_indices 还要求额外硬源包均有锚；它属于 Instance 的闭图合同。
        anyhow::ensure!(
            selected.is_empty() && sess.instance_modules.is_empty(),
            "普通包家族混入实例选择"
        );
        None
    } else if aot_locations && !explicit_owned.is_empty() {
        let selected: Vec<_> = explicit_owned.keys().copied().collect();
        instance_modules::validate_indices_nested(
            sess,
            &sources,
            entry_index,
            resource_plan.as_ref(),
            &selected,
            &[],
            &explicit_owned,
        )?
    } else if prior_automatic || needs_glob_locations {
        instance_modules::validate_indices_nested(
            sess,
            &sources,
            entry_index,
            resource_plan.as_ref(),
            &selected,
            &direct_capability,
            &nested_direct,
        )?
    } else {
        instance_modules::validate_aot(
            sess,
            &sources,
            entry_index,
            aot_locations,
            resource_plan.as_ref(),
        )?
    };
    let entry_file = sources[entry_index].parsed.file;
    let native_exceptions: Vec<_> =
        modules::native_exception_modules_for_build(entry, search_paths, &sources)
            .into_iter()
            .filter(|name| !cpython_provider::selected(sess, name))
            .collect();
    let mut units = Vec::new();
    let mut callable_units = std::collections::BTreeSet::new();
    let mut trace_proofs = Vec::new();
    let mut summaries = Vec::new();
    let plans: Vec<_> = sources
        .iter()
        .enumerate()
        .map(|(index, source)| {
            module_environments::plan_validated(
                sess,
                source,
                aot_locations,
                index,
                validated_aot.as_ref(),
                if let Some((ticket, proof)) = discovered.as_ref()
                    && proof.index() == index
                {
                    module_environments::AutomaticOwner::DiscoveredOwnedClosures(*ticket, proof)
                } else if let Some(&ticket) = explicit_owned.get(&index) {
                    module_environments::AutomaticOwner::ExplicitOwnedClosures(ticket)
                } else if let Some(&ticket) = nested_direct.get(&index) {
                    module_environments::AutomaticOwner::NestedDirectGlobals(ticket)
                } else if let Some(ticket) = receiver_star.receiver(index) {
                    module_environments::AutomaticOwner::ReceiverStar(ticket)
                } else if let Some(ticket) = receiver_star.publisher(index) {
                    module_environments::AutomaticOwner::StarPublisher(ticket)
                } else if direct_globals.contains(&index) {
                    module_environments::AutomaticOwner::DirectGlobals
                } else if escaped.contains(&index) {
                    module_environments::AutomaticOwner::EscapedExecution
                } else if cycles.contains(&index) {
                    module_environments::AutomaticOwner::CyclicExecution
                } else if retries.contains(&index) {
                    module_environments::AutomaticOwner::RecoveredExecution
                } else if let Some(&origin) = reflections.get(&index) {
                    module_environments::AutomaticOwner::ReflectedNamespace(origin)
                } else {
                    module_environments::AutomaticOwner::None
                },
            )
        })
        .collect();
    receiver_star.verify_plans(&sources, &plans)?;
    let fromlist = packages.fromlist(&sources);
    anyhow::ensure!(
        !hard_active
            || plans
                .iter()
                .all(|p| p.execution == ryupy_mir::ModuleExecutionKind::LegacySingleton),
        "普通包家族不能代替实例 AOT 验证"
    );
    if discovered.is_some() && !named_plan.callers.is_empty() {
        sess.diagnostics.push(
            ryupy_base::Diagnostic::error(
                ryupy_base::Span::new(
                    sources[entry_index].parsed.file,
                    ryupy_base::TextRange::default(),
                ),
                "返回函数所有者发现不能使已认证具名/相对导入站点失去证明",
            )
            .with_code("E0100"),
        );
        stop_if_errors(sess)?;
    }
    if plans
        .iter()
        .any(|p| p.execution != ryupy_mir::ModuleExecutionKind::LegacySingleton)
    {
        named_plan = hard_named_sites::Plan::default();
    }
    module_environments::record(sess, &sources, &plans);
    let candidate_names = sources
        .iter()
        .filter(|source| source.candidate)
        .map(|source| source.name.clone())
        .collect();
    let stars =
        instance_star.unwrap_or_else(|| legacy_star::plans(sess, &sources, &plans, &packages));
    #[cfg(target_os = "linux")]
    let package_flow = if package_flow_graph
        && plans
            .iter()
            .all(|p| p.execution == ryupy_mir::ModuleExecutionKind::LegacySingleton)
        && crate::package_flow_receivers::requested(&sources, &stars)
    {
        let live = if aot_locations {
            None
        } else {
            hard_package_locations::candidates(sess, &sources, &roots, entry_index)
        };
        let chosen = if hard_active {
            resource_plan.as_ref().map(|plan| &plan.selected)
        } else {
            live.as_ref()
        };
        crate::package_flow_receivers::plan(sess, &sources, &stars, chosen)
    } else {
        Default::default()
    };
    #[cfg(not(target_os = "linux"))]
    let package_flow = crate::package_flow_receivers::Plan::default();
    let mut package_captures = ordinary_mi::linked_diamond::transits::Captures::new();
    let mut linked_classes = if (aot_locations
        || cfg!(any(
            feature = "native-linked-diamond",
            feature = "native-declared-slots"
        )))
        && sess.cpython_provider.is_none()
        && sess.cpython_provider_state.plan.is_none()
        && !sess.experimental_stock_module_namespaces
        && !sess.experimental_stock_thin_functions
        && !sess.fixed_binding_build
    {
        // 不相干的 catalog/Instance 单元可存在，但不能成为普通用户类的证据。
        // 只允许硬活动源码；每个成员在下方必须产生真实普通构造，不能由候选或 stub 补位。
        ordinary_mi::linked_diamond::plan(
            aot_locations,
            sources.iter().zip(&plans).filter_map(|(source, plan)| {
                (source.hard
                    && !source.candidate
                    && source.catalog.is_none()
                    && !plan.instance_globals()
                    && matches!(
                        source.kind,
                        modules::SourceKind::ModuleFile | modules::SourceKind::Entry
                    )
                    && (source.kind != modules::SourceKind::Entry
                        || (ordinary_source::eligible(sess, source)
                            && ordinary_source::physical(source))))
                .then_some(source)
            }),
            #[cfg(not(any(
                feature = "native-linked-diamond",
                feature = "native-declared-slots"
            )))]
            &ordinary_mi::linked_diamond::transits::inputs::Inputs {
                sources: &sources,
                environments: &plans,
                roots: &roots,
                // 新包家族的位置只服务当前命名导入，不扩大已有C3包转发资格。
                resources: if hard_active {
                    None
                } else {
                    resource_plan.as_ref()
                },
            },
            &mut package_captures,
        )
    } else {
        Default::default()
    };
    let mut linked_functions =
        ordinary_mi::linked_diamond::functions::plan(&sources, &plans, &linked_classes);
    if !receiver_star.is_empty()
        && (!linked_classes.is_empty()
            || !linked_functions.is_empty()
            || !package_captures.is_empty())
    {
        return receiver_star::reject(
            sess,
            &sources[entry_index],
            "普通动态星号不得与未证静态类/函数跨模块捕获组合",
        );
    }
    #[cfg(feature = "native-instance-factory")]
    let mut registrations = Vec::new();
    let mut mapping = vec![None; sources.len()];
    if let Some(provider) = sess.cpython_provider_state.plan.as_mut() {
        provider.delegation.compiled_sources.clear();
    }
    for (index, (module, plan)) in sources.iter().zip(plans).enumerate() {
        if collect_manifest && !automatic {
            summaries.push(manifest::SourceSummary::new(u32::try_from(index)?, module));
        }
        let is_delegated_entry = index == entry_index
            && sess
                .cpython_provider_state
                .plan
                .as_ref()
                .is_some_and(|p| p.delegation.entry_script.is_some());
        // 真正已选Instance的编译失败必须硬停，不能借soft候选吞掉AOT证明失败。
        #[cfg(feature = "native-instance-factory")]
        let direct = if automatic || is_delegated_entry || index == entry_index {
            None
        } else {
            module_factory::admit(sess, module, &plan)
        };
        #[cfg(not(feature = "native-instance-factory"))]
        let direct = None;
        let compiled = if is_delegated_entry {
            let (stub_parsed, _) = ryupy_syntax::parse(module.parsed.file, "");
            let stub = modules::SourceModule {
                candidate: module.candidate,
                hard: module.hard,
                catalog: None,
                parse_diagnostics: Vec::new(),
                kind: module.kind,
                resource_discovery: None,
                resolved_source_path: module.resolved_source_path.clone(),
                name: module.name.clone(),
                package: module.package.clone(),
                file: module.file.clone(),
                logical_source: module.logical_source.clone(),
                parsed: stub_parsed,
                text: String::new(),
            };
            Some(compile_module(
                sess,
                &stub,
                &native_exceptions,
                (
                    &plan,
                    &Default::default(),
                    false,
                    None,
                    None,
                    None,
                    None,
                    None,
                    &[],
                    &[],
                ),
                trace,
                trace_request,
                (sources.len() > 1, &fromlist),
            )?)
        } else {
            let compile = |sess: &mut Session| {
                compile_module(
                    sess,
                    module,
                    &native_exceptions,
                    (
                        &plan,
                        stars.for_module(&module.name),
                        stars.package_key_guards(module),
                        direct,
                        linked_classes.get(&module.name),
                        linked_functions.get(&module.name),
                        package_captures.get(&module.name),
                        named_plan.callers.get(&module.name),
                        package_flow.for_module(index),
                        receiver_star.sites(index),
                    ),
                    trace,
                    trace_request,
                    (sources.len() > 1, &fromlist),
                )
            };
            if direct.is_some()
                || sess.experimental_stock_module_namespaces
                || (automatic && selected.contains(&index))
            {
                Some(compile(sess)?)
            } else {
                optional_sources::compile(sess, module, compile)?
            }
        };
        let Some(CompiledModule {
            lexical_dict_markers,
            trace_proof,
            mut program,
            exports,
            protected_exports,
        }) = compiled
        else {
            continue;
        };
        if nested_direct.contains_key(&index) {
            crate::nested_direct_globals::validate_unit(sess, module, &program)?;
        }
        if explicit_owned.contains_key(&index) {
            crate::nested_direct_globals::validate_explicit_unit(sess, module, &plan, &program)?;
        }
        if aot_locations && plan.instance_globals() && instance_modules::inspect_profile(sess) {
            if let Err(errors) = ryupy_mir::inspect_instance_contract::validate(&program) {
                sess.diagnostics.push(
                    ryupy_base::Diagnostic::error(
                        ryupy_base::Span::new(module.parsed.file, ryupy_base::TextRange::default()),
                        format!("inspect Instance AOT后置证明失败：{}", errors.join("；")),
                    )
                    .with_code("E0100"),
                );
                stop_if_errors(sess)?;
            }
        }
        if let Some(sites) = package_captures.remove(&module.name) {
            ordinary_mi::linked_diamond::transits::finish(&sites, &program)?;
        }
        if let Some(sites) = linked_functions.remove(&module.name) {
            let instance_issuer = aot_locations
                && sites.provider_only()
                && plan.proves_file_definition(index, module);
            anyhow::ensure!(
                trace_proof.is_none() && (!plan.instance_globals() || instance_issuer),
                "普通函数凭据必须在原始硬源码及对应执行模式发射"
            );
        }
        if let Some(family) = linked_classes.remove(&module.name) {
            anyhow::ensure!(trace_proof.is_none(), "普通类图不能借用 trace 构造");
            ordinary_mi::linked_diamond::select(sess, module, &mut program, &family);
            stop_if_errors(sess)?;
            let setters = ordinary_mi::linked_diamond::setter_receipts::validate(
                module, &program, &exports, &family,
            )?;
            let properties = ordinary_mi::linked_diamond::property_receipts::validate(
                module, &program, &family,
            )?;
            ordinary_mi::linked_diamond::combined_receipts::validate(
                module, &program, &exports, &family, setters, properties,
            )?;
        }
        #[cfg(feature = "native-abc-views")]
        if !plan.instance_globals()
            && trace_proof.is_none()
            && sess.cpython_provider.is_none()
            && sess.cpython_provider_state.plan.is_none()
            && native_exceptions.contains(&"collections.abc")
        {
            ordinary_mi::select_view_classes(module, &mut program);
        }
        if aot_locations {
            if !plan.instance_globals()
                && trace_proof.is_none()
                && sess.cpython_provider.is_none()
                && sess.cpython_provider_state.plan.is_none()
            {
                ordinary_mi::select_sibling_classes(module, &mut program);
                if native_exceptions.contains(&"collections.abc") {
                    ordinary_mi::select_static_view_layouts(module, &mut program);
                }
            }
            ordinary_mi::reject_emitted_aot(
                sess,
                module,
                &program,
                !plan.instance_globals() && native_exceptions.contains(&"collections.abc"),
                !plan.instance_globals() && lexical_dict_markers,
            );
            stop_if_errors(sess)?;
        }
        mapping[index] = Some(u32::try_from(units.len())?);
        if collect_manifest && automatic {
            summaries.push(manifest::SourceSummary::new(
                u32::try_from(units.len())?,
                module,
            ));
        }
        ryupy_mir::source_provenance::require_program(&program)
            .map_err(|errors| anyhow::anyhow!(errors.join("\n")))?;
        if let Some(proof) = trace_proof {
            trace_proofs.push(proof);
        }
        if is_delegated_entry {
            sess.module_environment_report[index].compiled = false;
            sess.module_environment_report[index].execution = "CPythonDelegatedEntry".into();
            sess.module_environment_report[index].reason = "explicit-cpython-entry".into();
        } else {
            sess.module_environment_report[index].compiled = true;
        }
        let bundled_location = if !is_delegated_entry
            && let Some(provider) = sess.cpython_provider_state.plan.as_mut()
        {
            let relative = bundled_sources::bundled_relative_path(
                provider.delegation.bundle_data.layout_root(),
                module,
            )?;
            provider.delegation.compiled_sources.push(
                cpython_provider::delegation::DelegatedEntry {
                    source: module.resolved_source_path.clone(),
                    destination: relative.clone(),
                },
            );
            Some(ryupy_mir::ModuleLocation::BundleRelative(format!(
                "python/{relative}"
            )))
        } else {
            None
        };
        // 显式资源元数据是源码锚点权威；provider仍保源码部署/审计，但不能覆盖该位置。
        let location = if aot_locations
            && (resource_request.is_some() || bundled_location.is_none())
            && let Some(relative) = resource_plan
                .as_ref()
                .and_then(|plan| plan.module_location(index as u32))
        {
            ryupy_mir::ModuleLocation::ExecutableRelative(relative.to_owned())
        } else if let Some(location) = bundled_location {
            location
        } else if !aot_locations {
            ryupy_mir::ModuleLocation::SourceAbsolute(
                module
                    .resolved_source_path
                    .to_str()
                    .context("模块源码绝对路径必须可表示为 UTF-8")?
                    .to_owned(),
            )
        } else {
            ryupy_mir::ModuleLocation::LegacyDiagnostic
        };
        if let Some(validated) = &validated_aot {
            validated.validate_location(sess, index, module, &location)?;
        }
        #[cfg(feature = "native-instance-factory")]
        if let Some(site) = direct {
            anyhow::ensure!(!automatic && !is_delegated_entry && index != entry_index);
            let record = module_factory::Record::new(
                site,
                module,
                units.len(),
                plan.capabilities,
                &location,
                aot_locations,
                resource_plan
                    .as_ref()
                    .and_then(|p| p.module_location(index as u32)),
            )?;
            record.check(
                &program.functions[program.entry],
                program.entry,
                program.functions.iter(),
                |id| ryupy_mir::source_provenance::for_function(&program.globals, id),
            )?;
            registrations.push(record);
        }
        // 以真实生成的模块 MIR 为准；不从 Python 名称、回调形状或引用计数推测逃逸。
        if program.functions.iter().any(|(id, _)| id != program.entry)
            || !program.classes.is_empty()
        {
            callable_units.insert(module.name.clone());
        }
        units.push((
            program,
            ryupy_mir::UnitMeta {
                instance_capabilities: plan.capabilities,
                execution: plan.execution,
                environment_reason: if is_delegated_entry {
                    "explicit-cpython-entry".into()
                } else {
                    plan.reason.clone()
                },
                protected_exports,
                name: module.name.clone(),
                package: module.package.clone(),
                file: module.file.clone(),
                location,
                file_backed_by_global: true,
                is_package: module.kind == modules::SourceKind::Package,
                exports,
            },
        ));
    }
    anyhow::ensure!(package_captures.is_empty(), "类图的包读取未发射");
    ordinary_mi::linked_diamond::finish_plan(&linked_classes)?;
    anyhow::ensure!(
        linked_functions.is_empty(),
        "ordinary function source not emitted"
    );
    trace.mark("begin", "link", "-");
    let emitted_entry = if automatic {
        mapping[entry_index].context("入口不能延期")? as usize
    } else {
        entry_index
    };
    let mut linked = trace_product::link(sess, entry_file, units, emitted_entry, trace_proofs)?;
    stars.link_publication(&mut linked)?;
    escaping_initialization::bind_reentry_guard(
        sess,
        &sources,
        &roots,
        &callable_units,
        &mut linked,
    );
    linked.native_modules = native_module_requirements::freeze(sess, &sources, true);
    linked.external_provider = sess
        .cpython_provider_state
        .plan
        .as_ref()
        .map(|_| cpython_provider::CONFIG.to_owned());
    linked.native_locales = crate::native_locales::freeze(
        sess.native_locales.as_deref(),
        locale_requested,
        &linked,
        sess.fixed_binding_build,
    )?;
    linked.distribution_metadata = sess.default_source_state.plan.payload.clone();
    linked.candidate_modules = candidate_names;
    linked.warm_source_pairs = warm_source_pairs::plan(sess, &sources, &linked);
    linked.hard_named_sources = named_plan.participants;
    package_flow.link(&sources, &mapping, &mut linked)?;
    receiver_star.link(&sources, &mapping, &mut linked)?;
    linked.optional_sources = if automatic {
        let plan = resource_plan.as_mut().context("自动位置计划丢失")?;
        let (payload, audit) =
            default_aot::finish(sess, &sources, &selected, mapping, plan, hard_active)?;
        plan.automatic = Some(audit);
        sess.default_source_state.plan.generated_payload = Some(payload.clone());
        Some(payload)
    } else {
        sess.default_source_state.plan.runtime_payload()?
    };
    linked.metadata_unavailable = sess.default_source_state.plan.metadata_unavailable.clone();
    trace.mark("end", "link", "-");
    trace.mark("begin", "export-check", "-");
    check_linked_exports(sess, &linked, entry_file)?;
    #[cfg(feature = "native-instance-factory")]
    for record in &registrations {
        record.linked(&linked)?;
    }
    if sess.native_aot_package {
        let proof = validated_aot.as_ref().context("缺少显式包来源证明")?;
        anyhow::ensure!(
            linked.external_provider.is_none()
                && linked.optional_sources.is_none()
                && linked.candidate_modules.is_empty()
                && linked.modules.iter().count() == sources.len(),
            "单包封闭图改变"
        );
        for (index, ((_, m), src)) in linked.modules.iter().zip(&sources).enumerate() {
            proof.validate_location(sess, index, src, &m.location)?;
            let selected = proof.package_at(index, src);
            anyhow::ensure!(
                m.name == src.name
                    && m.package == src.package
                    && m.is_package == selected
                    && m.instance_capabilities.package_globals == selected
                    && (m.execution == ryupy_mir::ModuleExecutionKind::InstanceGlobals) == selected,
                "链接后模块身份或执行域改变"
            );
        }
    }
    if sess.experimental_stock_module_namespaces {
        // 实际完成的编译计划随provider产品保留；不靠运行期模块名猜测哪些模块用了权威字典。
        let audit = serde_json::json!({"profile": "experimental-stock-module-namespaces",
            "modules": sess.module_environment_report});
        let provider = sess
            .cpython_provider_state
            .plan
            .as_mut()
            .context("权威模块字典provider丢失")?;
        if provider.dependency_report.is_null() {
            provider.dependency_report = serde_json::json!({});
        }
        provider.dependency_report["module_namespaces"] = audit;
    }
    if let Some(checked) = checked_imports {
        checked.finish(sess, &sources, &linked)?;
    }
    trace.mark("end", "export-check", "-");
    Ok((linked, summaries, resource_plan))
}
