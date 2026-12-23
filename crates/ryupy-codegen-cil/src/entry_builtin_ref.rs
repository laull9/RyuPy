//! 仅含真正文件入口预置调用的程序建立冷引用；普通程序不产生新token。
use dotnetdll::prelude::*;
use ryupy_mir::{Callee, LinkedProgram, RuntimeFn, Rvalue, Statement};
pub(crate) fn for_program(
    res: &mut Resolution<'static>,
    p: &LinkedProgram,
    runtime: AssemblyRefIndex,
) -> Option<MethodRefIndex> {
    p.functions
        .iter()
        .any(|(_, f)| {
            f.body.blocks.iter().any(|(_, b)| {
                b.stmts.iter().any(|s| {
                    matches!(
                        s,
                        Statement::Assign {
                            value: Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::NativeFileBuiltins),
                                ..
                            },
                            ..
                        }
                    )
                })
            })
        })
        .then(|| {
            let owner = res.push_type_reference(type_ref! { RyuPy.Runtime.PyModules in #runtime });
            let owner: MethodType = BaseType::class(owner).into();
            res.push_method_reference(
                method_ref! {static object @owner::NativeFileBuiltins(string)},
            )
        })
}
