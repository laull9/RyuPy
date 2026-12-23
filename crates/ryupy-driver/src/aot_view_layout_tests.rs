//! 默认 AOT 证明有限视图布局；不改变 Legacy JIT 的路线。
use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};

#[test]
fn aot_view_layout_only_rewrites_proven_bases_in_native_aot() {
    for aot in [false, true] {
        let root = crate::test_temp::Root::new("structural-views");
        let path = root.join("entry.py");
        std::fs::write(
            &path,
            include_str!("../../../tests/aot/ordinary_mi/views.py"),
        )
        .unwrap();
        let mut s = crate::Session::default();
        let (linked, _, _) = crate::compile_linked_locations(&mut s, &path, &[], aot, None, aot)
            .unwrap_or_else(|e| panic!("{e:?}: {:?}", s.diagnostics));
        let mut actual = std::collections::BTreeMap::new();
        for (_, f) in linked.functions.iter() {
            for (_, b) in f.body.blocks.iter() {
                for stmt in &b.stmts {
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
                        Operand::Const(Constant::Str(key)),
                    ] = args.as_slice()
                    else {
                        panic!("unexpected ABI: {args:?}")
                    };
                    if let Some(plan) = key.strip_prefix("@view:") {
                        assert_eq!(bases.len(), 1 + usize::from(plan.contains(',')));
                        assert!(actual.insert(name.as_str(), plan).is_none());
                    }
                }
            }
        }
        if aot {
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
        } else {
            assert!(actual.is_empty());
        }
    }
}

#[test]
fn aot_view_layout_excludes_dynamically_defined_or_unproven_slot_families() {
    for source in [
        "f=('x',)\nclass V(M):\n    __slots__=f\nclass W(V): pass",
        "class V(M):\n    __slots__=('x','x')",
        "class V(M):\n    __slots__=('x',)\nclass W(V):\n    __slots__=('x',)",
        "class V(M):\n    __slots__=('x',)\n    def x(self): pass",
        "class V(M):\n    __slots__=('__weakref__',)",
        "class V(M):\n    def __setattr__(self,k,v): pass",
        "class V(M): pass\nclass T: pass\nV=T\nclass W(V): pass",
        "class V(M,M): pass",
    ] {
        let root = crate::test_temp::Root::new("structural-view-guard");
        let path = root.join("entry.py");
        std::fs::write(
            &path,
            format!("from collections.abc import Mapping as M\n{source}\n"),
        )
        .unwrap();
        let mut s = crate::Session::default();
        assert!(
            crate::compile_linked_locations(&mut s, &path, &[], true, None, true).is_err(),
            "{source}"
        );
        assert!(
            s.diagnostics.iter().any(|d| d.message.contains("多继承C3")),
            "{source}: {:?}",
            s.diagnostics
        );
    }
}
