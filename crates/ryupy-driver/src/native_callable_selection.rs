//! 冻结普通callable的显式第一层：仅真实单文件声明叶子，不推导任意模块可写性。
use crate::{
    Session,
    module_environments::{self, ModuleEnvironmentPlan},
    modules::SourceModule,
};
use anyhow::{Result, ensure};
use std::{
    collections::{BTreeMap, BTreeSet},
    path::PathBuf,
};

pub(super) fn validate(sess: &Session) -> Result<()> {
    if !(sess.native_frozen_callables || sess.native_mutable_callables) {
        return Ok(());
    }
    ensure!(
        !(sess.native_frozen_callables && sess.native_mutable_callables),
        "两个公开函数实验模式互斥"
    );
    ensure!(
        cfg!(all(
            feature = "native-frozen-callable-bindings",
            target_os = "linux"
        )),
        "冻结公开函数试点仅支持显式Linux原生产物"
    );
    ensure!(
        module_environments::default_direct_allowed(sess)
            && sess.cpython_modules.is_empty()
            && sess.cpython_dynamic_modules.is_empty()
            && !sess.cpython_entry
            && !sess.require_cil_import_plan
            && !sess.omit_compiled_sources
            && !sess.native_aot_package
            && !sess.experimental_package_globals
            && !sess.experimental_instance_star_overlap
            && sess.experimental_instance_star_plan.is_none()
            && sess.experimental_instance_star_source.is_none()
            && !sess.instance_direct_globals,
        "冻结公开函数不能代替显式实例、provider或固定绑定的真实所有权"
    );
    #[cfg(feature = "native-forward")]
    ensure!(
        sess.frozen_forward_bank.is_none(),
        "冻结公开函数不接管显式forward来源"
    );
    Ok(())
}

pub(super) fn eligible(
    sess: &Session,
    source: &SourceModule,
    plan: &ModuleEnvironmentPlan<'_>,
    roots: &[PathBuf],
) -> bool {
    (sess.native_frozen_callables || sess.native_mutable_callables)
        && plan.execution == ryupy_mir::ModuleExecutionKind::LegacySingleton
        && !plan.automatic
        && crate::escaping_initialization::genuine(source, roots)
        // Actual 定义发布前不运行用户代码/不经外部模块回调；不靠名字猜稳定性。
        && ryupy_hir::declarations_only(&source.parsed)
}

#[derive(Default)]
pub(super) struct Risk {
    all: bool,
    keys: BTreeSet<String>,
}

#[derive(Default)]
pub(super) struct Plan<'a> {
    pub selected: bool,
    pub risk: Option<&'a Risk>,
}

impl Plan<'_> {
    pub fn mutable_targets(&self, hir: &ryupy_hir::Module) -> BTreeSet<ryupy_hir::FuncId> {
        if !self.selected {
            return BTreeSet::new();
        }
        let Some(risk) = self.risk else {
            return BTreeSet::new();
        };
        ryupy_hir::call_binding_shape::ordinary_direct_targets(hir)
            .into_iter()
            .filter(|id| risk.all || risk.keys.contains(hir.functions[*id].name.as_str()))
            .collect()
    }
}

// 真实硬源码图仅提供保守退化选择，不构成实际槽收据。未知接收者留原冷保护。
pub(super) fn risks(sess: &Session, sources: &[SourceModule]) -> BTreeMap<usize, Risk> {
    let mut result = BTreeMap::<usize, Risk>::new();
    if !sess.native_mutable_callables {
        return result;
    }
    let modules: BTreeMap<_, _> = sources
        .iter()
        .enumerate()
        .filter(|(_, s)| {
            s.hard && !s.candidate && s.catalog.is_none() && s.parse_diagnostics.is_empty()
        })
        .map(|(i, s)| (s.name.as_str(), i))
        .collect();
    for source in modules.values().map(|i| &sources[*i]) {
        for risk in ryupy_hir::callable_write_risk::scan(&source.parsed) {
            if let Some(&index) = modules.get(risk.module.as_str()) {
                let entry = result.entry(index).or_default();
                if let Some(key) = risk.key {
                    entry.keys.insert(key);
                } else {
                    entry.all = true;
                }
            }
        }
    }
    result
}
