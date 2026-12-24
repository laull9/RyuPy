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

#[test]
fn actual_module_def_writes_are_not_star_or_import_sites_even_when_untaken() {
    let leaves = Leaves::from([("origin".into(), flow("key=11\nabsent:int"))]);
    for source in [
        "from initial import value as key\nflag=True\nfrom origin import *\nprint(key)\nif flag:\n def key(): return 23\nprint(key())",
        "from initial import value as key\nflag=True\nif flag:\n def key(): return 23\nprint(key())\nfrom origin import *\nprint(key)",
        "from initial import value as key\nfrom origin import *\nif False:\n def key(): return 23\nprint(key)",
    ] {
        let (module, errors) = lower(source, &leaves, true);
        // 既有语法资格初筛会允许；必须由实际ModuleVar的定义写入核销拒绝。
        assert!(
            module.flow_alias_slots.contains_key("key"),
            "{source}: {errors:?}"
        );
        let (slot, _) = module
            .vars
            .iter()
            .find(|(_, v)| v.name.as_str() == "key")
            .unwrap();
        assert!(module.functions.iter().any(|(_, f)| f.body.stmts.iter().any(|(_, s)| {
            matches!(&s.kind, crate::StmtKind::NestedDef { target: crate::AssignTarget::ModuleVar(id), .. }
                | crate::StmtKind::DecoratedDef { target: crate::AssignTarget::ModuleVar(id), .. } if *id == slot)
        })));
        assert!(
            errors
                .iter()
                .any(|d| d.code == Some("E0100") && d.message.contains("额外写入")),
            "{source}: {errors:?}"
        );
    }
}

#[test]
fn true_local_same_name_and_no_star_definition_remain_unaffected() {
    let leaves = Leaves::from([("origin".into(), flow("key=11\nabsent:int"))]);
    let source = "from initial import value as key\ndef local():\n def key(): return 23\n return key()\nprint(local(),key)\nfrom origin import *\nprint(key,local())";
    let (module, errors) = lower(source, &leaves, true);
    assert!(errors.is_empty(), "{errors:?}");
    assert!(module.flow_alias_slots.contains_key("key"));
    assert!(
        module
            .functions
            .iter()
            .any(|(_, f)| f.body.stmts.iter().any(|(_, s)| {
                matches!(
                    &s.kind,
                    crate::StmtKind::NestedDef {
                        target: crate::AssignTarget::Local(_),
                        ..
                    }
                )
            }))
    );
    let source = "from initial import value as key\nif True:\n def key(): return 23\nprint(key())";
    let (module, errors) = lower(source, &leaves, true);
    assert!(
        errors.is_empty() && module.flow_alias_slots.is_empty(),
        "{errors:?}"
    );
}

#[test]
fn actual_slot_mutation_and_duplicate_root_site_cannot_reuse_syntax_proof() {
    let leaves = Leaves::from([("origin".into(), flow("key=11\nabsent:int"))]);
    let source = "from initial import value as key\ndef local():\n def key(): return 23\n return key()\nfrom origin import *\nprint(key,local())";
    let mut module = lower(source, &leaves, true).0;
    let (slot, _) = module
        .vars
        .iter()
        .find(|(_, v)| v.name.as_str() == "key")
        .unwrap();
    let mut changed = 0;
    for (_, f) in module.functions.iter_mut() {
        for (_, stmt) in f.body.stmts.iter_mut() {
            if let crate::StmtKind::NestedDef { target, .. } = &mut stmt.kind
                && matches!(target, crate::AssignTarget::Local(_))
            {
                *target = crate::AssignTarget::ModuleVar(slot);
                changed += 1;
            }
        }
    }
    assert_eq!(changed, 1);
    let mut diagnostics = vec![];
    validate_flow_alias_slots(&module, &mut diagnostics);
    assert!(diagnostics.iter().any(|d| d.code == Some("E0100")));

    let (mut module, errors) = lower(source, &leaves, true);
    assert!(errors.is_empty(), "{errors:?}");
    let body = &mut module.functions[module.main].body;
    let import = *body
        .root
        .iter()
        .find(|&&id| {
            matches!(
                body.stmts[id].kind,
                crate::StmtKind::ImportFrom {
                    star_explicit: None,
                    ..
                }
            )
        })
        .unwrap();
    body.root.push(import);
    let mut diagnostics = vec![];
    validate_flow_alias_slots(&module, &mut diagnostics);
    assert!(diagnostics.iter().any(|d| d.code == Some("E0100")));
}
