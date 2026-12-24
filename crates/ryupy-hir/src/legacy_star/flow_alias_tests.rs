//! 真实导入语句与星号写回共享动态槽；资格不来自名字相同或撤销既有静态认证。
use super::*;

fn parse(source: &str) -> ParsedModule {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("entry.py", source);
    let (parsed, errors) = ryupy_syntax::parse(file, source);
    assert!(errors.is_empty(), "{errors:?}");
    parsed
}

fn lower(
    source: &str,
    leaves: &Leaves,
    role: bool,
) -> (crate::Module, Vec<ryupy_base::Diagnostic>) {
    crate::lower::lower_with_file_role(
        None,
        #[cfg(feature = "native-forward")]
        None,
        &parse(source),
        &crate::ModuleInfo {
            name: "__main__".into(),
            file: "entry.py".into(),
            resolve_file_at_runtime: true,
            ..Default::default()
        },
        source,
        &["re", "typing"],
        leaves,
        false,
        true,
        false,
        role,
    )
}

fn flow(source: &str) -> StarExports {
    let proof = plan_annotated(&parse(source), "", &Leaves::new(), true).unwrap();
    assert!(proof.annotation_flow && proof.flow);
    proof
}

#[test]
fn actual_common_slot_and_each_star_site() {
    let leaves = Leaves::from([("origin".into(), flow("key=3\nabsent:int"))]);
    for source in [
        "from initial import value as key\nfrom origin import *\nprint(key)",
        "import initial as key\nfrom origin import *\nprint(key)",
        "from origin import *\nimport initial as key\nprint(key)",
        "import initial as key\nfrom origin import *\nfrom origin import *\nprint(key)",
    ] {
        assert!(has_flow_alias_conflicts(&parse(source), "", &leaves));
        assert!(
            lower(source, &leaves, false)
                .1
                .iter()
                .any(|e| e.message.contains("import *"))
        );
        let (module, errors) = lower(source, &leaves, true);
        assert!(errors.is_empty(), "{source}: {errors:?}");
        let slot = &module.flow_alias_slots["key"];
        assert_eq!(slot.star_ranges.len(), source.matches("import *").count());
        assert_eq!(
            module
                .vars
                .iter()
                .filter(|(_, v)| v.name.as_str() == "key" && v.is_global)
                .count(),
            1
        );
    }
}

#[test]
fn protected_consumers_or_unproved_publication_do_not_get_flow_permission() {
    let leaves = Leaves::from([("origin".into(), flow("key=3\nabsent:int"))]);
    for source in [
        "import initial as key\nfrom origin import *\nclass D(key.Base): pass",
        "from typing import NamedTuple as key\nclass D(key):\n x:int\nfrom origin import *",
        "from initial import decorate as key\n@key\ndef f(): pass\nfrom origin import *",
        "from initial import value as key\ndef f(x:key): pass\nfrom origin import *",
        "if True: import initial as key\nfrom origin import *",
        "import initial as key\nimport other as key\nfrom origin import *",
        "import initial as key\nkey=4\nfrom origin import *",
        "import initial as key\nfrom origin import *\ndel key",
        "import initial as key\nfrom origin import *\nkey.custom=4",
    ] {
        let (module, errors) = lower(source, &leaves, true);
        assert!(
            !errors.is_empty() && module.flow_alias_slots.is_empty(),
            "{source}: {errors:?}"
        );
    }
    let source = "from re import error as key\ntry: pass\nexcept key: pass\nfrom origin import *";
    let (module, errors) = lower(source, &leaves, true);
    assert!(
        module.protected_exports.contains(&"key".to_owned()),
        "{errors:?}"
    );
    assert!(errors.iter().any(|d| d.code == Some("E0100")));
}

#[test]
fn different_static_protocol_cannot_share_the_conflicting_slot() {
    let leaves = Leaves::from([
        ("origin".into(), flow("key=3\nabsent:int")),
        ("other".into(), plan(&parse("key=4")).unwrap()),
    ]);
    let source = "import initial as key\nfrom origin import *\nfrom other import *";
    let (module, errors) = lower(source, &leaves, true);
    assert!(module.flow_alias_slots.is_empty());
    assert!(errors.iter().any(|e| e.message.contains("import *")));
}
