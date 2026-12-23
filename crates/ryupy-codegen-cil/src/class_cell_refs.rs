//! 仅为 MIR 实际调用的 class cell 冷入口发射 ABI 引用。
use dotnetdll::prelude::*;
use ryupy_mir::{Callee, LinkedProgram, RuntimeFn, Rvalue, Statement};

pub(crate) fn for_program(
    res: &mut Resolution<'static>,
    program: &LinkedProgram,
    runtime: AssemblyRefIndex,
) -> (Option<MethodRefIndex>, Option<MethodRefIndex>) {
    let mut guard = false;
    let mut finish = false;
    for (_, function) in program.functions.iter() {
        for (_, block) in function.body.blocks.iter() {
            for statement in &block.stmts {
                if let Statement::Eval(Rvalue::Call {
                    callee: Callee::Runtime(op),
                    ..
                }) = statement
                {
                    guard |= *op == RuntimeFn::InstanceClassCellGuard;
                    finish |= *op == RuntimeFn::InstanceFinishSubclassCell;
                }
            }
        }
    }
    if !guard && !finish {
        return (None, None);
    }
    let owner = res.push_type_reference(type_ref! { RyuPy.Runtime.PyModuleInstances in #runtime });
    let owner: MethodType = BaseType::class(owner).into();
    let check = guard.then(|| {
        res.push_method_reference(method_ref! { static void @owner::ClassCellGuard(object) })
    });
    let complete = finish.then(|| {
        res.push_method_reference(
            method_ref! { static void @owner::FinishSubclassCell(object, object) },
        )
    });
    (check, complete)
}
