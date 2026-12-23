//! 仅最终链接图中编译器发出的 exec 调用准入原生内建；同名字符串不是证据，旧产物不增加引用。
use dotnetdll::prelude::*;
use ryupy_mir::{Callee, Constant, LinkedProgram, Operand, RuntimeFn, Rvalue, Statement};

pub(crate) fn for_program(
    res: &mut Resolution<'static>,
    program: &LinkedProgram,
    runtime: AssemblyRefIndex,
) -> Option<MethodRefIndex> {
    #[cfg(feature="native-compile-units")]
    let compile=program.functions.iter().any(|(_,f)|f.body.blocks.iter().any(|(_,block)|block.stmts.iter().any(|stmt|{
        let (Statement::Assign{value,..}|Statement::Eval(value))=stmt else{return false;};
        matches!(value,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::DynBuiltin),args} if matches!(args.first(),Some(Operand::Const(Constant::Str(op))) if (matches!(op.as_str(),"@compile-unit"|"@compile-unit-refused"|"@compile-unit-syntax"|"@compile-callable-value") || (cfg!(feature="native-source-generator-proof") && matches!(op.as_str(),"@compile-generated-unit"|"@compile-generated-unit-refused"|"@compile-generated-unit-syntax")))))
    })));
    #[cfg(feature = "native-compile-units")]
    if compile {
        let owner =
            res.push_type_reference(type_ref! {RyuPy.Runtime.PyCompiledExecObject in #runtime});
        let owner: MethodType = BaseType::class(owner).into();
        let admission = if super::eval_code_refs::admitted(program) {
            method_ref! {static void @owner::AdmitCompiledEvaluationSites()}
        } else {
            method_ref! {static void @owner::AdmitCompiledSites()}
        };
        return Some(res.push_method_reference(admission));
    }
    let admitted = program.functions.iter().any(|(_, f)|
        f.body.blocks.iter().any(|(_, b)|
            b.stmts.iter().any(|stmt| {
                let (Statement::Assign {value, ..} | Statement::Eval(value)) = stmt else { return false; };
                #[cfg(feature="native-exec-units")]
                if callable_value(value).is_some() {
                    #[cfg(feature="native-compile-units")]
                    if super::eval_code_refs::requested(value) || imported_value(value).is_some() {return false;}
                    return true;
                }
                matches!(value, Rvalue::Call{callee: Callee::Runtime(RuntimeFn::DynBuiltin),args}
                    if matches!(args.first(), Some(Operand::Const(Constant::Str(name))) if matches!(name.as_str(), "@exec-begin" | "@exec-unit" | "@exec-unit-syntax" | "@exec-unit-refused" | "@exec-module-unit" | "@exec-module-unit-syntax" | "@exec-module-unit-refused")))
            })));
    if !admitted {
        return None;
    }
    let owner = res.push_type_reference(type_ref! { RyuPy.Runtime.PyStaticExec in #runtime });
    let owner: MethodType = BaseType::class(owner).into();
    Some(res.push_method_reference(method_ref! {static void @owner::AdmitCompiledSites()}))
}

/// HIR 的已解析模块槽只求值一次。标记既用于入口登记，也在发射时还原为原操作数，
/// 没有额外动态调用/分配，不把普通名称字符串当资格。
#[cfg(feature = "native-exec-units")]
pub(crate) fn callable_value(value: &Rvalue) -> Option<&Operand> {
    let Rvalue::Call {
        callee: Callee::Runtime(RuntimeFn::DynBuiltin),
        args,
    } = value
    else {
        return None;
    };
    let [
        Operand::Const(Constant::Str(op)),
        Operand::Array(pos),
        Operand::Array(k),
        Operand::Array(v),
    ] = args.as_slice()
    else {
        return None;
    };
    let [got @ Operand::Local(_)] = pos.as_slice() else {
        return None;
    };
    ((op == "@exec-callable-value"
        || (cfg!(feature = "native-compile-units")
            && matches!(
                op.as_str(),
                "@compile-callable-value"
                    | "@eval-callable-value"
                    | "@imported-exec-value"
                    | "@imported-compile-value"
                    | "@imported-eval-value"
            )))
        && k.is_empty()
        && v.is_empty())
    .then_some(got)
}

#[cfg(feature = "native-compile-units")]
fn imported_value(v: &Rvalue) -> Option<&Operand> {
    let Rvalue::Call {
        callee: Callee::Runtime(RuntimeFn::DynBuiltin),
        args,
    } = v
    else {
        return None;
    };
    if !matches!(args.first(),Some(Operand::Const(Constant::Str(op))) if matches!(op.as_str(),"@imported-exec-value"|"@imported-compile-value"|"@imported-eval-value"))
    {
        return None;
    }
    callable_value(v)
}

#[cfg(all(test, feature = "native-exec-units"))]
mod alias_tests {
    use super::*;
    #[test]
    fn marker_only_admits_one_snapshotted_value_and_no_keywords() {
        let mut p = crate::exact_i64_tests::program();
        let id = p.modules[p.entry].init;
        let local = p.functions[id].body.locals.alloc(ryupy_mir::LocalDecl {
            ty: ryupy_mir::MirType::Dynamic,
            name: None,
            is_cell: false,
        });
        let make = |name: &str, arg: Operand, key: Vec<Operand>| Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::DynBuiltin),
            args: vec![
                Operand::Const(Constant::Str(name.into())),
                Operand::Array(vec![arg]),
                Operand::Array(key),
                Operand::Array(vec![]),
            ],
        };
        assert!(
            matches!(callable_value(&make("@exec-callable-value",Operand::Local(local),vec![])),Some(Operand::Local(got)) if *got==local)
        );
        assert!(callable_value(&make("repr", Operand::Local(local), vec![])).is_none());
        assert!(
            callable_value(&make(
                "@exec-callable-value",
                Operand::Const(Constant::Str("exec".into())),
                vec![]
            ))
            .is_none()
        );
        assert!(
            callable_value(&make(
                "@exec-callable-value",
                Operand::Local(local),
                vec![Operand::Const(Constant::Str("key".into()))]
            ))
            .is_none()
        );
    }
}
