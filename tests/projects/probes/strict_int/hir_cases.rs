fn reject_integer(source: &str) {
    let mut db = ryupy_base::SourceDb::default();
    let (parsed, diagnostics) = ryupy_syntax::parse(db.add("strict.py", source), source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (_, errors) = lower_module(&parsed, &ModuleInfo::default(), source);
    assert!(
        errors.iter().any(|e| e.code == Some("E0100") && e.message == "未知基类 `int`"),
        "{source}: {errors:?}"
    );
}

#[test]
fn strict_int_trial_fails_closed_for_other_bodies() {
    for body in [
        "__slots__ = ()",
        "def __new__(cls): return 0",
        "def __init__(self): pass",
        "def __index__(self): return 4",
        "def __hash__(self): return -1",
        "def __reduce__(self, f=type(None), a=()): return a, f",
        "def __reduce__(self, f=type(3), a=()): return f, a",
        "def __reduce__(self, f=print(7), a=()): return f, a",
        "@staticmethod\n    def __reduce__(self, f=type(None), a=()): return f, a",
    ] {
        reject_integer(&format!("class N(int):\n    {body}\n"));
    }
    reject_integer("if True:\n    class N(int): pass\n");
    reject_integer("def dec(cls): return cls\n@dec\nclass N(int): pass\n");
    reject_integer("def type(x): return int\nclass N(int): pass\n");
    #[cfg(not(feature = "strict-int-trial"))]
    reject_integer("class N(int): pass\n");
}

#[cfg(feature = "strict-int-trial")]
#[test]
fn strict_int_trial_preserves_visible_identity_and_source_shadowing() {
    let module = lower(
        "class M(int): pass\nclass N(int):\n    'doc'\n    def __reduce__(item, f=type(None), a=()): return f, a\n",
        false,
    );
    assert_eq!(module.classes.len(), 2);
    for (_, class) in module.classes.iter() {
        assert!(class.strict_int_trial && class.deferred_runtime_base);
        assert!(class.decorated_binding.is_some());
        assert!(matches!(class.base, Some(ClassBase::Runtime(_))));
    }
    let shadow = lower("class int: pass\nclass N(int): pass\n", false);
    assert!(shadow.classes.iter().all(|(_, c)| !c.strict_int_trial));
}
