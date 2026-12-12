use super::{Body, Module, binding_name, dump_expr};

/// 解包叶目标只做格式化，不改变目标表达式的执行位置。
pub(super) fn sequence_target_name(
    module: &Module,
    body: &Body,
    target: &crate::hir::SequenceTarget,
) -> String {
    match target {
        crate::hir::SequenceTarget::Sequence(items) => format!(
            "({})",
            items
                .iter()
                .map(|item| match item {
                    crate::hir::SequenceItem::One(t) => sequence_target_name(module, body, t),
                    crate::hir::SequenceItem::Rest(t) =>
                        format!("*{}", sequence_target_name(module, body, t)),
                })
                .collect::<Vec<_>>()
                .join(", ")
        ),
        crate::hir::SequenceTarget::Binding(binding) => binding_name(module, body, *binding),
        crate::hir::SequenceTarget::Attribute { base, name } => {
            format!("{}.{}", dump_expr(module, body, *base), name)
        }
        crate::hir::SequenceTarget::Subscript { base, index } => format!(
            "{}[{}]",
            dump_expr(module, body, *base),
            dump_expr(module, body, *index)
        ),
    }
}
