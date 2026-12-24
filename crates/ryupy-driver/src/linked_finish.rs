//! 实际模块图链接、冷元数据与旧出口校验；不改变已选执行器与诊断顺序。
use super::*;
use std::collections::BTreeSet;

type LinkStart<'a> = (
    &'a stage_trace::StageTrace,
    ryupy_base::FileId,
    Vec<(ryupy_mir::Program, ryupy_mir::UnitMeta)>,
    Vec<ryupy_mir::generator_product::Proof>,
);
type SourceInputs<'a> = (
    &'a legacy_star::Plans,
    &'a [modules::SourceModule],
    &'a [PathBuf],
    &'a BTreeSet<String>,
);
type Placement<'a> = (&'a mut Option<resources::ResourcePlan>, &'a [usize]);

#[allow(clippy::too_many_arguments)]
pub(super) fn finish_linked(
    sess: &mut Session,
    (trace, entry_file, units, trace_proofs): LinkStart<'_>,
    (entry_index, automatic, mapping, hard_active): (usize, bool, Vec<Option<u32>>, bool),
    (stars, sources, roots, callable_units): SourceInputs<'_>,
    (locale_requested, candidate_names, participants): (bool, Vec<String>, BTreeSet<String>),
    (resource_plan, selected): Placement<'_>,
    (validated_aot, checked_imports): (
        Option<&instance_modules::ValidatedAot<'_>>,
        Option<cil_import_plan::Checked>,
    ),
    #[cfg(feature = "native-instance-factory")] registrations: &[module_factory::Record<'_>],
) -> Result<ryupy_mir::LinkedProgram> {
    trace.mark("begin", "link", "-");
    let emitted_entry = if automatic {
        mapping[entry_index].context("入口不能延期")? as usize
    } else {
        entry_index
    };
    let mut linked = trace_product::link(sess, entry_file, units, emitted_entry, trace_proofs)?;
    stars.link_publication(&mut linked)?;
    escaping_initialization::bind_reentry_guard(sess, sources, roots, callable_units, &mut linked);
    linked.native_modules = native_module_requirements::freeze(sess, sources, true);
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
    linked.warm_source_pairs = warm_source_pairs::plan(sess, sources, &linked);
    linked.hard_named_sources = participants;
    linked.optional_sources = if automatic {
        let plan = resource_plan.as_mut().context("自动位置计划丢失")?;
        let (payload, audit) =
            default_aot::finish(sess, sources, selected, mapping, plan, hard_active)?;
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
    for record in registrations {
        record.linked(&linked)?;
    }
    if sess.native_aot_package {
        let proof = validated_aot.context("缺少显式包来源证明")?;
        anyhow::ensure!(
            linked.external_provider.is_none()
                && linked.optional_sources.is_none()
                && linked.candidate_modules.is_empty()
                && linked.modules.iter().count() == sources.len(),
            "单包封闭图改变"
        );
        for (index, ((_, m), src)) in linked.modules.iter().zip(sources).enumerate() {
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
        checked.finish(sess, sources, &linked)?;
    }
    trace.mark("end", "export-check", "-");
    Ok(linked)
}
