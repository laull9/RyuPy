//! 词法类冷ABI的真实PE引用签名；不依赖HIR或类型层。
use dotnetdll::prelude::*;
#[test]
fn lexical_class_factory_references_have_exact_clr_signatures() {
    let program = crate::exact_i64_tests::program();
    let bytes = crate::emit_assembly(
        &program,
        &crate::EmitOptions {
            assembly_name: "LexicalClassAbiProbe".into(),
            entry_source_path: None,
        },
    )
    .unwrap();
    let res = Resolution::parse(&bytes, ReadOptions::default()).unwrap();
    for (name, expected) in [
        #[cfg(feature = "native-abc-views")]
        (
            "PrepareNativeViewClass",
            msig! { static object(string, object[], string) },
        ),
        (
            "PrepareSiblingClass",
            msig! { static object(string, object[], string) },
        ),
        (
            "PrepareOrdinaryMiClass",
            msig! { static object(string, object[]) },
        ),
        (
            "PrepareRuntimeDerivedClass",
            msig! { static object(string, object[]) },
        ),
        #[cfg(feature = "native-type-factory")]
        (
            "PrepareOwned",
            msig! {static object(string,object[],object[],long)},
        ),
        #[cfg(feature = "native-type-factory")]
        ("CaptureOwnedTypeCall", msig! {static object(object,long)}),
        #[cfg(feature = "native-int-subclass")]
        (
            "PrepareIntSubclass",
            msig! { static object(string, object[]) },
        ),
        (
            "PrepareLexical",
            msig! { static object(string, string, object, object[]) },
        ),
        ("Begin", msig! { static object(string, string, object[]) }),
        ("Abort", msig! { static void(object) }),
        (
            "PrepareNamedTuple",
            msig! { static object(string, string, object, object) },
        ),
        ("Finish", msig! { static object(object) }),
        ("NamespaceContains", msig! { static bool(object, string) }),
        ("NamespaceGet", msig! { static object(object, string) }),
        (
            "NamespaceSet",
            msig! { static void(object, string, object) },
        ),
    ] {
        assert!(
            res.method_references
                .iter()
                .any(|method| method.name == name && method.signature == expected),
            "{name}"
        );
    }
    // The compiled lexical operation must not fall back to the generic public factory.
    assert!(
        !res.method_references
            .iter()
            .any(|method| method.name == "Prepare"),
        "generic Prepare must not be emitted by the compiled lexical product"
    );
}
