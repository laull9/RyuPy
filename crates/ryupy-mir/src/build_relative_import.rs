//! 相对from-import先完成fromlist，再逐项取值写绑定；后端只见显式原语。
use crate::{build::FunctionBuilder, *};
impl FunctionBuilder<'_> {
    pub(crate) fn build_relative_import(
        &mut self,
        level: u32,
        name: &str,
        names: &[(String, ryupy_hir::Binding)],
    ) {
        let Some(state) = self.module_state else {
            return;
        };
        let imported = self.alloc_temp(MirType::Dynamic);
        self.push_stmt(Statement::Assign {
            dest: imported,
            value: Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::InstanceRelativeImport),
                args: vec![
                    Operand::Local(state),
                    Operand::Const(Constant::Str(name.to_owned())),
                    Operand::Const(Constant::I64(level.into())),
                    Operand::Array(
                        names
                            .iter()
                            .map(|(name, _)| Operand::Const(Constant::Str(name.clone())))
                            .collect(),
                    ),
                ],
            },
        });
        for (name, binding) in names {
            let value = self.alloc_temp(MirType::Dynamic);
            self.push_stmt(Statement::Assign {
                dest: value,
                value: Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::InstanceRelativeImportAttr),
                    args: vec![
                        Operand::Local(state),
                        Operand::Local(imported),
                        Operand::Const(Constant::Str(name.clone())),
                    ],
                },
            });
            self.store_import_binding(*binding, Operand::Local(value));
        }
    }
}

impl FunctionBuilder<'_> {
    pub(crate) fn build_hard_named_fromlist(
        &mut self,
        owner: &str,
        names: &[(String, ryupy_hir::Binding)],
        absent: &[String],
        relative: Option<&ryupy_hir::HardRelativeSite>,
    ) {
        let text = |s: &str| Operand::Const(Constant::Str(s.to_owned()));
        let result = self.alloc_temp(MirType::Dynamic);
        let keys = Operand::Array(names.iter().map(|(k, _)| text(k)).collect());
        let (op, args) = if let Some(r) = relative {
            // 整个候选表只发一枚不可变 CIL 字符串。不要每次导入重新分配 N 个候选与缺项数组。
            let encoded = r
                .targets
                .iter()
                .map(|(n, keys)| format!("{n}\t{}", keys.join(",")))
                .collect::<Vec<_>>()
                .join("\n");
            let proof = text(&encoded);
            (
                RuntimeFn::PrepareHardRelativeFromList,
                vec![
                    text(&self.hir.info.name),
                    text(&r.raw),
                    Operand::Const(Constant::I64(r.level.into())),
                    keys,
                    proof,
                ],
            )
        } else {
            (
                RuntimeFn::PrepareHardNamedFromList,
                vec![
                    text(owner),
                    keys,
                    Operand::Array(absent.iter().map(|k| text(k)).collect()),
                ],
            )
        };
        self.push_stmt(Statement::Assign {
            dest: result,
            value: Rvalue::Call {
                callee: Callee::Runtime(op),
                args,
            },
        });
        for (key, target) in names {
            let v = self.alloc_temp(MirType::Dynamic);
            self.push_stmt(Statement::Assign {
                dest: v,
                value: Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::ReadHardNamedFromList),
                    args: vec![Operand::Local(result), text(key)],
                },
            });
            self.store_import_binding(*target, Operand::Local(v));
        }
    }
}
