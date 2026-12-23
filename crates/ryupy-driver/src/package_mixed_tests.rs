//! 父读必须由此前的实际语句发布。篡改 MIR 别名、来源与父发布位置须在发射前拒绝。
use super::*;
fn project() -> (crate::test_temp::Root, Session) {
    let r = crate::test_temp::Root::new("package-mixed");
    std::fs::create_dir(r.join("pkg")).unwrap();
    for (p, s) in [
        ("entry.py", "import pkg"),
        (
            "pkg/__init__.py",
            "flag=None\nfrom .a import x as stable\nfrom .b import *\ndef ns():\n return globals()",
        ),
        ("pkg/a.py", "x=7"),
        (
            "pkg/b.py",
            "from . import stable as v,flag as absent\nfrom .a import *",
        ),
    ] {
        std::fs::write(r.join(p), s).unwrap()
    }
    (
        r,
        Session {
            experimental_package_star_mixed: Some("pkg".into()),
            ..Default::default()
        },
    )
}
#[test]
fn signing_a_mixed_site_does_not_authorize_wrong_local_or_missing_root_store() {
    let (r, mut s) = project();
    for mode in ["target", "alias", "parent", "store"] {
        let (mut p, _, _) =
            crate::compile_linked(&mut s, &r.join("entry.py"), &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let g = p.package_star_dag.as_mut().unwrap();
        let root = g.root;
        match mode {
            "target" => {
                let row = g.nodes.iter_mut().find(|n| n.0 == root).unwrap();
                row.1.swap(0, 1);
            }
            "alias" => {
                let rows = g.mixed.as_mut().unwrap();
                let r = rows.iter_mut().find(|x| x.0 == root).unwrap();
                r.1[0] = ryupy_base::mixed_fromlist::MixedFrom::Named(vec![(
                    "x".into(),
                    "replacement".into(),
                )]);
            }
            "parent" => {
                let rows = g.mixed.as_mut().unwrap();
                let row = rows
                    .iter_mut()
                    .find(|x| x.0 != root && !x.1.is_empty())
                    .unwrap();
                row.1[0] = ryupy_base::mixed_fromlist::MixedFrom::Named(vec![(
                    "stable".into(),
                    "v".into(),
                )]);
            }
            _ => {
                let f = &mut p.functions[p.modules[root].init];
                for (_, b) in f.body.blocks.iter_mut() {
                    b.stmts.retain(|s|!matches!(s,ryupy_mir::Statement::Eval(ryupy_mir::Rvalue::Call{callee:ryupy_mir::Callee::Runtime(ryupy_mir::RuntimeFn::InstanceStoreName),args}) if matches!(args.as_slice(),[_,ryupy_mir::Operand::Const(ryupy_mir::Constant::Str(key)),_] if key=="flag")));
                }
            }
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{mode}"
        );
    }
}
#[test]
fn later_conditional_builtin_and_indirect_cyclic_parents_do_not_publish() {
    let (r, mut s) = project();
    for read in ["late", "len", "unwritten", "__builtins__"] {
        std::fs::write(
            r.join("pkg/b.py"),
            format!("from . import {read} as v\nfrom .a import *"),
        )
        .unwrap();
        std::fs::write(
            r.join("pkg/__init__.py"),
            "from .a import x as stable\nfrom .b import *\nlate=3\ndef ns():\n return globals()",
        )
        .unwrap();
        assert!(
            crate::compile_linked(&mut s, &r.join("entry.py"), &[], false, None).is_err(),
            "{read}"
        );
    }
    std::fs::write(r.join("pkg/b.py"), "from .a import x\nfrom .a import *").unwrap();
    std::fs::write(r.join("pkg/a.py"), "from .b import *\nx=5").unwrap();
    assert!(crate::compile_linked(&mut s, &r.join("entry.py"), &[], false, None).is_err());
}
