//! 实例星号的四种操作保持独立，运行时只消耗受证明的模块入口 context。
use super::*;
impl FunctionBuilder<'_> {
    pub(super) fn build_instance_star(
        &mut self,
        state: crate::LocalId,
        module: &str,
        site: Option<u32>,
    ) {
        if let Some(index) = site {
            self.push_stmt(Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(
                    if matches!(
                        self.hir.info.instance_capabilities.stable_star,
                        ryupy_base::StableStarRole::PackageDagNode(_)
                    ) {
                        RuntimeFn::InstanceImportPackageDagStar
                    } else {
                        RuntimeFn::InstanceImportPackageGraphStar
                    },
                ),
                args: vec![
                    Operand::Local(state),
                    Operand::Const(Constant::Str(self.hir.info.name.clone())),
                    Operand::Const(Constant::Str(module.to_owned())),
                    Operand::Const(Constant::I64(index as i64)),
                ],
            }));
            return;
        }
        self.push_stmt(Statement::Eval(Rvalue::Call {
            callee: Callee::Runtime(match self.hir.info.instance_capabilities.stable_star {
                ryupy_base::StableStarRole::PackagePairOwner
                | ryupy_base::StableStarRole::PackageChainOwner => {
                    RuntimeFn::InstanceImportPackagePairStar
                }
                ryupy_base::StableStarRole::OrdinaryOwner => RuntimeFn::InstanceImportOrdinaryStar,
                ryupy_base::StableStarRole::OrderedOwner(_) => RuntimeFn::InstanceImportOrderedStar,
                ryupy_base::StableStarRole::Owner => RuntimeFn::InstanceImportStableStar,
                _ => RuntimeFn::InstanceImportStar,
            }),
            args: vec![
                Operand::Local(state),
                Operand::Const(Constant::Str(self.hir.info.name.clone())),
                Operand::Const(Constant::Str(module.to_owned())),
            ],
        }));
    }
}
