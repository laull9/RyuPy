//! 用真正的导入图和 MIR 验证默认原生类图的归属、顺序与边界，不把名字相同当成对象相同。
use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
use std::collections::BTreeSet;

fn proof_for(nodes: &str, tail: &str, aot: bool) -> anyhow::Result<BTreeSet<String>> {
    proof_files(
        &[
            ("base.py", nodes),
            ("leaf.py", tail),
            ("entry.py", "import leaf\n"),
        ],
        aot,
    )
}

fn proof_files(files: &[(&str, &str)], aot: bool) -> anyhow::Result<BTreeSet<String>> {
    let temp = crate::test_temp::Root::new("linked-dag");
    for (name, source) in files {
        std::fs::write(temp.join(name), source)?;
    }
    let mut session = crate::Session::default();
    let (linked, _, _) =
        crate::compile_linked_locations(&mut session, &temp.join("entry.py"), &[], aot, None, aot)?;
    let mut result = BTreeSet::new();
    for (_, m) in linked.modules.iter() {
        for (_, block) in linked.functions[m.init].body.blocks.iter() {
            for statement in &block.stmts {
                if let Statement::Assign {
                    value:
                        Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::PrepareSiblingClass),
                            args,
                        },
                    ..
                } = statement
                    && let [
                        Operand::Const(Constant::Str(name)),
                        Operand::Array(bases),
                        Operand::Const(Constant::Str(plan)),
                    ] = args.as_slice()
                    && let Some(edges) = plan.strip_prefix("@linked:@live:")
                {
                    assert_eq!(
                        edges.split(',').next(),
                        Some(format!("{}#{name}", m.name).as_str())
                    );
                    assert_eq!(bases.len(), edges.matches(',').count());
                    assert!(result.insert(edges.to_owned()));
                }
            }
        }
    }
    Ok(result)
}

#[test]
fn three_local_roots_a_cross_module_single_child_and_unrelated_classes() {
    let nodes = "class A: pass\nclass B: pass\nclass C: pass\nclass Spare: pass\nclass Trio(C,A,B): pass\nclass Nested(Trio): pass\n";
    let tail = "from base import Trio as T\nclass Desc(T): pass\nclass Unrelated: pass\n";
    let refs = [
        "base#A",
        "base#B",
        "base#C",
        "base#Trio,base#C,base#A,base#B",
        "base#Nested,base#Trio",
        "leaf#Desc,base#Trio",
    ];
    assert_eq!(
        proof_for(nodes, tail, true).unwrap(),
        refs.map(str::to_owned).into_iter().collect()
    );
    assert!(proof_for(nodes, tail, false).unwrap().is_empty());
}

#[test]
fn unproved_decorated_keyword_and_special_roots_fail_closed() {
    for class in [
        "def wrap(c): return c\n@wrap\nclass A: pass\n",
        "class A(list): pass\n",
        "class A:\n    __slots__=('cell',)\n",
        "def make(): return object\nA=make()\n",
        "class A:\n    def __init_subclass__(cls): pass\n",
    ] {
        assert!(
            proof_for(
                &format!("{class}class B: pass\n"),
                "from base import A,B\nclass Mix(A,B): pass\n",
                true
            )
            .is_err(),
            "{class}"
        );
    }
}

#[test]
fn forwarding_graph_retains_order_and_only_issues_actual_definition_sites() {
    let files = [
        ("red.py", "class Base: pass\n"),
        ("blue.py", "class Base: pass\n"),
        (
            "a.py",
            "from red import Base as A\nfrom blue import Base as B\n",
        ),
        (
            "b.py",
            "from a import B as Right,A as Left\n__all__=['Left']\n",
        ),
        ("c.py", "from a import A as Side\n"),
        (
            "leaf.py",
            "from b import Right\nfrom c import Side\nclass First(Right,Side): pass\nclass Deep(First): pass\n",
        ),
        ("entry.py", "from leaf import Deep\n"),
    ];
    let expected = [
        "red#Base",
        "blue#Base",
        "leaf#First,blue#Base,red#Base",
        "leaf#Deep,leaf#First",
    ];
    assert_eq!(
        proof_files(&files, true).unwrap(),
        expected.map(str::to_owned).into_iter().collect()
    );
    assert!(proof_files(&files, false).unwrap().is_empty());
}

#[test]
fn ambiguous_conditional_factory_star_and_an_import_cycle_are_not_named_exports() {
    for relay in [
        "from red import Base as A\nfrom blue import Base as A\n",
        "if True:\n    from red import Base as A\n",
        "from red import Base\ndef make(): return Base\nA=make()\n",
        "from names import *\n",
        "from other import Back as A\n",
    ] {
        let files = [
            ("red.py", "class Base: pass\n"),
            ("blue.py", "class Base: pass\n"),
            ("names.py", "from red import Base as A\n"),
            ("other.py", "from relay import A as Back\n"),
            ("relay.py", relay),
            (
                "leaf.py",
                "from relay import A\nfrom blue import Base\nclass Join(A,Base): pass\n",
            ),
            ("entry.py", "from leaf import Join\n"),
        ];
        assert!(proof_files(&files, true).is_err(), "{relay}");
    }
}

#[test]
fn linked_class_identity_keeps_ordinary_layout_without_disabling_reflection_elsewhere() {
    let temp = crate::test_temp::Root::new("linked-dictionary-layout");
    for (name, text) in [
        (
            "base.py",
            "class Root:\n    def dictionary(self): return self.__dict__\nclass Cold:\n    def dictionary(self): return self.__dict__\nclass Peer: pass\n",
        ),
        (
            "join.py",
            "from base import Root,Peer\nclass Both(Root,Peer): pass\n",
        ),
        (
            "other.py",
            "class Root:\n    def dictionary(self): return self.__dict__\n",
        ),
        (
            "entry.py",
            "import other\nfrom join import Both\nprint(Both.__name__)\n",
        ),
    ] {
        std::fs::write(temp.join(name), text).unwrap();
    }
    for aot in [false, true] {
        let mut session = crate::Session::default();
        let (program, _, _) = crate::compile_linked_locations(
            &mut session,
            &temp.join("entry.py"),
            &[],
            aot,
            None,
            aot,
        )
        .unwrap();
        let base = program
            .modules
            .iter()
            .find(|(_, module)| module.name == "base")
            .unwrap()
            .1;
        let f = &program.functions[base.init];
        let mut dictionaries = 0;
        let mut linked = vec![];
        for (_, block) in f.body.blocks.iter() {
            for stmt in &block.stmts {
                match stmt {
                    Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::FinalizeReflectedOrdinaryClass),
                        ..
                    }) => dictionaries += 1,
                    Statement::Assign {
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::PrepareSiblingClass),
                                args,
                            },
                        ..
                    } => {
                        if let [Operand::Const(Constant::Str(name)), ..] = args.as_slice() {
                            linked.push(name.clone());
                        }
                    }
                    _ => {}
                }
            }
        }
        assert_eq!(dictionaries, if aot { 1 } else { 2 });
        let other = program
            .modules
            .iter()
            .find(|(_, module)| module.name == "other")
            .unwrap()
            .1;
        assert_eq!(
            program.functions[other.init]
                .body
                .blocks
                .iter()
                .flat_map(|(_, b)| &b.stmts)
                .filter(|stmt| matches!(
                    stmt,
                    Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::FinalizeReflectedOrdinaryClass),
                        ..
                    })
                ))
                .count(),
            1
        );
        linked.sort();
        assert_eq!(linked, if aot { vec!["Peer", "Root"] } else { vec![] });
    }
}

#[test]
fn actual_module_attributes_seed_general_class_dag() {
    let input = [
        ("origin.py", "class Root: pass\n"),
        ("side.py", "class Peer: pass\n"),
        (
            "leaf.py",
            "import origin as bank\nimport side\nclass Mix(bank.Root,side.Peer): pass\nclass Local(Mix): pass\n",
        ),
        ("entry.py", "import leaf\n"),
    ];
    assert_eq!(
        proof_files(&input, true).unwrap(),
        [
            "origin#Root",
            "side#Peer",
            "leaf#Mix,origin#Root,side#Peer",
            "leaf#Local,leaf#Mix"
        ]
        .map(str::to_owned)
        .into_iter()
        .collect()
    );
    assert!(proof_files(&input, false).unwrap().is_empty());
    for invalid in [
        "import origin as bank\nimport side\nbank=side\nclass Mix(bank.Root,side.Peer): pass\n",
        "import origin as bank\nimport side\nclass Mix(bank.Root(),side.Peer): pass\n",
        "import origin as bank\nimport side\nclass Mix(bank.inner.Root,side.Peer): pass\n",
    ] {
        let mut f = input;
        f[2].1 = invalid;
        assert!(proof_files(&f, true).is_err(), "{invalid}");
    }
}
