//! 实例星号的四种操作保持独立，运行时只消耗受证明的模块入口 context。
use super::*;
impl FunctionBuilder<'_> {
    /// 从实际 HIR 绑定导出别名，最终链接另用源图站点逐项比对。
    pub(super) fn build_mixed_site(
        &mut self,
        module: &str,
        site: Option<u32>,
        star: bool,
        parent: bool,
        names: &[(String, ryupy_hir::Binding)],
    ) -> bool {
        use ryupy_base::mixed_fromlist::MixedFrom;
        let (Some(state), Some(index)) = (self.module_state, site) else {
            return false;
        };
        if !matches!(
            self.hir.info.instance_capabilities.stable_star,
            ryupy_base::StableStarRole::PackageMixedNode(_)
                | ryupy_base::StableStarRole::QualifiedOrigin(_)
        ) {
            return false;
        }
        let Some(keys) = names
            .iter()
            .map(|(k, b)| {
                if let ryupy_hir::Binding::ModuleVar(v) = b {
                    Some((k.clone(), self.hir.vars[*v].name.as_str().to_owned()))
                } else {
                    None
                }
            })
            .collect::<Option<Vec<_>>>()
        else {
            return false;
        };
        let kind = if star {
            MixedFrom::Star
        } else if parent {
            MixedFrom::Parent(keys)
        } else {
            MixedFrom::Named(keys)
        };
        self.push_stmt(Statement::Eval(Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::InstanceImportMixedSite),
            args: vec![
                Operand::Local(state),
                Operand::Const(Constant::Str(self.hir.info.name.clone())),
                Operand::Const(Constant::Str(module.to_owned())),
                Operand::Const(Constant::I64(index as i64)),
                Operand::Const(Constant::Str(kind.tape())),
            ],
        }));
        true
    }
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
