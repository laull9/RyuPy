//! 原生星号端点、文件身份与拒绝域回归。
use super::*;
fn setup() -> crate::test_temp::Root {
    let root = crate::test_temp::Root::new("package-star-pair");
    std::fs::create_dir(root.join("box")).unwrap();
    for (file, code) in [
        ("entry.py", "import box"),
        (
            "box/__init__.py",
            "from .rows import *\ndef state():\n return globals()",
        ),
        ("box/rows.py", "v=3\n__all__=['v']"),
    ] {
        std::fs::write(root.join(file), code).unwrap();
    }
    root
}
#[test]
fn role_tracks_real_package_leaf_and_canonical_source() {
    let root = setup();
    let mut session = Session {
        experimental_package_star: Some("box.rows".into()),
        ..Default::default()
    };
    let (mut p, _, _) =
        crate::compile_linked(&mut session, &root.join("entry.py"), &[], false, None).unwrap();
    ryupy_mir::validate::validate_linked_exports(&p).unwrap();
    let (id, m) = p
        .modules
        .iter()
        .find(|(_, m)| m.name == "box.rows")
        .unwrap();
    let init = m.init;
    p.modules[id].instance_capabilities.stable_star = Role::OrdinarySource;
    p.functions[init].instance_capabilities.stable_star = Role::OrdinarySource;
    assert!(ryupy_mir::validate::validate_linked_exports(&p).is_err());
    std::fs::hard_link(root.join("box/rows.py"), root.join("other.py")).unwrap();
    assert!(crate::compile_linked(&mut session, &root.join("entry.py"), &[], false, None).is_err());
}
#[test]
fn two_edges_follow_real_control_flow_and_reject_substituted_sources() {
    let root = setup();
    std::fs::write(root.join("box/next.py"), "v=4").unwrap();
    std::fs::write(
        root.join("box/__init__.py"),
        "from .rows import *\nfrom .next import *\ndef space():\n return globals()",
    )
    .unwrap();
    let mut s = Session {
        experimental_package_star_chain: Some("box.rows,box.next".into()),
        ..Default::default()
    };
    let (mut p, _, _) =
        crate::compile_linked(&mut s, &root.join("entry.py"), &[], false, None).unwrap();
    ryupy_mir::validate::validate_linked_exports(&p).unwrap();
    for (_, m) in p.modules.iter_mut() {
        let role = match m.instance_capabilities.stable_star {
            Role::PackageChainLeaf(0) => Role::PackageChainLeaf(1),
            Role::PackageChainLeaf(1) => Role::PackageChainLeaf(0),
            _ => continue,
        };
        m.instance_capabilities.stable_star = role;
        p.functions[m.init].instance_capabilities.stable_star = role;
    }
    // 实体集合和两条合法调用都存在，只篡改来源在执行路径中的序号。
    assert!(ryupy_mir::validate::validate_linked_exports(&p).is_err());
    for body in ["import box\nv=3", "class X:\n pass", "__all__=foreign()"] {
        std::fs::write(root.join("box/next.py"), body).unwrap();
        assert!(crate::compile_linked(&mut s, &root.join("entry.py"), &[], false, None).is_err());
    }
}
#[test]
fn unproven_child_or_cycle_are_not_authorized() {
    let root = setup();
    for bad in ["import box\nv=3", "class X:\n pass", "__all__=foreign()"] {
        std::fs::write(root.join("box/rows.py"), bad).unwrap();
        let mut s = Session {
            experimental_package_star: Some("box.rows".into()),
            ..Default::default()
        };
        assert!(crate::compile_linked(&mut s, &root.join("entry.py"), &[], false, None).is_err());
    }
}
