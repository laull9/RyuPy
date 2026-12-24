//! 同模块普通菱形与独立根组合的冷入口审计：只验证编译路由，真 C3/调用另有差分与运行时门。
use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};

const FIXTURE: &str = include_str!("../../../tests/aot/ordinary_mi/sibling.py");

#[test]
fn native_sibling_diamond_tags_only_the_closed_family() {
    for aot in [false, true] {
        let root = crate::test_temp::Root::new("sibling");
        let path = root.join("entry.py");
        std::fs::write(&path, format!("class Other: pass\n{FIXTURE}")).unwrap();
        let mut session = crate::Session::default();
        let (linked, _, _) =
            crate::compile_linked_locations(&mut session, &path, &[], aot, None, aot)
                .unwrap_or_else(|error| panic!("{error:?}: {:?}", session.diagnostics));
        let mut actual = std::collections::BTreeMap::new();
        let mut ordinary = 0;
        for (_, function) in linked.functions.iter() {
            for (_, block) in function.body.blocks.iter() {
                for statement in &block.stmts {
                    let Statement::Assign {
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(op),
                                args,
                            },
                        ..
                    } = statement
                    else {
                        continue;
                    };
                    if *op == RuntimeFn::PrepareOrdinaryMiClass {
                        ordinary += 1;
                    }
                    if *op != RuntimeFn::PrepareSiblingClass {
                        continue;
                    }
                    let [
                        Operand::Const(Constant::Str(key)),
                        Operand::Array(bases),
                        Operand::Const(Constant::Str(plan)),
                    ] = args.as_slice()
                    else {
                        panic!("wrong ABI {args:?}");
                    };
                    assert_eq!(
                        bases.len(),
                        plan.split(',').filter(|s| !s.is_empty()).count()
                    );
                    assert!(actual.insert(key.as_str(), plan.as_str()).is_none());
                }
            }
        }
        if aot {
            assert_eq!(ordinary, 0);
            assert_eq!(
                actual,
                [
                    ("Base", ""),
                    ("Scalar", "Base"),
                    ("Bounds", "Scalar"),
                    ("Whole", "Scalar"),
                    ("Decimal", "Scalar"),
                    ("WholeBand", "Bounds,Whole"),
                    ("DecimalBand", "Bounds,Decimal")
                ]
                .into_iter()
                .collect()
            );
        } else {
            assert_eq!(ordinary, 2);
            assert!(actual.is_empty());
        }
    }
}

#[test]
fn native_sibling_diamond_refuses_special_layout_rebindings_and_hooks() {
    let plain = "class A: pass\nclass B(A): pass\nclass C(A): pass\nclass D(B,C): pass\n";
    for source in [
        plain.replace("class A:", "class A(dict):"),
        plain.replace("class A:", "class A(list):"),
        plain.replace("class C(A)", "class C(B)"),
        plain.replace("class D(B,C)", "class D(B,B)"),
        plain.replace("class D(B,C)", "class D(C,B,A)"),
        plain.replace("class D", "B = C\nclass D"),
        plain.replace("class D", "def mutate():\n    global C\n    C = B\nclass D"),
        plain.replace("class D", "def keep(cls): return cls\n@keep\nclass D"),
        plain.replace("class B(A): pass", "class B(A): __slots__ = ()"),
        plain.replace(
            "class A: pass",
            "class A:\n    def __init_subclass__(cls): pass",
        ),
        plain.replace("class D(B,C): pass", "class D(B,C): __mro__ = ()"),
        plain.replace(
            "class B(A): pass",
            "class B(A):\n    def __mro_entries__(self, bases): return ()",
        ),
        plain.replace("class D", "class B(A): pass\nclass D"),
        plain
            .replace("class D", "Alias = B\nclass D")
            .replace("(B,C)", "(Alias,C)"),
    ] {
        let root = crate::test_temp::Root::new("sibling-refuse");
        let path = root.join("entry.py");
        std::fs::write(&path, &source).unwrap();
        let mut session = crate::Session::default();
        assert!(
            crate::compile_linked_locations(&mut session, &path, &[], true, None, true).is_err(),
            "{source}"
        );
        assert!(!session.diagnostics.is_empty(), "{source}");
    }
}

#[test]
fn native_mixin_roots_keep_duplicate_and_inconsistent_mro_closed() {
    for source in [
        "class A: pass\nclass B: pass\nclass Bad(A,B,A): pass\n",
        "class A: pass\nclass B: pass\nclass X(A,B): pass\nclass Y(B,A): pass\nclass Bad(X,Y): pass\n",
        "class A: pass\nclass B: pass\nA=B\nclass Bad(A,B): pass\n",
    ] {
        let root = crate::test_temp::Root::new("root-mixin-refuse");
        let path = root.join("entry.py");
        std::fs::write(&path, source).unwrap();
        let mut session = crate::Session::default();
        assert!(
            crate::compile_linked_locations(&mut session, &path, &[], true, None, true).is_err(),
            "{source}"
        );
        assert!(!session.diagnostics.is_empty(), "{source}");
    }
}

// 首先证明新入口确实被发射；不能把整图偶然走过旧门当成 AOT 准入。
#[test]
fn independent_roots_emit_the_exact_ordered_capability() {
    let root = crate::test_temp::Root::new("root-mixin");
    let path = root.join("entry.py");
    std::fs::write(
        &path,
        include_str!("../../../tests/e2e/phase3/m3_11_ordinary_mi_root_mixins.py"),
    )
    .unwrap();
    let mut session = crate::Session::default();
    let (linked, _, _) =
        crate::compile_linked_locations(&mut session, &path, &[], true, None, true).unwrap();
    let mut actual = std::collections::BTreeMap::new();
    for (_, function) in linked.functions.iter() {
        for (_, block) in function.body.blocks.iter() {
            for stmt in &block.stmts {
                let Statement::Assign {
                    value:
                        Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::PrepareSiblingClass),
                            args,
                        },
                    ..
                } = stmt
                else {
                    continue;
                };
                let [
                    Operand::Const(Constant::Str(name)),
                    Operand::Array(bases),
                    Operand::Const(Constant::Str(keys)),
                ] = args.as_slice()
                else {
                    panic!("意外的构造签名：{args:?}");
                };
                assert!(
                    actual
                        .insert(name.as_str(), (bases.len(), keys.as_str()))
                        .is_none()
                );
            }
        }
    }
    assert_eq!(
        actual,
        [
            ("Prefix", (0, "")),
            ("Middle", (0, "")),
            ("End", (0, "")),
            ("All", (3, "@roots:Prefix,Middle,End")),
            ("Pair", (2, "@roots:Middle,End")),
            ("Swap", (3, "@roots:Middle,Prefix,End"))
        ]
        .into_iter()
        .collect()
    );
}

// 原精确 E(D) 拒绝现改为真同源入口闭图正例；其余兄弟入口负控均保留。
#[test]
fn closed_entry_leaf_uses_one_live_source_capability_per_definition() {
    let source = include_str!("../../../tests/e2e/phase3/m3_11_ordinary_mi_entry_leaf.py");
    for aot in [false, true] {
        let root = crate::test_temp::Root::new("entry-closed-leaf");
        let path = root.join("entry.py");
        std::fs::write(&path, source).unwrap();
        let mut session = crate::Session::default();
        let (linked, _, _) =
            crate::compile_linked_locations(&mut session, &path, &[], aot, None, aot)
                .unwrap_or_else(|error| panic!("{error:?}: {:?}", session.diagnostics));
        let mut actual = std::collections::BTreeMap::new();
        let mut ordinary = 0;
        for (_, function) in linked.functions.iter() {
            for (_, block) in function.body.blocks.iter() {
                for statement in &block.stmts {
                    let Statement::Assign {
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(op),
                                args,
                            },
                        ..
                    } = statement
                    else {
                        continue;
                    };
                    if *op == RuntimeFn::PrepareOrdinaryMiClass {
                        ordinary += 1;
                    }
                    if *op != RuntimeFn::PrepareSiblingClass {
                        continue;
                    }
                    let [
                        Operand::Const(Constant::Str(name)),
                        Operand::Array(bases),
                        Operand::Const(Constant::Str(proof)),
                    ] = args.as_slice()
                    else {
                        panic!("wrong entry graph ABI {args:?}");
                    };
                    assert_eq!(
                        bases.len() + 1,
                        proof
                            .strip_prefix("@linked:@live:")
                            .unwrap()
                            .split(',')
                            .count()
                    );
                    assert!(actual.insert(name.as_str(), proof.as_str()).is_none());
                }
            }
        }
        if aot {
            assert_eq!(ordinary, 0);
            assert_eq!(
                actual,
                [
                    ("A", "@linked:@live:__main__#A"),
                    ("B", "@linked:@live:__main__#B,__main__#A"),
                    ("C", "@linked:@live:__main__#C,__main__#A"),
                    ("D", "@linked:@live:__main__#D,__main__#B,__main__#C"),
                    ("E", "@linked:@live:__main__#E,__main__#D"),
                ]
                .into_iter()
                .collect()
            );
        } else {
            assert!(ordinary > 0);
            assert!(actual.is_empty());
        }
    }
}
