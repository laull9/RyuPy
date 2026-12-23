//! 通过真实入口检查每个来源、绝对与跨层相对解析，以及祖先完成目标后的缓存重读。
use super::*;
fn fixture(name: &str) -> std::path::PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures")
        .join(name)
        .join("entry.py")
        .canonicalize()
        .unwrap()
}
#[test]
fn qualified_two_independent_roots() {
    use schedule::Event::*;
    for (n, root, size, parent_read) in [
        ("native_star_qualified_functions", "umber", 6, "umber"),
        (
            "native_star_qualified_nested_parent",
            "harbor",
            5,
            "harbor.bundle",
        ),
    ] {
        let g = inspect(&fixture(n), root).unwrap();
        assert_eq!(g.modules.len(), size);
        assert!(!g.module_effects_verified && !g.runtime_verified);
        assert_eq!(
            g.path_events
                .iter()
                .filter(|e| matches!(e, Enter(_)))
                .count(),
            size
        );
        assert!(
            g.path_events
                .iter()
                .any(|e| matches!(e,ReadActive(_,t,_) if g.modules[t].name==parent_read))
        );
        assert_eq!(
            g.path_events
                .iter()
                .any(|e| matches!(e, CompletedByAncestor(_))),
            root == "harbor"
        );
        assert!(
            g.modules
                .values()
                .flat_map(|v| &v.sites)
                .any(|s| s.level == 0)
        );
        assert!(
            g.modules
                .values()
                .flat_map(|v| &v.sites)
                .any(|s| s.level > 0)
        );
    }
}

fn project() -> crate::test_temp::Root {
    let r = crate::test_temp::Root::new("origin-source");
    std::fs::create_dir_all(r.join("pkg/deep")).unwrap();
    for (p, src) in [
        ("entry.py", "import pkg"),
        (
            "pkg/__init__.py",
            "from .seed import value as prior\nfrom .deep.leaf import *",
        ),
        ("pkg/seed.py", "value=None"),
        ("pkg/deep/__init__.py", "from .. import prior as alias"),
        ("pkg/deep/leaf.py", "from . import alias as local"),
    ] {
        std::fs::write(r.join(p), src).unwrap();
    }
    r
}
#[test]
fn conditional_publication_cycles_outside_origins_and_fake_source_kind_are_rejected() {
    let r = project();
    let path = r.join("entry.py");
    assert!(inspect(&path, "pkg").is_ok());
    for wrong in [
        "from .. import abs as alias",
        "from ...seed import value",
        "from pathlib import Path",
        "from .leaf import *",
    ] {
        std::fs::write(r.join("pkg/deep/__init__.py"), wrong).unwrap();
        assert!(inspect(&path, "pkg").is_err(), "{wrong}");
    }
    std::fs::write(
        r.join("pkg/deep/__init__.py"),
        "from .. import prior as alias",
    )
    .unwrap();
    std::fs::write(
        r.join("pkg/__init__.py"),
        "from .deep.leaf import *\nfrom .seed import value as prior",
    )
    .unwrap();
    assert!(inspect(&path, "pkg").is_err());
}
#[test]
fn differing_source_roles_bytes_aliases_and_reparsed_ast_never_authenticate() {
    let r = project();
    let path = r.join("entry.py");
    let mut s = Session::default();
    let (mut all, _) = modules::load_build_graph(&mut s, &path, &[], true).unwrap();
    let i = all.iter().position(|v| v.name == "pkg.deep.leaf").unwrap();
    assert!(collect(&all, &s, &r, "pkg", false, false, false).is_ok());
    all[i].package = "pkg".into();
    assert!(collect(&all, &s, &r, "pkg", false, false, false).is_err());
    all[i].package = "pkg.deep".into();
    all[i].parsed = s.parse_python(all[i].parsed.file, "pass").unwrap().0;
    assert!(collect(&all, &s, &r, "pkg", false, false, false).is_err());
    let leaf = r.join("pkg/deep/leaf.py");
    std::fs::hard_link(&leaf, r.join("other.py")).unwrap();
    assert!(inspect(&path, "pkg").is_err());
    std::fs::remove_file(&leaf).unwrap();
    std::os::unix::fs::symlink(r.join("other.py"), &leaf).unwrap();
    assert!(inspect(&path, "pkg").is_err());
}
