//! 四个硬源码单元才可签发结构凭据。不凭重名、装饰器或运行时类型猜父类。
use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};

const FILES: &[(&str, &str)] = &[
    (
        "first",
        "class Basis:\n    def speak(self): return 'root'\n",
    ),
    (
        "left",
        "from first import Basis as Initial\nclass Left(Initial):\n    def speak(self): return 'left/' + super().speak()\n",
    ),
    (
        "right",
        "from first import Basis as Initial\nclass Right(Initial):\n    def speak(self): return 'right/' + super().speak()\n",
    ),
    (
        "join",
        "from left import Left as L\nfrom right import Right as R\nclass Both(R,L): pass\n",
    ),
    ("entry", "from join import Both\nprint(Both().speak())\n"),
];

fn files(name: &str, replace: &[(&str, &str)]) -> crate::test_temp::Root {
    let tmp = crate::test_temp::Root::new(name);
    for &(module, normal) in FILES {
        let src = replace
            .iter()
            .find(|(m, _)| *m == module)
            .map_or(normal, |(_, s)| *s);
        std::fs::write(tmp.join(format!("{module}.py")), src).unwrap();
    }
    tmp
}

#[test]
fn static_linked_diamond_aot_only_records_the_four_ordered_source_origins() {
    let root = files("static-linked", &[]);
    for aot in [false, true] {
        let mut s = crate::Session::default();
        let (linked, _, _) =
            crate::compile_linked_locations(&mut s, &root.join("entry.py"), &[], aot, None, aot)
                .unwrap_or_else(|e| panic!("{e}: {:?}", s.diagnostics));
        let mut actual = std::collections::BTreeMap::new();
        for (_, f) in linked.functions.iter() {
            for (_, b) in f.body.blocks.iter() {
                for st in &b.stmts {
                    let Statement::Assign {
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::PrepareSiblingClass),
                                args,
                            },
                        ..
                    } = st
                    else {
                        continue;
                    };
                    let [
                        Operand::Const(Constant::Str(name)),
                        Operand::Array(bases),
                        Operand::Const(Constant::Str(key)),
                    ] = args.as_slice()
                    else {
                        panic!("unexpected ABI")
                    };
                    if let Some(plan) = key.strip_prefix("@linked:@live:") {
                        assert_eq!(plan.matches(',').count(), bases.len());
                        assert!(actual.insert(name.as_str(), plan).is_none());
                    }
                }
            }
        }
        if aot {
            assert_eq!(
                actual,
                [
                    ("Basis", "first#Basis"),
                    ("Left", "left#Left,first#Basis"),
                    ("Right", "right#Right,first#Basis"),
                    ("Both", "join#Both,right#Right,left#Left")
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
fn static_linked_diamond_rejects_unproved_layouts_and_unstable_imports() {
    for (module, source) in [
        (
            "first",
            "def make(): return 1\nclass Basis:\n    field = make()\n",
        ),
        ("first", "class Basis:\n    __slots__ = ()\n"),
        (
            "left",
            "from first import Basis as A\nclass Left(A):\n    def __getattribute__(self,n): pass\n",
        ),
        (
            "left",
            "from first import Basis as A\ndef before(): return 1\nclass Left(A):\n    def f(self,x=before()): pass\n",
        ),
        (
            "left",
            "from first import Basis as A\nA=A\nclass Left(A): pass\n",
        ),
        (
            "join",
            "from left import Left as L\nfrom left import Left as R\nclass Both(L,R): pass\n",
        ),
    ] {
        let root = files("static-linked-guard", &[(module, source)]);
        let mut s = crate::Session::default();
        assert!(
            crate::compile_linked_locations(&mut s, &root.join("entry.py"), &[], true, None, true)
                .is_err(),
            "{source}"
        );
        assert!(!s.diagnostics.is_empty(), "{source}");
    }
}

#[test]
fn leftover_module_plan_is_an_error_even_with_no_experimental_features() {
    let mut pending = super::Plans::new();
    assert!(super::finish_plan(&pending).is_ok());
    pending.insert(
        "unemitted".to_owned(),
        [("Member".to_owned(), "unemitted#Member".to_owned())].into(),
    );
    assert_eq!(
        super::finish_plan(&pending).unwrap_err().to_string(),
        "普通类图中存在未发射的源码"
    );
    pending.remove("unemitted");
    assert!(super::finish_plan(&pending).is_ok());
}

#[test]
fn ordinary_imported_definition_is_issued_at_its_source_only_for_the_actual_class_store() {
    let root = files(
        "direct-function-receipt",
        &[(
            "first",
            "from provider import choose as take\nclass Basis:\n    target=take\n    alias=target\n",
        )],
    );
    std::fs::write(
        root.join("provider.py"),
        "def choose(self): return self\ndef unrelated(self): return self\n",
    )
    .unwrap();
    for aot in [false, true] {
        let mut session = crate::Session::default();
        let (linked, _, _) = crate::compile_linked_locations(
            &mut session,
            &root.join("entry.py"),
            &[],
            aot,
            None,
            aot,
        )
        .unwrap_or_else(|e| panic!("{e}: {:?}", session.diagnostics));
        let mut receipts = Vec::new();
        for (_, module) in linked.modules.iter() {
            for (_, block) in linked.functions[module.init].body.blocks.iter() {
                for stmt in &block.stmts {
                    let val = match stmt {
                        Statement::Eval(r) | Statement::Assign { value: r, .. } => r,
                        _ => continue,
                    };
                    let Rvalue::Call {
                        callee: Callee::Runtime(op),
                        args,
                    } = val
                    else {
                        continue;
                    };
                    if matches!(
                        op,
                        RuntimeFn::PublishLinkedFunction | RuntimeFn::CaptureLinkedFunctionValue
                    ) {
                        let consts: Vec<_> = args
                            .iter()
                            .filter_map(|v| match v {
                                Operand::Const(Constant::Str(name)) => Some(name.clone()),
                                _ => None,
                            })
                            .collect();
                        receipts.push((module.name.as_str(), *op, consts));
                    }
                }
            }
        }
        if aot {
            assert_eq!(receipts.len(), 2);
            assert!(receipts.contains(&(
                "provider",
                RuntimeFn::PublishLinkedFunction,
                vec!["choose".into()]
            )));
            assert!(receipts.contains(&(
                "first",
                RuntimeFn::CaptureLinkedFunctionValue,
                vec!["take".into(), "provider".into(), "choose".into()]
            )));
        } else {
            assert!(receipts.is_empty());
        }
    }
}

#[test]
fn automatic_instance_provider_issues_only_the_function_actually_stored_at_its_module_definition() {
    let root = files(
        "linked-generation",
        &[(
            "first",
            "from provider import choose as use_value\nclass Basis:\n    field=use_value\n",
        )],
    );
    std::fs::write(root.join("state.py"), "first=True\nold=None\n").unwrap();
    std::fs::write(root.join("provider.py"),"import state\ndef choose(self): return self\ndef other(self):return self\nif state.first:\n    state.old=choose\n    state.first=False\n    raise ValueError('retry')\n").unwrap();
    assert_instance_issuer(root.as_path());
}

#[test]
fn recovered_native_source_issues_current_object_without_needing_prior_function_escape() {
    let root = files(
        "linked-recovered-definition",
        &[(
            "first",
            "from provider import choose as use_value\nclass Basis:\n    field = use_value\n",
        )],
    );
    std::fs::write(root.join("state.py"), "phase=0\n").unwrap();
    std::fs::write(root.join("provider.py"), "import state\nphase=state.phase\ndef choose(self): return phase\ndef other(self):return phase\nif not phase:\n    state.phase=1\n    raise ValueError('first')\n").unwrap();
    std::fs::write(
        root.join("entry.py"),
        "try: import provider\nexcept ValueError: pass\nimport provider\nfrom join import Both\n",
    )
    .unwrap();
    assert_instance_issuer(root.as_path());
}

fn assert_instance_issuer(root: &std::path::Path) {
    for aot in [false, true] {
        let mut sess = crate::Session::default();
        let (linked, _, _) =
            crate::compile_linked_locations(&mut sess, &root.join("entry.py"), &[], aot, None, aot)
                .unwrap_or_else(|e| panic!("{e}: {:?}", sess.diagnostics));
        let mut got = Vec::new();
        for (_, m) in linked.modules.iter() {
            if m.name != "provider" {
                continue;
            }
            assert_eq!(m.execution, ryupy_mir::ModuleExecutionKind::InstanceGlobals);
            for (_, b) in linked.functions[m.init].body.blocks.iter() {
                let mut stored = None;
                for st in &b.stmts {
                    let val = match st {
                        Statement::Eval(r) | Statement::Assign { value: r, .. } => r,
                        _ => continue,
                    };
                    let Rvalue::Call {
                        callee: Callee::Runtime(op),
                        args,
                    } = val
                    else {
                        continue;
                    };
                    match (*op, args.as_slice()) {
                        (
                            RuntimeFn::InstanceStoreName,
                            [_, Operand::Const(Constant::Str(n)), Operand::Local(val)],
                        ) => stored = Some((n.as_str(), *val)),
                        (
                            RuntimeFn::PublishLinkedFunction,
                            [Operand::Local(val), Operand::Const(Constant::Str(n))],
                        ) => {
                            assert_eq!(stored, Some((n.as_str(), *val)));
                            got.push(n.as_str());
                        }
                        _ => {}
                    }
                }
            }
        }
        assert_eq!(got, if aot { vec!["choose"] } else { vec![] });
    }
}
