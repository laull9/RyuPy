//! 已有静态消费者与真实动态槽证明的闭合；不取消已选中的证据或给其它源追加权限。
use ryupy_base::{Diagnostic, Span};
use ryupy_hir::{ExprKind, Module};

pub(super) fn validate_linked(hir: &Module) -> Vec<Diagnostic> {
    let mut errors = vec![];
    let sites = &hir.linked_class_sites;
    let body = &hir.functions[hir.main].body;
    for (name, proof) in &hir.flow_alias_slots {
        // 每项都按真正消费的名字、语句区间或父表达式模块槽核对，不拒无关的已证类。
        let class_value = sites.values.values().any(|key| key.as_str() == name);
        let descriptor = sites
            .descriptors
            .values()
            .any(|(key, _)| key.as_str() == name);
        let transit = sites.package_members.contains_key(&proof.import_range);
        let qualified=sites.qualified_bases.keys().any(|range|{
            body.exprs.iter().any(|(_,expr)|expr.range==*range &&
                matches!(&expr.kind,ExprKind::Attribute{base,..}
                    if matches!(&body.exprs[*base].kind,ExprKind::ModuleVar(var) if hir.vars[*var].name.as_str()==name)))
        });
        if class_value || descriptor || transit || qualified {
            errors.push(
                Diagnostic::error(
                    Span::new(hir.file, proof.import_range),
                    format!("普通流星号不能覆盖实际跨模块静态消费的导入槽 `{name}`"),
                )
                .with_code("E0100"),
            );
        }
    }
    errors
}

pub(super) fn validate_mir(
    hir: &Module,
    program: &ryupy_mir::Program,
    exports: &[ryupy_mir::ModuleExport],
) -> Vec<Diagnostic> {
    let mut errors = vec![];
    for (name, proof) in &hir.flow_alias_slots {
        let mut actual = exports.iter().filter(|export| &export.name == name);
        let found = actual.next().is_some_and(|export| {
            matches!(export.guard, ryupy_mir::ExportGuard::ValueSentinel)
                && program.globals[export.value].ty == ryupy_mir::MirType::Dynamic
        });
        if !found || actual.next().is_some() {
            errors.push(
                Diagnostic::error(
                    Span::new(hir.file, proof.import_range),
                    format!("普通流星号导入槽 `{name}` 缺少唯一真实动态导出"),
                )
                .with_code("E0305"),
            );
        }
    }
    errors
}
