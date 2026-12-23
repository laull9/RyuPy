//! 真实PE入口的有限启动需求；只改变初始化目标，参数、退出与EH必须逐指令保留。
use dotnetdll::prelude::*;

#[test]
fn frozen_inspect_need_only_changes_the_actual_initializer_target() {
    let mut bodies = Vec::new();
    for inspect in [true, false] {
        let mut program = crate::exact_i64_tests::program();
        assert!(program.native_modules.inspect, "手工MIR默认保原完整启动");
        program.native_modules.inspect = inspect;
        let bytes = crate::emit_assembly(
            &program,
            &crate::EmitOptions {
                assembly_name: "NativeStartupPe".into(),
                entry_source_path: None,
            },
        )
        .unwrap();
        let resolution = Resolution::parse(&bytes, ReadOptions::default()).unwrap();
        let method = resolution
            .type_definitions
            .iter()
            .flat_map(|ty| &ty.methods)
            .find(|method| method.name == "Main")
            .unwrap();
        let body = method.body.as_ref().unwrap();
        assert_eq!(body.instructions[3], Instruction::LoadArgument(0));
        let Instruction::Call {
            param0: MethodSource::User(UserMethod::Reference(reference)),
            ..
        } = body.instructions[4]
        else {
            panic!("真实Main必须静态调用初始化器");
        };
        assert_eq!(
            resolution[reference].name,
            if inspect {
                "Initialize"
            } else {
                "InitializeCompiledBase"
            }
        );
        assert_eq!(
            resolution[reference].signature,
            msig! { static void(string, string[]) }
        );
        let mut instructions = body.instructions.clone();
        instructions.remove(4); // 比较其余序列化指令；产品只替换同签名调用的目标。
        bodies.push((
            instructions,
            format!("{:?}", body.data_sections),
            format!("{:?}", body.header),
        ));
    }
    assert_eq!(
        bodies[0], bodies[1],
        "两种启动不能移动参数、异常表或退出协议"
    );
}

#[test]
fn static_exec_is_admitted_before_user_code_only_for_a_real_linked_exec_site() {
    use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
    for (name, payload, expected) in [
        ("repr", "@exec-begin", false),
        ("@exec-begin", "text", true),
    ] {
        let mut program = crate::exact_i64_tests::program();
        let id = program.modules[program.entry].init;
        let block = program.functions[id].body.entry;
        program.functions[id].body.blocks[block]
            .stmts
            .push(Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::DynBuiltin),
                args: vec![
                    Operand::Const(Constant::Str(name.into())),
                    Operand::Array(vec![Operand::Const(Constant::Str(payload.into()))]),
                    Operand::Array(vec![]),
                    Operand::Array(vec![]),
                ],
            }));
        let bytes = crate::emit_assembly(
            &program,
            &crate::EmitOptions {
                assembly_name: "StaticExecStartup".into(),
                entry_source_path: None,
            },
        )
        .unwrap();
        let pe = Resolution::parse(&bytes, ReadOptions::default()).unwrap();
        let refs = pe
            .method_references
            .iter()
            .filter(|r| r.name == "AdmitCompiledSites")
            .count();
        assert_eq!(refs, usize::from(expected));
        let root = pe
            .type_definitions
            .iter()
            .flat_map(|t| &t.methods)
            .find(|m| m.name == "Main")
            .unwrap();
        let calls = &root.body.as_ref().unwrap().instructions;
        let positions: Vec<_> = calls
            .iter()
            .enumerate()
            .filter_map(|(idx, op)| match op {
                Instruction::Call {
                    param0: MethodSource::User(UserMethod::Reference(r)),
                    ..
                } if pe[*r].name == "AdmitCompiledSites" => Some(idx),
                _ => None,
            })
            .collect();
        assert_eq!(positions, if expected { vec![5] } else { vec![] });
    }
}
