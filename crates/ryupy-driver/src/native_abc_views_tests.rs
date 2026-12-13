//! 独立视图族的编译期审计：不按包名、类名或参数个数猜 ABC 身份。
use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};

#[test]
fn native_abc_views_freeze_import_order_and_local_keys() {
    for aot in [false, true] {
        let root = crate::test_temp::Root::new("views");
        let path = root.join("entry.py");
        std::fs::write(
            &path,
            include_str!("../../../tests/aot/ordinary_mi/views.py"),
        )
        .unwrap();
        let mut session = crate::Session::default();
        let (linked, _, _) =
            crate::compile_linked_locations(&mut session, &path, &[], aot, None, aot)
                .unwrap_or_else(|error| panic!("{error:?}: {:?}", session.diagnostics));
        let mut actual = std::collections::BTreeMap::new();
        for (_, function) in linked.functions.iter() {
            for (_, block) in function.body.blocks.iter() {
                for statement in &block.stmts {
                    let Statement::Assign {
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::PrepareNativeViewClass),
                                args,
                            },
                        ..
                    } = statement
                    else {
                        continue;
                    };
                    let [
                        Operand::Const(Constant::Str(name)),
                        Operand::Array(bases),
                        Operand::Const(Constant::Str(plan)),
                    ] = args.as_slice()
                    else {
                        panic!("wrong ABI {args:?}");
                    };
                    assert_eq!(bases.len(), 1 + usize::from(plan.contains(',')));
                    assert!(actual.insert(name.as_str(), plan.as_str()).is_none());
                }
            }
        }
        assert_eq!(
            actual,
            [
                ("Rows", "abc:Mapping,Set"),
                ("Keys", "abc:Set,Mapping"),
                ("Child", "local:Keys"),
                ("Leaf", "local:Child")
            ]
            .into_iter()
            .collect()
        );
    }
}

#[test]
fn native_abc_views_reject_ambiguous_and_unrelated_sources() {
    for body in [
        "class V(M,M): pass",
        "class V(M,S,M): pass",
        "class User: pass\nclass V(M,User): pass",
        "class V(M): pass\nV=S\nclass Child(V): pass",
        "class V(M): pass\ndef mutate():\n    global V\n    del V\nclass Child(V): pass",
        "class V(M): pass\nfrom collections.abc import Set as T\nclass Other(T): pass",
        "class V(M): pass\nclass V(S): pass",
        "def keep(v): return v\n@keep\nclass V(M): pass",
    ] {
        let root = crate::test_temp::Root::new("view-guard");
        let path = root.join("entry.py");
        std::fs::write(
            &path,
            format!("from collections.abc import Mapping as M, Set as S\n{body}\n"),
        )
        .unwrap();
        let mut session = crate::Session::default();
        assert!(
            crate::compile_linked_locations(&mut session, &path, &[], true, None, true).is_err(),
            "{body}"
        );
        assert!(
            session
                .diagnostics
                .iter()
                .any(|d| d.message.contains("多继承C3")),
            "{body}: {:?}",
            session.diagnostics
        );
    }
}
