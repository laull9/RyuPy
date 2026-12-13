//! 动态异常匹配与显式原因 ABI 的真实 PE 引用及调用顺序；不加载或执行生成程序集。
use dotnetdll::prelude::*;
use ryupy_mir::{Callee, Constant, MirType, Operand, RuntimeFn, Rvalue, Statement};

#[test]
fn dynamic_exception_match_uses_boolean_two_object_runtime_abi() {
    let mut program = crate::exact_i64_tests::program();
    let init = program.modules[program.entry].init;
    let body = &mut program.functions[init].body;
    let matched = crate::exact_i64_tests::local(&mut body.locals, MirType::Bool);
    body.blocks[body.entry].stmts.push(Statement::Assign {
        dest: matched,
        value: Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::ExceptionMatch),
            args: vec![
                Operand::Const(Constant::None),
                Operand::Const(Constant::None),
            ],
        },
    });
    let bytes = crate::emit_assembly(
        &program,
        &crate::EmitOptions {
            assembly_name: "dynamic_except_abi".into(),
            entry_source_path: None,
        },
    )
    .unwrap();
    let res = Resolution::parse(&bytes, ReadOptions::default()).unwrap();
    let reference = res
        .method_references
        .iter()
        .find(|m| m.name == "MatchDynamicException")
        .unwrap();
    assert_eq!(reference.signature, msig! { static bool(object, object) });
    let MethodReferenceParent::Type(parent) = &reference.parent else {
        panic!("匹配入口必须属于真实runtime类型");
    };
    assert_eq!(parent.show(&res), "[RyuPy.Runtime]RyuPy.Runtime.PyErrors");
    let method = res
        .type_definitions
        .iter()
        .flat_map(|t| &t.methods)
        .find(|m| m.name == "__main__")
        .unwrap();
    let instructions = &method.body.as_ref().unwrap().instructions;
    assert!(
        instructions
            .iter()
            .any(|i| i.show(&res).contains("MatchDynamicException"))
    );
}

#[test]
fn explicit_raise_binds_once_before_prepare_and_throw_in_real_pe() {
    let mut program = crate::exact_i64_tests::program();
    let init = program.modules[program.entry].init;
    let body = &mut program.functions[init].body;
    let bound = crate::exact_i64_tests::local(&mut body.locals, MirType::Dynamic);
    let ready = crate::exact_i64_tests::local(&mut body.locals, MirType::Dynamic);
    let block = &mut body.blocks[body.entry];
    block.stmts.push(Statement::Assign {
        dest: bound,
        value: Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::WithCause),
            args: vec![Operand::Const(Constant::None); 2],
        },
    });
    block.stmts.push(Statement::Assign {
        dest: ready,
        value: Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::RaisePrepareExplicit),
            args: vec![Operand::Local(bound)],
        },
    });
    block.terminator = ryupy_mir::Terminator::Raise {
        value: Some(Operand::Local(ready)),
        cause: None,
    };
    let bytes = crate::emit_assembly(
        &program,
        &crate::EmitOptions {
            assembly_name: "explicit_raise_abi".into(),
            entry_source_path: None,
        },
    )
    .unwrap();
    let res = Resolution::parse(&bytes, ReadOptions::default()).unwrap();
    let method = res
        .type_definitions
        .iter()
        .flat_map(|t| &t.methods)
        .find(|m| m.name == "__main__")
        .unwrap();
    let mut sequence = Vec::new();
    for ins in &method.body.as_ref().unwrap().instructions {
        if matches!(ins, Instruction::Throw) {
            sequence.push("throw");
        }
        let Instruction::Call {
            param0: MethodSource::User(UserMethod::Reference(id)),
            ..
        } = ins
        else {
            continue;
        };
        let method = &res[*id];
        let name: &str = method.name.as_ref();
        let (owner, signature) = match name {
            "WithCause" => ("PyOps", msig! { static object(object, object) }),
            "PrepareExplicitRaise" => ("PyErrors", msig! { static object(object) }),
            _ => continue,
        };
        let MethodReferenceParent::Type(parent) = &method.parent else {
            panic!("显式传播入口必须属于真实 runtime 类型");
        };
        assert_eq!(
            parent.show(&res),
            format!("[RyuPy.Runtime]RyuPy.Runtime.{owner}")
        );
        assert_eq!(method.signature, signature);
        sequence.push(name);
    }
    assert_eq!(sequence, ["WithCause", "PrepareExplicitRaise", "throw"]);
}
