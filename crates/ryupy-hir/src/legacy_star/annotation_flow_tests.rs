//! 新注解星号凭据仅允许真实注解-only未绑定槽和精确依赖传播。
use super::*;

fn parse(source: &str) -> ParsedModule {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("origin.py", source);
    let (parsed, errors) = ryupy_syntax::parse(file, source);
    assert!(errors.is_empty(), "{errors:?}");
    parsed
}

#[test]
fn first_real_rhs_not_annotation_decl_determines_order() {
    let parsed =
        parse("held=7\nheld: str\nonly: int\nfirst: int=3\nonly=9\nif flag:\n absent: float\n");
    assert!(plan(&parsed).is_none());
    assert!(plan_annotated(&parsed, "", &Leaves::new(), false).is_none());
    let proof = plan_annotated(&parsed, "", &Leaves::new(), true).unwrap();
    assert!(
        proof.flow && proof.annotation_flow && proof.own_eager_annotations && !proof.hidden_flow
    );
    assert_eq!(proof.names, ["held", "first", "only"]);
    assert_eq!(
        proof.unpublished_annotations,
        BTreeSet::from(["absent".into()])
    );
    for src in [
        "x: int=1",
        "missing: (bound:=int)",
        "__all__: int",
        "future: int\n__annotations__={}",
        "from __future__ import annotations\nx:int",
    ] {
        assert!(
            plan_annotated(&parse(src), "", &Leaves::new(), true).is_none(),
            "{src}"
        );
    }
    assert!(!plan(&parse("x: int=1")).unwrap().annotation_flow);
}

#[test]
fn new_mode_transit_cannot_be_mistaken_for_legacy_or_hidden() {
    let source =
        plan_annotated(&parse("item:int=1\nabsent:str"), "", &Leaves::new(), true).unwrap();
    let leaves = Leaves::from([("origin".into(), source)]);
    let relay = parse("from origin import *\nclass __carrier__: pass\nlast=2");
    assert!(plan_composed(&relay, "", &leaves).is_none());
    let proof = plan_annotated(&relay, "", &leaves, false).unwrap();
    assert!(proof.annotation_flow && !proof.hidden_flow && !proof.own_eager_annotations);
    assert_eq!(proof.names, ["item", "last"]);
    let own = parse("from origin import *\nextra:int\nlast=2");
    assert!(plan_annotated(&own, "", &leaves, false).is_none());
    let proof = plan_annotated(&own, "", &leaves, true).unwrap();
    assert!(proof.own_eager_annotations && proof.unpublished_annotations.contains("extra"));
}

#[test]
fn hir_accepts_only_proved_unpublished_slot_and_actual_eager_role() {
    let lower = |source: &str, role: bool| {
        let parsed = parse(source);
        let proof = plan_annotated(&parsed, "", &Leaves::new(), true).unwrap();
        let leaves = Leaves::from([("origin".into(), proof)]);
        crate::lower::lower_with_file_role(
            None,
            #[cfg(feature = "native-forward")]
            None,
            &parsed,
            &crate::ModuleInfo {
                name: "origin".into(),
                file: "origin.py".into(),
                resolve_file_at_runtime: true,
                ..Default::default()
            },
            source,
            &[],
            &leaves,
            false,
            false,
            role,
            false,
        )
    };
    let (hir, errors) = lower("value:int=1\nmissing:int\n", true);
    assert!(errors.is_empty(), "{errors:?}");
    assert!(hir.legacy_annotation_flow);
    assert!(hir.vars.iter().any(|(_, v)| v.name.as_str() == "missing"));
    assert!(
        lower("value:int=1\nmissing:int\n", false)
            .1
            .iter()
            .any(|d| d.code == Some("E0100"))
    );
    assert!(
        lower("value:int=1\nmissing:int\nprint(unproved)\n", true)
            .1
            .iter()
            .any(|d| d.code == Some("E0100"))
    );
}
