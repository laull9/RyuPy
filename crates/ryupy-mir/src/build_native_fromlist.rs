//! 默认原生包的完整命名 fromlist：源对象先固定，全表预处理后才逐项绑定。
use crate::{build::FunctionBuilder, *};
use ryupy_hir::Binding;
impl FunctionBuilder<'_> {
    /// `from m import a, b as c`：逐个取属性，缺属性时运行时尝试导入子模块。
    pub(crate) fn build_import_from(
        &mut self,
        module: &str,
        names: &[(String, Binding)],
        facade: Option<Operand>,
        cold_package: bool,
    ) {
        // IMPORT_NAME 从定义图内冻结目标取得一次真实对象并处理全名表；不能边预检边写别名。
        let proof = self
            .hir
            .native_fromlist_targets
            .as_ref()
            .and_then(|targets| targets.get(module));
        let prepared = if let Some(proof) = proof {
            let absent = Operand::Array(
                names
                    .iter()
                    .filter(|(name, _)| proof.proves_absent(name))
                    .map(|(name, _)| Operand::Const(Constant::Str(name.clone())))
                    .collect(),
            );
            let retained = self.alloc_temp(MirType::Dynamic);
            self.push_stmt(Statement::Assign {
                dest: retained,
                value: Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::PrepareNativeFromList),
                    args: vec![
                        Operand::Const(Constant::Str(module.to_string())),
                        Operand::Array(
                            names
                                .iter()
                                .map(|(n, _)| Operand::Const(Constant::Str(n.clone())))
                                .collect(),
                        ),
                        absent,
                    ],
                },
            });
            Some(Operand::Local(retained))
        } else {
            None
        };
        for (name, bind) in names {
            let temp = self.alloc_temp(MirType::Dynamic);
            self.push_stmt(Statement::Assign {
                dest: temp,
                value: Rvalue::Call {
                    callee: Callee::Runtime(if prepared.is_some() {
                        RuntimeFn::ReadNativeFromList
                    } else if cold_package {
                        RuntimeFn::ReadLinkedPackageMember
                    } else {
                        RuntimeFn::ImportAttr
                    }),
                    args: vec![
                        prepared
                            .clone()
                            .unwrap_or_else(|| Operand::Const(Constant::Str(module.to_owned()))),
                        Operand::Const(Constant::Str(name.clone())),
                    ],
                },
            });
            if let (Some(owner), Binding::ModuleVar(id)) = (&facade, bind) {
                self.push_stmt(Statement::Eval(Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::SetAttr),
                    args: vec![
                        owner.clone(),
                        Operand::Const(Constant::Str(self.hir.vars[*id].name.as_str().to_owned())),
                        Operand::Local(temp),
                    ],
                }));
            } else {
                self.store_import_binding(*bind, Operand::Local(temp));
            }
        }
    }
}
