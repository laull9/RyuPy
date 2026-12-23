//! 只解析本次 CLI 的真实 PE；检查 MakeFunction 发布顺序，不据此断言所有调用都实际发生。
use dotnetdll::prelude::*;

#[test]
fn cold_kind_calls_follow_real_constructors() {
    let bytes = std::fs::read(std::env::var_os("KINDS_PE").unwrap()).unwrap();
    let enabled = std::env::var("KINDS_ARM").unwrap() == "on";
    let res = Resolution::parse(&bytes, ReadOptions::default()).unwrap();
    let mut all = Vec::new();
    let mut owned = Vec::new();
    for ty in &res.type_definitions {
        for method in &ty.methods {
            let Some(body) = &method.body else { continue };
            let code = &body.instructions;
            for (i, ins) in code.iter().enumerate() {
                let Instruction::Call {
                    param0: MethodSource::User(UserMethod::Reference(reference)),
                    ..
                } = ins else { continue };
                if res[*reference].name != "FunctionIntrospectionKind" {
                    continue;
                }
                assert!(i >= 3);
                assert_eq!(res[*reference].signature, msig! { static void(object, long) });
                assert_eq!(code[i - 2], Instruction::Duplicate);
                let Instruction::LoadConstantInt64(kind) = code[i - 1] else {
                    panic!("缺少静态种类");
                };
                match &code[i - 3] {
                    Instruction::NewObject(UserMethod::Reference(r)) => {
                        assert_eq!(res[*r].name, ".ctor");
                        assert!(code[i - 3].show(&res).contains("PyFunction"));
                    }
                    Instruction::Call {
                        param0: MethodSource::User(UserMethod::Reference(r)),
                        ..
                    } => {
                        assert_eq!(res[*r].name, "CreateOwnedFunction");
                        assert!(code[i - 3].show(&res).contains("PyModuleInstances"));
                        owned.push(kind);
                    }
                    _ => panic!("签发前不是实际构造"),
                }
                println!("publication {} {} {}", method.name, i, kind);
                assert!((16..=20).contains(&kind));
                all.push(kind);
            }
        }
    }
    if enabled {
        owned.sort_unstable();
        assert_eq!(owned, [16, 16, 18]);
        // 直接源：4 个模块普通函数、2 个生成器、2 个协程、1 个异步生成器、1 个类普通方法。
        all.sort_unstable();
        assert_eq!(all, [16, 16, 16, 16, 17, 17, 18, 18, 19, 20]);
    } else {
        assert!(all.is_empty());
    }
}
