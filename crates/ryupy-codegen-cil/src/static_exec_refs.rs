//! 仅最终链接图中编译器发出的 exec 调用准入原生内建；同名字符串不是证据，旧产物不增加引用。
use dotnetdll::prelude::*;
use ryupy_mir::{Callee, Constant, LinkedProgram, Operand, RuntimeFn, Rvalue, Statement};

pub(crate) fn for_program(
    res: &mut Resolution<'static>,
    program: &LinkedProgram,
    runtime: AssemblyRefIndex,
) -> Option<MethodRefIndex> {
    let admitted = program.functions.iter().any(|(_, f)|
        f.body.blocks.iter().any(|(_, b)|
            b.stmts.iter().any(|stmt| {
                let (Statement::Assign {value, ..} | Statement::Eval(value)) = stmt else { return false; };
                matches!(value, Rvalue::Call{callee: Callee::Runtime(RuntimeFn::DynBuiltin),args}
                    if matches!(args.first(), Some(Operand::Const(Constant::Str(name))) if matches!(name.as_str(), "@exec-begin" | "@exec-unit" | "@exec-unit-syntax" | "@exec-unit-refused")))
            })));
    if !admitted {
        return None;
    }
    let owner = res.push_type_reference(type_ref! { RyuPy.Runtime.PyStaticExec in #runtime });
    let owner: MethodType = BaseType::class(owner).into();
    Some(res.push_method_reference(method_ref! {static void @owner::AdmitCompiledSites()}))
}
