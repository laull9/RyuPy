//! 单模块前端、中端和最终验证；链接器按已选择的实际来源调用。
use super::*;

type CompileModuleInputs<'a> = (
    &'a module_environments::ModuleEnvironmentPlan<'a>,
    &'a ryupy_hir::legacy_star::Leaves,
    bool,
    Option<ryupy_hir::instance_factory::Site<'a>>,
    Option<&'a std::collections::BTreeMap<String, String>>,
    Option<&'a ordinary_mi::linked_diamond::functions::FunctionSites>,
    Option<&'a ordinary_mi::linked_diamond::transits::Sites>,
    Option<&'a hard_named_sites::Sites>,
    native_callable_selection::Plan<'a>,
);

/// 运行前端 + 中端，返回 MIR。任何阶段出错都在阶段边界停止。
/// 编译一个模块到 MIR，并在阶段边界检查诊断。
pub(super) fn compile_module(
    sess: &mut Session,
    module: &modules::SourceModule,
    native_exceptions: &[&str],
    (
        plan,
        leaves,
        package_key_guards,
        direct,
        linked,
        functions,
        package_captures,
        named_sites,
        frozen_callables,
    ): CompileModuleInputs<'_>,
    trace: &stage_trace::StageTrace,
    trace_request: trace_product::Request,
    (generic_defaults, fromlist): (bool, &ryupy_hir::NativeFromListTargets),
) -> Result<CompiledModule> {
    let info = ryupy_hir::ModuleInfo {
        stock_thin_functions: sess.experimental_stock_thin_functions,
        foreign_class_construction: sess.cpython_provider.is_some(),
        introspection_profile: crate::instance_modules::inspect_profile(sess),
        instance_globals: plan.instance_globals(),
        instance_capabilities: plan.capabilities,
        name: module.name.clone(),
        package: module.package.clone(),
        file: module.file.clone(),
        resolve_file_at_runtime: true,
    };
    trace.mark("begin", "hir", &module.name);
    #[cfg(feature = "native-forward")]
    let sites = sess
        .frozen_forward_bank
        .as_ref()
        .map(|bank| bank.sites(module, &info))
        .transpose()?
        .flatten();
    // 仅由真实文件入口的图角色签发；不改变显式/外来/固定绑定/trace能力。
    let native_script = module.kind == modules::SourceKind::Entry
        && module.hard
        && !module.candidate
        && module.catalog.is_none()
        && module.parse_diagnostics.is_empty()
        && module.logical_source == format!("entry/{}", module.file)
        && module_environments::default_direct_allowed(sess);
    let (mut hir, diags) = ryupy_hir::lower::lower_with_file_role(
        direct,
        #[cfg(feature = "native-forward")]
        sites,
        &module.parsed,
        &info,
        &module.text,
        native_exceptions,
        leaves,
        package_key_guards,
        native_script,
    );
    hir.native_fromlist_targets = fromlist.clone();
    if !hir.legacy_facade
        && !plan.instance_globals()
        && let Some(sites) = named_sites
    {
        hir.hard_named_sites = sites.clone();
    }
    sess.diagnostics.extend(diags);
    stop_if_errors(sess)?;
    if let Some(sites) = package_captures {
        ordinary_mi::linked_diamond::transits::mark(&mut hir, sites)?;
    }
    if let Some(family) = linked {
        ordinary_mi::linked_diamond::preserve_linked_dictionary_layout(module, &mut hir, family)?;
        ordinary_mi::linked_diamond::mark_descriptors(module, &mut hir, family)?;
        ordinary_mi::linked_diamond::qualified::mark(module, &mut hir, family)?;
    }
    if let Some(sites) = functions {
        ordinary_mi::linked_diamond::functions::mark(&mut hir, sites)?;
    }
    if (plan.automatic || plan.capabilities.provider_namespace) && !hir.protected_exports.is_empty()
    {
        bail!("内部错误：实例计划仍依赖静态异常导出保护");
    }
    trace.mark("end", "hir", &module.name);

    trace.mark("begin", "type-check", &module.name);
    let mutable_targets = frozen_callables.mutable_targets(&hir);
    let (types, diags) =
        ryupy_ty::check_module_with_mutable_public_functions(&hir, &mutable_targets);
    sess.diagnostics.extend(diags);
    stop_if_errors(sess)?;
    trace.mark("end", "type-check", &module.name);

    if let Some(compiled) = trace_product::compile(sess, &hir, &types, plan, trace, trace_request)?
    {
        return Ok(compiled);
    }
    trace.mark("begin", "mir-build", &module.name);
    let (mut mir, exports, diags) = if frozen_callables.selected {
        ryupy_mir::build_program_with_callable_bindings(
            &hir,
            &types,
            generic_defaults,
            &mutable_targets,
        )
    } else if generic_defaults {
        ryupy_mir::build::build_program_with_generic(&hir, &types)
    } else {
        ryupy_mir::build_program(&hir, &types)
    };
    sess.diagnostics.extend(diags);
    stop_if_errors(sess)?;
    if !hir.linked_class_sites.qualified_bases.is_empty() {
        ordinary_mi::linked_diamond::qualified::finish(&hir, &mir)?;
    }
    trace.mark("end", "mir-build", &module.name);
    // A folded branch must not turn an uncertified declaration into a signed site.
    #[cfg(feature = "native-type-factory")]
    if hir.classes.iter().any(|(_, class)| class.owned_type) {
        ryupy_mir::source_provenance::require_program(&mir)
            .map_err(|errors| anyhow::anyhow!(errors.join("\n")))?;
    }
    trace.mark("begin", "pipeline", &module.name);
    let passes = accumulator_options::pipeline(sess, plan)?;
    if sess.diagnostic_stages {
        ryupy_mir::passes::run_pipeline_observed(
            &mut mir,
            &passes,
            &mut stage_trace::PassTrace::new(trace, &module.name),
        )
    } else {
        ryupy_mir::passes::run_pipeline(&mut mir, &passes)
    }
    .map_err(|e| anyhow::anyhow!(e))?;
    trace.mark("end", "pipeline", &module.name);
    trace.mark("begin", "final-validate", &module.name);
    if let Err(errs) = ryupy_mir::validate::validate(&mir) {
        bail!("内部错误：MIR 验证失败\n{}", errs.join("\n"));
    }
    trace.mark("end", "final-validate", &module.name);
    trace.mark("result", "trace-legacy", &module.name);
    Ok(CompiledModule {
        trace_proof: None,
        lexical_dict_markers: ordinary_mi::lexical_dict_markers(&hir),
        program: mir,
        exports,
        protected_exports: hir.protected_exports,
    })
}
