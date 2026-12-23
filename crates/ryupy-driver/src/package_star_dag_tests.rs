//! 在真实源码图及完成的 MIR 上分别篡改实体、站点、类能力、回边与路径；默认模式不获此授权。
use super::*;
fn graph() -> (crate::test_temp::Root, Session) {
    let r = crate::test_temp::Root::new("package-star-dag");
    std::fs::create_dir(r.join("p")).unwrap();
    for (path, txt) in [
        ("entry.py", "import p"),
        (
            "p/__init__.py",
            "from .sink import *\nfrom .source import *\ndef ns():\n return globals()",
        ),
        ("p/sink.py", "from .source import *\nv=10"),
        (
            "p/source.py",
            "class T:\n def active(self):\n  return v\nv=9",
        ),
    ] {
        std::fs::write(r.join(path), txt).unwrap();
    }
    (
        r,
        Session {
            experimental_package_star_dag: Some("p".into()),
            ..Default::default()
        },
    )
}
#[test]
fn linked_dag_identifies_each_exact_receiver_and_class_source() {
    let (r, mut s) = graph();
    for fault in ["order", "cycle", "missing", "class", "receiver"] {
        let (mut p, _, _) =
            crate::compile_linked(&mut s, &r.join("entry.py"), &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let id = |n: &str| p.modules.iter().find(|(_, m)| m.name == n).unwrap().0;
        let (root, sink, src) = (id("p"), id("p.sink"), id("p.source"));
        let nodes = &mut p.package_star_dag.as_mut().unwrap().nodes;
        match fault {
            "order" => nodes.iter_mut().find(|n| n.0 == root).unwrap().1.swap(0, 1),
            "cycle" => nodes.iter_mut().find(|n| n.0 == sink).unwrap().1[0] = sink,
            "class" => nodes.iter_mut().find(|n| n.0 == src).unwrap().2 = false,
            "missing" => nodes.retain(|n| n.0 != src),
            _ => nodes.iter_mut().find(|n| n.0 == sink).unwrap().0 = src,
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{fault}"
        );
    }
}
#[test]
fn unsafe_class_other_edges_and_dynamic_source_remain_outside_dag() {
    let (r, mut s) = graph();
    let f = r.join("p/source.py");
    for bad in [
        "from .sink import *",
        "from . import sink",
        "import os",
        "if True:\n from .sink import *",
        "from .nested.s import *",
        "x=unknown()",
        "class T(Base):\n pass",
        "@hook\nclass T:\n pass",
        "class T:\n def __del__(self):\n  pass",
        "class T:\n @property\n def x(self):\n  return 3",
        "class T:\n def f(self,x=foreign()):\n  return x",
    ] {
        std::fs::write(&f, bad).unwrap();
        assert!(
            crate::compile_linked(&mut s, &r.join("entry.py"), &[], false, None).is_err(),
            "{bad}"
        );
    }
    std::fs::write(f, "v=9").unwrap();
    let pkg = r.join("p/__init__.py");
    let original = std::fs::read_to_string(&pkg).unwrap();
    for bad in [
        "x=unknown()",
        "class Q:\n pass",
        "if flag:\n from .sink import *",
        "import other",
        "x=getattr(v,'__import__')",
        "x=__import__('other')",
    ] {
        std::fs::write(&pkg, format!("{original}\n{bad}")).unwrap();
        assert!(
            crate::compile_linked(&mut s, &r.join("entry.py"), &[], false, None).is_err(),
            "{bad}"
        );
    }
}
