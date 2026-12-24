//! 编译流水线编排。
//!
//! driver 是唯一「知道所有阶段」的 crate：负责读文件、按顺序调用各阶段、在阶段边界检查诊断、
//! 写出产物、调用 `dotnet`。各阶段 crate 之间互不调用对方的入口函数。
//!
//! ```text
//! .py ─parse→ AST ─lower→ HIR ─check→ HIR+Types ─build→ MIR ─passes→ MIR ─codegen→ .dll
//! ```

mod accumulator_options;
mod cpython_inventory;
mod cpython_jit;
mod cpython_provider;
mod embedded_runtime;
pub mod onefile;
mod onefile_publication;
mod runtime_assets;
mod user_cache;
pub use cpython_provider::CPythonProviderState;
pub use onefile_publication::build_onefile;
mod aot;
mod aot_layout;
mod binding_build;
mod binding_sources;
pub mod dotnet;
/// 内嵌运行时及第三方组件的许可证文本，无需准备缓存或.NET环境。
pub fn runtime_licenses() -> &'static str {
    embedded_runtime::licenses()
}
mod dump;
pub use dump::dump;
mod default_aot;
mod default_package_globals;
mod escaping_initialization;
mod hard_named_sites;
#[cfg(target_os = "linux")]
mod hard_package_locations;
#[cfg(target_os = "linux")]
mod hard_relative_sites;
mod legacy_star;
mod linked_compile;
mod native_locales;
mod native_module_requirements;
#[cfg(test)]
mod native_module_requirements_tests;
mod nested_direct_globals;
mod reflection_namespaces;
mod returned_owner;
mod warm_source_pairs;
use linked_compile::compile_linked_traced;
mod distribution_metadata;
mod flow_alias_slots;
mod instance_modules;
mod module_environments;
#[cfg(feature = "native-instance-factory")]
mod module_factory;
mod module_hints;
mod ordinary_annotations;
mod ordinary_mi;
mod ordinary_source;
mod package_flow_receivers;
pub use module_environments::{ModuleEnvironmentDecision, ModuleEnvironmentPolicy};
#[cfg(feature = "native-forward")]
pub mod frozen_forward;
mod manifest;
mod manifest_files;
mod manifest_sdk;
pub mod modules;
mod native_binding;
mod native_binding_manifest;
pub mod python_selection;
mod resources;
pub mod runtime;
mod stage_trace;
mod diagnostic_report;
#[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
mod diagnostic_linked_mir;
mod trace_product;
pub use trace_product::TraceEntry;

use std::path::{Path, PathBuf};

mod macos_app;
pub use macos_app::build_macos_app;

use anyhow::{Context, Result, bail};
use ryupy_base::FileId;

mod optional_sources;
pub use optional_sources::DefaultSourceState;
mod cil_import_plan;
mod interface_catalog;
mod session;
mod source_catalog;
mod source_probe;
mod source_scan;
mod stock_module_namespaces;
mod stock_thin;
pub use source_probe::probe_sources;
mod application_layout;
mod application_native_relocate;
mod bundled_sources;
mod jit_apphost;
mod source_deployment;
pub use session::Session;

/// 编译因用户代码错误而中止（诊断已存入 [`Session`]）。区别于 IO 等内部错误。
/// CLI 通过 `err.is::<HasErrors>()` 判断只需打印诊断、不必再打印错误链。
#[derive(Debug)]
pub struct HasErrors;

impl std::fmt::Display for HasErrors {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("编译失败，存在错误")
    }
}

impl std::error::Error for HasErrors {}

/// `ryupy dump --emit <stage>` 的阶段。
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Stage {
    Ast,
    Hir,
    Types,
    Mir,
    Cil,
}

#[derive(Debug, Clone)]
pub struct BuildOptions {
    pub input: PathBuf,
    /// JIT为产物目录；AOT为 `<stem>.build/.dist` 的共同ROOT（CLI默认源目录）。
    pub out_dir: PathBuf,
    pub aot: bool,
    /// 额外的模块搜索根（等价于 `sys.path` 的其它条目）；入口文件所在目录始终排在最前。
    pub search_paths: Vec<PathBuf>,
}

/// 构建产物（布局见 docs/architecture.md「产物布局」）。
#[derive(Debug, Clone)]
pub struct Artifacts {
    pub dll: PathBuf,
    pub native_exe: Option<PathBuf>,
    /// 仅本次完整 Native AOT 编译成功后返回的可搬迁清单。
    pub manifest: Option<PathBuf>,
}

/// 单模块产物与跨模块绑定契约，一同交给链接器。
struct CompiledModule {
    lexical_dict_markers: bool,
    trace_proof: Option<ryupy_mir::generator_product::Proof>,
    program: ryupy_mir::Program,
    exports: Vec<ryupy_mir::ModuleExport>,
    protected_exports: Vec<String>,
}

type CompileModuleInputs<'a> = (
    &'a module_environments::ModuleEnvironmentPlan<'a>,
    &'a ryupy_hir::legacy_star::Leaves,
    bool,
    Option<ryupy_hir::instance_factory::Site<'a>>,
    Option<&'a std::collections::BTreeMap<String, String>>,
    Option<&'a ordinary_mi::linked_diamond::functions::FunctionSites>,
    Option<&'a ordinary_mi::linked_diamond::transits::Sites>,
    Option<&'a hard_named_sites::Sites>,
    &'a [ryupy_hir::legacy_star::PackageFlowEdge],
);

/// 同一真实文件角色供最终降级和无授权的来源发现预览复用。
fn ordinary_file_roles(
    sess: &Session,
    module: &modules::SourceModule,
    leaves: &ryupy_hir::legacy_star::Leaves,
) -> (bool, bool, bool) {
    // 仅由真实文件入口的图角色签发；不改变显式/外来/固定绑定/trace能力。
    let native_script = module.kind == modules::SourceKind::Entry
        && module.hard
        && !module.candidate
        && module.catalog.is_none()
        && module.parse_diagnostics.is_empty()
        && module.logical_source == format!("entry/{}", module.file)
        && module_environments::default_direct_allowed(sess);
    let flow_alias_role =
        ryupy_hir::legacy_star::has_flow_alias_conflicts(&module.parsed, &module.package, leaves)
            && ordinary_source::eligible(sess, module)
            && ordinary_source::physical(module);
    (
        native_script,
        ordinary_annotations::source_role(sess, module),
        flow_alias_role,
    )
}

/// 运行前端 + 中端，返回 MIR。任何阶段出错都在阶段边界停止。
/// 编译一个模块到 MIR，并在阶段边界检查诊断。
fn compile_module(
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
        package_flow_sites,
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
    // 新删除流限真实普通顶层文件及入口；其余接收端仍看原有三种证明。
    let filtered;
    let leaves = if leaves.values().any(|p| p.requires_deletion_flow())
        && (!module.package.is_empty()
            || plan.instance_globals()
            || !ordinary_source::eligible(sess, module)
            || !ordinary_source::physical(module))
    {
        filtered = leaves
            .iter()
            .filter(|(_, p)| !p.requires_deletion_flow())
            .map(|(n, p)| (n.clone(), p.clone()))
            .collect();
        &filtered
    } else {
        leaves
    };
    let (native_script, annotation_role, flow_alias_role) =
        ordinary_file_roles(sess, module, leaves);
    let (mut hir, diags) = ryupy_hir::lower::lower_with_package_flow_role(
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
        annotation_role,
        flow_alias_role,
        package_flow_sites,
    );
    hir.native_fromlist_targets = fromlist.clone();
    if !hir.legacy_facade
        && !plan.instance_globals()
        && let Some(sites) = named_sites
    {
        hir.hard_named_sites = sites.clone();
    }
    if let Some(witness) = plan.discovery_witness(module)
        && (!diags.is_empty() || !returned_owner::verify_final(&hir, witness))
    {
        sess.diagnostics.push(
            ryupy_base::Diagnostic::error(
                ryupy_base::Span::new(module.parsed.file, ryupy_base::TextRange::default()),
                "返回函数所有者在最终真实HIR中无法重证同源分支与定义位置",
            )
            .with_code("E0100"),
        );
        stop_if_errors(sess)?;
    }
    if plan.proves_owned_closure_source(module) {
        ryupy_hir::mark_owned_closure_sites(&mut hir);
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
    sess.diagnostics
        .extend(flow_alias_slots::validate_linked(&hir));
    stop_if_errors(sess)?;
    if (plan.automatic || plan.capabilities.provider_namespace) && !hir.protected_exports.is_empty()
    {
        bail!("内部错误：实例计划仍依赖静态异常导出保护");
    }
    trace.mark("end", "hir", &module.name);

    trace.mark("begin", "type-check", &module.name);
    let (types, diags) = ryupy_ty::check_module(&hir);
    sess.diagnostics.extend(diags);
    stop_if_errors(sess)?;
    trace.mark("end", "type-check", &module.name);

    if let Some(compiled) = trace_product::compile(sess, &hir, &types, plan, trace, trace_request)?
    {
        return Ok(compiled);
    }
    trace.mark("begin", "mir-build", &module.name);
    let (mut mir, exports, diags) = if generic_defaults {
        ryupy_mir::build::build_program_with_generic(&hir, &types)
    } else {
        ryupy_mir::build_program(&hir, &types)
    };
    sess.diagnostics.extend(diags);
    stop_if_errors(sess)?;
    sess.diagnostics
        .extend(flow_alias_slots::validate_mir(&hir, &mir, &exports));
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

/// 编译整个模块图，返回合并后的程序。
#[cfg(test)]
fn compile_linked(
    sess: &mut Session,
    entry: &Path,
    search_paths: &[PathBuf],
    collect_manifest: bool,
    resource_request: Option<&Path>,
) -> Result<(
    ryupy_mir::LinkedProgram,
    Vec<manifest::SourceSummary>,
    Option<resources::ResourcePlan>,
)> {
    compile_linked_locations(
        sess,
        entry,
        search_paths,
        collect_manifest,
        resource_request,
        collect_manifest,
    )
}
// JIT 也收真实来源摘要，但不能因此把 __file__ 位置误切成 AOT 路径。
fn compile_linked_locations(
    sess: &mut Session,
    entry: &Path,
    search_paths: &[PathBuf],
    collect_manifest: bool,
    resource_request: Option<&Path>,
    aot_locations: bool,
) -> Result<(
    ryupy_mir::LinkedProgram,
    Vec<manifest::SourceSummary>,
    Option<resources::ResourcePlan>,
)> {
    let trace = stage_trace::StageTrace::new(sess.diagnostic_stages);
    compile_linked_traced(
        sess,
        entry,
        search_paths,
        collect_manifest,
        resource_request,
        aot_locations,
        &trace,
    )
}

/// 链接后的导出 guard 也必须验证，避免错误字段 ID 或栈类型进入 codegen。
fn check_linked_exports(
    sess: &mut Session,
    linked: &ryupy_mir::LinkedProgram,
    file: FileId,
) -> Result<()> {
    if let Err(errors) = ryupy_mir::source_provenance::require_linked(linked) {
        for error in errors {
            sess.diagnostics.push(
                ryupy_base::Diagnostic::error(
                    ryupy_base::Span::new(
                        file,
                        ryupy_base::TextRange::empty(ryupy_base::TextSize::new(0)),
                    ),
                    format!("内部 MIR 导出契约验证失败：{error}"),
                )
                .with_code("E0399"),
            );
        }
    }
    stop_if_errors(sess)
}

fn stop_if_errors(sess: &Session) -> Result<()> {
    if sess.diagnostics.has_errors() {
        return Err(HasErrors.into());
    }
    Ok(())
}

fn assembly_name(input: &Path) -> String {
    input
        .file_stem()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_else(|| "main".to_owned())
}

/// 编译一个 `.py` 文件为 `.dll`（可选再做 Native AOT）。
pub fn build(sess: &mut Session, opts: &BuildOptions) -> Result<Artifacts> {
    build_with_resources(sess, opts, None)
}

/// 资源计划与原生绑定共同进入构建及发布流程，声明错误在输出写入前拒绝。
pub fn build_configured(
    sess: &mut Session,
    opts: &BuildOptions,
    resources: Option<&Path>,
    binding: Option<&Path>,
) -> Result<Artifacts> {
    accumulator_options::validate(sess)?;
    anyhow::ensure!(
        resources.is_none() || opts.aot,
        "--resources 仅可与 --aot 同用"
    );
    anyhow::ensure!(
        !sess.wheel_resources || binding.is_none(),
        "wheel 资源不支持原生绑定"
    );
    if let Some(path) = binding {
        anyhow::ensure!(sess.diagnostic_linked_mir.is_none(), "linked MIR diagnostic excludes native binding");
        return if opts.aot {
            aot_layout::build(opts, |inner, owned| {
                binding_build::build_in_attempt(sess, inner, path, resources, owned)
            })
        } else {
            cpython_jit::build(opts, |inner| binding_build::build(sess, inner, path))
        };
    }
    build_with_resources(sess, opts, resources)
}

/// 显式资源仅用于本次 AOT 编译；旧 build/低层 DLL 发布不伪造资源来源。
pub fn build_with_resources(
    sess: &mut Session,
    opts: &BuildOptions,
    resource_request: Option<&Path>,
) -> Result<Artifacts> {
    accumulator_options::validate(sess)?;
    anyhow::ensure!(
        resource_request.is_none() || opts.aot,
        "--resources 仅可与 --aot 同用"
    );
    if let Some(mut diagnostic) = diagnostic_report::Target::prepare(sess, opts, resource_request)? {
        // 既有发布事务保持权威；仅事务成功后提交私有诊断，不进入产物树。
        let artifacts = if opts.aot {
            aot_layout::build(opts, |inner, owned| build_with_resources_inner(sess, inner, resource_request, Some(owned), Some(&mut diagnostic)))?
        } else {
            cpython_jit::build(opts, |inner| build_with_resources_inner(sess, inner, resource_request, None, Some(&mut diagnostic)))?
        };
        diagnostic.finish();
        return Ok(artifacts);
    }
    if sess.wheel_resources {
        anyhow::ensure!(
            opts.aot
                && resource_request.is_some()
                && !sess.legacy_onefile_layout
                && !sess.detached_onefile
                && !sess.fixed_binding_build
                && sess.cpython_provider.is_none()
                && sess.native_locales.is_none()
                && sess.distribution_metadata.is_none()
                && sess.bundle_data.is_none()
                && sess.instance_modules.is_empty()
                && !sess.instance_direct_globals
                && !sess.instance_owned_closures
                && !sess.discover_owned_closures
                && !sess.native_aot_package
                && !sess.experimental_package_globals
                && !sess.experimental_stock_thin_functions
                && !sess.experimental_stock_module_namespaces
                && !sess.trace_product_v1
                && !sess.cpython_entry
                && sess.cpython_modules.is_empty()
                && sess.cpython_dynamic_modules.is_empty()
                && sess.cpython_native_components.is_none()
                && !sess.require_cil_import_plan
                && !sess.omit_compiled_sources
                && sess.experimental_instance_star_source.is_none()
                && !sess.experimental_instance_star_overlap
                && sess.experimental_instance_star_plan.is_none()
                && sess.module_environment_policy == ModuleEnvironmentPolicy::CatalogOnly
                && !sess.experimental_direct_accumulator
                && !sess.experimental_foreach_accumulator
                && !sess.experimental_records_increment
                && !sess.experimental_leaf_inline
                && !sess.diagnostic_scalar_slp
                && !sess.experimental_packed_slp
                && sess.exclude_site_hook.is_none()
                && !sess.strip_libpython_debug
                && !sess.compact_provider_report,
            "wheel 资源只接受普通原生显式目录发布"
        );
        #[cfg(feature = "native-forward")]
        anyhow::ensure!(
            sess.frozen_forward_bank.is_none(),
            "wheel 资源不接受实验性转发"
        );
        #[cfg(feature = "native-text-abi")]
        anyhow::ensure!(
            !sess.experimental_native_text_abi,
            "wheel 资源不接受实验性文本ABI"
        );
        #[cfg(any(
            all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
            all(target_os = "macos", target_arch = "aarch64")
        ))]
        return aot_layout::build_wheel(opts, |inner, owned| {
            build_with_resources_inner(sess, inner, resource_request, Some(owned), None)
        });
        #[cfg(not(any(
            all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
            all(target_os = "macos", target_arch = "aarch64")
        )))]
        anyhow::bail!("wheel 资源仅支持 Linux glibc x64 或 macOS arm64");
    }
    if opts.aot {
        return aot_layout::build(opts, |inner, owned| {
            build_with_resources_inner(sess, inner, resource_request, Some(owned), None)
        });
    }
    cpython_jit::build(opts, |inner| {
        build_with_resources_inner(sess, inner, resource_request, None, None)
    })
}

fn build_with_resources_inner(
    sess: &mut Session,
    opts: &BuildOptions,
    resource_request: Option<&Path>,
    owned: Option<&aot_layout::OwnedAttempt>,
    mut diagnostic: Option<&mut diagnostic_report::Target>,
) -> Result<Artifacts> {
    let trace = stage_trace::StageTrace::new(sess.diagnostic_stages);
    aot::validate_before_build(&opts.input, opts.aot)?;
    cpython_provider::prepare(sess, opts)?;
    // 每次请求显式重置，不从前次成功/失败会话继承默认AOT权限。
    sess.default_source_state.aot_request =
        default_aot::eligible(sess, opts.aot, resource_request.is_some());
    let previous_output = sess.default_source_state.output.take();
    let previous_report = sess
        .default_source_state
        .report_output
        .replace(opts.out_dir.clone());
    if optional_sources::enabled(sess, opts.aot) {
        sess.default_source_state.output = Some(opts.out_dir.clone());
    }
    let compiled = compile_linked_traced(
        sess,
        &opts.input,
        &opts.search_paths,
        opts.aot,
        resource_request,
        opts.aot,
        &trace,
    );
    sess.default_source_state.output = previous_output;
    sess.default_source_state.report_output = previous_report;
    sess.default_source_state.aot_request = false;
    let (linked, sources, resource_plan) = compiled?;
    // 只有本次目录 JIT 的 apphost 会把已部署的 catalog 成员随程序集整体迁移。
    #[cfg(target_os = "linux")]
    let linked = {
        let mut linked = linked;
        if !opts.aot
            && !sess.legacy_onefile_layout
            && !sess.omit_compiled_sources
            && !sess.fixed_binding_build
            && sess.cpython_provider.is_none()
            && sess.cpython_provider_state.plan.is_none()
        {
            sess.default_source_state
                .plan
                .bind_jit_catalog(&mut linked)?;
        }
        linked
    };
    // 先用完整的原生路径解析与签发普通类；接口计划绝不参与源码归属或改成模块委派。
    #[cfg(feature = "native-text-abi")]
    let linked = if sess.experimental_native_text_abi {
        cpython_provider::symbols::bind(sess, opts, linked)?
    } else {
        linked
    };

    let name = assembly_name(&opts.input);
    let emit_opts = ryupy_codegen_cil::EmitOptions {
        assembly_name: name.clone(),
        entry_source_path: Some(opts.input.to_string_lossy().into_owned()),
    };
    trace.mark("begin", "emit", "-");
    let (bytes, context) = if opts.aot {
        let emitted = ryupy_codegen_cil::emit_source_assembly_with_report(&linked, &emit_opts)?;
        if let Some(target)=diagnostic.as_deref_mut() {
            target.capture(&linked,&sess.diagnostic_linked_mir_sources,&emitted.report,&emitted.bytes,true);
        }
        let context = manifest::ManifestContext::new(
            emitted.report,
            sources,
            linked.entry.into_raw().into_u32(),
            &emitted.bytes,
            sess,
        )?;
        (emitted.bytes, Some(context))
    } else if let Some(target)=diagnostic {
        // 同一次Resolution与真实PE，不二次编译或另建模块图。
        let emitted = ryupy_codegen_cil::emit_source_assembly_with_report(&linked,&emit_opts)?;
        target.capture(&linked,&sess.diagnostic_linked_mir_sources,&emitted.report,&emitted.bytes,false);
        (emitted.bytes,None)
    } else {
        let bytes = ryupy_codegen_cil::emit_source_assembly(&linked, &emit_opts)?;
        (bytes, None)
    };

    trace.mark("end", "emit", "-");
    trace.mark("begin", "output-write", "-");
    std::fs::create_dir_all(&opts.out_dir)?;
    let dll = opts.out_dir.join(format!("{name}.dll"));
    std::fs::write(&dll, bytes)?;
    std::fs::write(
        opts.out_dir.join(format!("{name}.runtimeconfig.json")),
        ryupy_codegen_cil::runtimeconfig::render(),
    )?;
    if sess.diagnostic_stages
        && let Ok(report) = sess.module_environment_report_json()
    {
        // 审计只是观察：同名目录、权限或写盘失败不能改变原编译及runtime复制结果。
        // 普通JIT交付没有manifest，原stderr阶段协议也不插入新记录。
        let _ = std::fs::write(opts.out_dir.join("module-environment.json"), report);
    }
    distribution_metadata::write_report(sess, &opts.out_dir)?;
    optional_sources::write_report(sess, &opts.out_dir)?;
    cpython_provider::copy_runtime_to(sess, &opts.out_dir)?;
    cpython_provider::stage(sess, &opts.out_dir)?;
    trace.mark("end", "output-write", "-");

    let (native_exe, manifest) = if let Some(context) = context {
        let published = aot::publish_with_manifest(
            &dll,
            &opts.out_dir,
            &context,
            resource_plan.as_ref(),
            owned,
            !sess.legacy_onefile_layout,
        )?;
        (Some(published.executable), Some(published.manifest))
    } else {
        (None, None)
    };
    Ok(Artifacts {
        dll,
        native_exe,
        manifest,
    })
}

#[cfg(test)]
mod fixed_binding_tests;

#[cfg(test)]
mod instance_aot_evidence_tests;
#[cfg(test)]
mod instance_aot_tests;
#[cfg(test)]
mod instance_class_aot_tests;
#[cfg(test)]
mod instance_module_tests;

#[cfg(all(test, target_os = "linux"))]
mod original_sites_tests;

#[cfg(test)]
mod ordinary_dynamic_tests;

#[cfg(test)]
mod foreach_accumulator_tests;

#[cfg(test)]
mod foreach_fixture_tests;

#[cfg(test)]
mod foreach_current_tests;

#[cfg(test)]
mod explicit_super_fixture_tests;

#[cfg(test)]
mod generator_dynamic_fixture_tests;

#[cfg(test)]
mod generator_product_tests;

#[cfg(test)]
mod generator_default_tests;

#[cfg(test)]
mod default_source_tests;

#[cfg(test)]
mod test_temp;

#[cfg(test)]
mod records_options_tests;

#[cfg(test)]
mod stock_thin_tests;

#[cfg(test)]
mod stock_namespace_probe_tests;

#[cfg(test)]
mod stage_audit_tests;
#[cfg(test)]
mod stock_module_namespaces_tests;
