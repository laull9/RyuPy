//! 用真实资源锚、普通包和不同导入点验证包只有中转资格；不使用手构 HIR 充当执行回执。
use crate::{Session, test_temp::Root};
use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
use std::collections::BTreeSet;

type Edges = (Vec<(String, String, String)>, BTreeSet<String>);

fn plan(label: &str, pkg: &str, receiver: &str, entry: &str, aot: bool) -> anyhow::Result<Edges> {
    let root = Root::new(label);
    let files = [
        ("source.py", "class First: pass\nclass Another: pass\n"),
        ("side.py", "import bundle\nbundle.__package__='alternate'\n"),
        ("undo.py", "import bundle\nbundle.__package__='bundle'\n"),
        ("bundle/__init__.py", pkg),
        ("bundle/defs.py", "from source import First as Root\n"),
        ("demand.py", "def stamp(): return globals()['__name__']\n"),
        ("receiver.py", receiver),
        ("alias.py", "from receiver import Pick\n"),
        (
            "leaf.py",
            "from alias import Pick\nfrom source import Another\nclass Child(Pick,Another): pass\n",
        ),
        ("entry.py", entry),
    ];
    for (file, text) in files {
        let path = root.join(file);
        std::fs::create_dir_all(path.parent().unwrap())?;
        std::fs::write(path, text)?;
    }
    let mut sess = Session::default();
    let (p, _, _) =
        crate::compile_linked_locations(&mut sess, &root.join("entry.py"), &[], aot, None, aot)
            .map_err(|e| anyhow::anyhow!("{e}:{}", sess.render_diagnostics(false)))?;
    let mut cold = vec![];
    let mut edges = BTreeSet::new();
    for (_, m) in p.modules.iter() {
        for (_, b) in p.functions[m.init].body.blocks.iter() {
            for s in &b.stmts {
                if let Statement::Assign {
                    value:
                        Rvalue::Call {
                            callee: Callee::Runtime(op),
                            args,
                        },
                    ..
                } = s
                {
                    match (op, args.as_slice()) {
                        (
                            RuntimeFn::ReadLinkedPackageMember,
                            [
                                Operand::Const(Constant::Str(pkg)),
                                Operand::Const(Constant::Str(member)),
                            ],
                        ) => cold.push((m.name.clone(), pkg.clone(), member.clone())),
                        (
                            RuntimeFn::PrepareSiblingClass,
                            [_, _, Operand::Const(Constant::Str(edge))],
                        ) => {
                            edges.insert(edge.clone());
                        }
                        _ => {}
                    }
                }
            }
        }
    }
    Ok((cold, edges))
}
const PACKAGE: &str = "from bundle.defs import Root as Public\n";
const ONE: &str = "from bundle import Public as Pick\n";
const ENTRY: &str =
    "import demand\nprint(demand.stamp())\nfrom leaf import Child\nprint(Child.__name__)\n";
#[test]
fn true_anchored_ordinary_package_is_only_the_selected_single_name_conduit() {
    let (cold, edges) = plan("package-cold", PACKAGE, ONE, ENTRY, true).unwrap();
    assert_eq!(
        cold,
        vec![("receiver".into(), "bundle".into(), "Public".into())]
    );
    assert_eq!(
        edges,
        BTreeSet::from([
            "@linked:@live:source#First".into(),
            "@linked:@live:source#Another".into(),
            "@linked:@live:leaf#Child,source#First,source#Another".into()
        ])
    );
    assert!(
        plan("package-jit", PACKAGE, ONE, ENTRY, false)
            .unwrap()
            .0
            .is_empty()
    );
}
#[test]
fn no_implicit_location_class_issuer_or_general_fromlist() {
    for (label, pkg, recv, entry) in [
        ("no-loc", PACKAGE, ONE, "from leaf import Child\n"),
        (
            "relative-initial",
            "from .defs import Root as Public\n",
            ONE,
            ENTRY,
        ),
        (
            "relative-transient",
            "import side\nfrom .defs import Root as Public\nimport undo\n",
            ONE,
            ENTRY,
        ),
        (
            "pkg-hook",
            "from source import First as Public\ndef __getattr__(name): return Public\n",
            ONE,
            ENTRY,
        ),
        ("pkg-class", "class Public: pass\n", ONE, ENTRY),
        (
            "grouped",
            PACKAGE,
            "from bundle import Public as Pick,defs as late\n",
            ENTRY,
        ),
        (
            "other-group",
            PACKAGE,
            ONE,
            "import demand\nfrom leaf import Child\ndef late():\n    from bundle import Public,defs\n",
        ),
        (
            "dynamic-alias",
            "from source import First\nPublic=First\n",
            ONE,
            ENTRY,
        ),
    ] {
        assert!(
            plan(label, pkg, recv, entry, true).is_err(),
            "{label} unexpectedly selected"
        );
    }
}
