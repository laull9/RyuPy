//! 将本次模块元数据初始化降为固定字符串参数的冷运行时调用。
use crate::expr_builder::ExprBuilder;
use crate::mir::{Callee, Constant, MirType, Operand, RuntimeFn, Rvalue, Statement};
impl ExprBuilder<'_> {
    pub(crate) fn build_package_key_guard(
        &mut self,
        slot: ryupy_hir::ModuleVarId,
        negated: bool,
    ) -> Operand {
        let result = self.runtime_call(
            RuntimeFn::PackageKeyGuard,
            vec![
                Operand::Const(Constant::Str(self.hir.info.name.clone())),
                Operand::Const(Constant::Str(self.hir.vars[slot].name.to_string())),
                Operand::Const(Constant::Bool(negated)),
            ],
            MirType::Bool,
        );
        if self.is_dynamic_context() {
            self.coerce(result, &ryupy_ty::Ty::Bool, &MirType::Dynamic)
        } else {
            result
        }
    }

    pub(crate) fn build_module_metadata(
        &mut self,
        module: &ryupy_hir::Name,
        name: &ryupy_hir::Name,
    ) -> Operand {
        if name.as_str() == "__builtins__" {
            return self.runtime_call(
                RuntimeFn::NativeFileBuiltins,
                vec![Operand::Const(Constant::Str(module.as_str().into()))],
                MirType::Dynamic,
            );
        }
        let dest = self.alloc_temp(MirType::Dynamic);
        self.push_stmt(Statement::Assign {
            dest,
            value: Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::ModuleMetadata),
                args: [module, name]
                    .map(|name| Operand::Const(Constant::Str(name.as_str().into())))
                    .into(),
            },
        });
        Operand::Local(dest)
    }
}
