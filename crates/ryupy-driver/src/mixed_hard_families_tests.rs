//! 实际闭图中的旧硬导入与嵌套 owner、独立位置/权限和未知组合控制。
use crate::{Session, test_temp::Root};
use ryupy_mir::ModuleExecutionKind;
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;

fn write(root: &std::path::Path, path: &str, source: &str) {
    let path = root.join(path);
    std::fs::create_dir_all(path.parent().unwrap()).unwrap();
    std::fs::write(path, source).unwrap();
}

const ORIGIN: &str = "namespace=globals()\ndef outer(x):\n    def inner(): return x\n    return inner\ncallback=outer(7)\n";

fn setup(label: &str) -> Root {
    let root = Root::new(label);
    for (path, source) in [
        ("origin.py", ORIGIN),
        ("lake/__init__.py", "first=1\n"),
        ("lake/child.py", "x=2\ny=3\n"),
        (
            "lake/reader.py",
            "def read():\n    from .child import x,y\n    return x+y\n",
        ),
        ("plain/__init__.py", ""),
        ("plain/only.py", "v=3\n"),
        (
            "entry.py",
            "from lake import first,child\nimport lake.reader as r\nimport plain.only\nimport origin\nprint(first,child.x,r.read(),plain.only.v,origin.callback())\n",
        ),
    ] {
        write(&root, path, source);
    }
    root
}

fn session(aot: bool, enable: bool) -> Session {
    let mut s = Session {
        experimental_mixed_hard_families: enable,
        ..Default::default()
    };
    s.default_source_state.aot_request = aot;
    s
}

#[test]
fn only_actual_family_registrations_receive_v3_authority_while_all_anchors_remain() {
    for aot in [false, true] {
        let root = setup("mixed-hard-family");
        let input = root.join("entry.py");
        let mut off = session(aot, false);
        assert!(crate::compile_linked_locations(&mut off, &input, &[], true, None, aot).is_err());
        assert!(off.render_diagnostics(false).contains("同图执行尚未证明"));
        let mut on = session(aot, true);
        let (linked, sources, resources) =
            crate::compile_linked_locations(&mut on, &input, &[], true, None, aot)
                .unwrap_or_else(|error| panic!("{error:?}: {}", on.render_diagnostics(false)));
        assert_eq!(
            linked.hard_named_sources,
            BTreeSet::from(["lake".into(), "lake.child".into(), "lake.reader".into()])
        );
        assert_eq!(
            linked
                .modules
                .iter()
                .filter(|(_, m)| m.execution == ModuleExecutionKind::InstanceGlobals)
                .map(|(_, m)| m.name.as_str())
                .collect::<Vec<_>>(),
            ["origin"]
        );
        if aot {
            let resources = resources.unwrap();
            assert_eq!(resources.locations.len(), sources.len());
            let payload = linked.optional_sources.unwrap();
            let decoded: Value = serde_json::from_str(&payload).unwrap();
            assert_eq!(decoded["schema_version"], 3);
            let locations = decoded["locations"].as_object().unwrap();
            assert_eq!(
                locations
                    .keys()
                    .map(String::as_str)
                    .collect::<BTreeSet<_>>(),
                BTreeSet::from(["lake", "lake.child", "lake.reader"])
            );
            assert!(
                locations
                    .values()
                    .all(|loc| loc["kind"] == 2 && loc["registration"] == "active")
            );
            let audit = resources.automatic.unwrap().manifest;
            assert_eq!(audit["schema_version"], 2);
            assert_eq!(audit["mode"], super::MODE);
            assert_eq!(
                audit["automatic_instance_modules"],
                serde_json::json!(["origin"])
            );
            assert_eq!(
                audit["hard_authority_modules"],
                serde_json::json!(["lake", "lake.child", "lake.reader"])
            );
            assert_eq!(
                audit["candidate_payload_sha256"],
                format!("{:x}", Sha256::digest(payload.as_bytes()))
            );
        } else {
            assert!(resources.is_none() && linked.optional_sources.is_none());
        }
    }
}

#[test]
fn physical_alias_and_ambiguous_path_never_receive_mixed_authority() {
    let root = setup("mixed-hard-identity");
    std::fs::hard_link(root.join("lake/child.py"), root.join("alias.py")).unwrap();
    for aot in [false, true] {
        let mut s = session(aot, true);
        assert!(
            crate::compile_linked_locations(&mut s, &root.join("entry.py"), &[], true, None, aot)
                .is_err()
        );
        assert!(s.render_diagnostics(false).contains("唯一物理文件"));
    }
    std::fs::remove_file(root.join("alias.py")).unwrap();
    // 同目录有扩展竞争，原 hard authority 本就不能签发。
    write(&root, "lake/child.abi3.so", "not an extension");
    for aot in [false, true] {
        let mut s = session(aot, true);
        assert!(
            crate::compile_linked_locations(&mut s, &root.join("entry.py"), &[], true, None, aot)
                .is_err()
        );
        assert!(s.render_diagnostics(false).contains("混合硬源实验"));
    }
    std::fs::remove_file(root.join("lake/child.abi3.so")).unwrap();
    std::fs::rename(root.join("lake/child.py"), root.join("backing.py")).unwrap();
    std::os::unix::fs::symlink(root.join("backing.py"), root.join("lake/child.py")).unwrap();
    for aot in [false, true] {
        let mut s = session(aot, true);
        assert!(
            crate::compile_linked_locations(&mut s, &root.join("entry.py"), &[], true, None, aot)
                .is_err()
        );
        assert!(s.render_diagnostics(false).contains("混合硬源实验"));
    }
}

#[test]
fn real_instance_caller_or_unproved_relative_site_does_not_borrow_legacy_receipt() {
    let root = setup("mixed-hard-caller");
    write(
        &root,
        "origin.py",
        "namespace=globals()\ndef outer(x):\n    def inner():\n        from lake import first,child\n        return x+first+child.x\n    return inner\ncallback=outer(7)\n",
    );
    for aot in [false, true] {
        let mut s = session(aot, true);
        assert!(
            crate::compile_linked_locations(&mut s, &root.join("entry.py"), &[], true, None, aot)
                .is_err()
        );
        // 旧实例语法若不接受此站点，也不得使它取得Legacy来源。
        let diagnostic = s.render_diagnostics(false);
        assert!(diagnostic.contains("[E0100]"), "{diagnostic}");
    }
    write(&root, "origin.py", ORIGIN);
    write(
        &root,
        "lake/reader.py",
        "def read():\n    from .missing import x,y\n    return x+y\n",
    );
    // 绝对站点仍有真证，但缺失相对目标不能被它顺带授予。
    for aot in [false, true] {
        let mut s = session(aot, true);
        assert!(
            crate::compile_linked_locations(&mut s, &root.join("entry.py"), &[], true, None, aot)
                .is_err()
        );
        let diagnostic = s.render_diagnostics(false);
        assert!(
            diagnostic.contains("存在未认证的具名或相对站点"),
            "{diagnostic}"
        );
    }
}

#[cfg(not(any(feature = "native-linked-diamond", feature = "native-declared-slots")))]
#[test]
fn existing_real_package_c3_transit_cannot_borrow_new_hard_family_authority() {
    let root = Root::new("mixed-hard-c3-transit");
    let input = root.join("entry.py");
    for (path, source) in [
        ("origin.py", ORIGIN),
        ("source.py", "class First: pass\nclass Another: pass\n"),
        (
            "bundle/__init__.py",
            "from bundle.defs import Root as Public\n",
        ),
        ("bundle/defs.py", "from source import First as Root\n"),
        ("bundle/data.py", "x=1\ny=2\n"),
        (
            "bundle/reader.py",
            "def read():\n    from .data import x,y\n    return x+y\n",
        ),
        ("receiver.py", "from bundle import Public as Pick\n"),
        ("alias.py", "from receiver import Pick\n"),
        (
            "leaf.py",
            "from alias import Pick\nfrom source import Another\nclass Child(Pick,Another): pass\n",
        ),
        (
            "entry.py",
            "import origin\nimport bundle.reader as r\nfrom leaf import Child\nprint(r.read(),Child.__name__,origin.callback())\n",
        ),
    ] {
        write(&root, path, source);
    }
    let mut s = session(true, true);
    assert!(crate::compile_linked_locations(&mut s, &input, &[], true, None, true).is_err());
    let diagnostic = s.render_diagnostics(false);
    assert!(
        diagnostic.contains("尚未证明硬家族与普通类/函数来源或包中转"),
        "{diagnostic}"
    );
}
