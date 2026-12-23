//! 只有已选真实类父表达式在定义位置冻结一次实际接收者，再执行冷属性协议。
use crate::{Constant, MirType, Operand, RuntimeFn, expr_builder::ExprBuilder};
impl ExprBuilder<'_> {
    pub(crate) fn capture_qualified_base(
        &mut self,
        base: ryupy_hir::ExprId,
        range: ryupy_base::TextRange,
    ) -> Option<Operand> {
        if self.current_hir_fn != self.hir.main {
            return None;
        }
        let (module, member) = self
            .hir
            .linked_class_sites
            .qualified_bases
            .get(&range)?
            .clone();
        let receiver = self.build_expr(base);
        let receiver = self.coerce(receiver, &self.ty_of(base), &MirType::Dynamic);
        Some(self.runtime_call(
            RuntimeFn::CaptureLinkedQualifiedBase,
            vec![
                receiver,
                Operand::Const(Constant::Str(module)),
                Operand::Const(Constant::Str(member)),
            ],
            MirType::Dynamic,
        ))
    }
}
