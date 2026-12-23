//! 动态单基只取得延后发布合同，源导入身份、实际MI与布局一律不静态推断。
use crate::*;

fn lower(source: &str, instance: bool) -> Module {
    let mut db = ryupy_base::SourceDb::default();
    let (parsed, diagnostics) = ryupy_syntax::parse(db.add("runtime_base.py", source), source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (module, diagnostics) = lower_module(
        &parsed,
        &ModuleInfo {
            instance_globals: instance,
            ..Default::default()
        },
        source,
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    module
}

#[test]
fn imported_alias_attribute_rebinding_and_local_descendants_are_runtime_contracts() {
    let module = lower(
        "from source import Base as Alias\nimport source\nclass A(Alias):\n    pass\nclass B(source.Base):\n    pass\nAlias=list\nclass C(Alias):\n    pass\nclass D(A):\n    pass\n",
        false,
    );
    for (_, class) in module.classes.iter() {
        assert!(class.deferred_runtime_base, "{}", class.name);
        assert!(class.decorated_binding.is_some());
        assert!(class.ordinary_mi_bases.is_none());
        assert!(matches!(class.base, Some(ClassBase::Runtime(_))));
    }
}

#[test]
fn decorated_local_base_is_not_assumed_to_keep_its_original_layout() {
    let module = lower(
        "def decorate(cls):\n    return cls\n@decorate\nclass Base:\n    pass\nclass Child(Base):\n    pass\nclass Grandchild(Child):\n    pass\n",
        false,
    );
    for (_, class) in module.classes.iter() {
        assert_eq!(class.deferred_runtime_base, class.name.as_str() != "Base");
    }
}

#[test]
fn static_single_inheritance_and_exception_path_remain_unchanged() {
    let module = lower(
        "class Base:\n    pass\nclass Child(Base):\n    pass\nclass Error(Exception):\n    pass\n",
        false,
    );
    for (_, class) in module.classes.iter() {
        assert!(!class.deferred_runtime_base);
        assert!(class.ordinary_mi_bases.is_none());
    }
}

#[test]
fn instance_classes_keep_their_existing_explicit_contract() {
    let module = lower(
        "from source import Base\nclass Child(Base):\n    pass\n",
        true,
    );
    assert!(
        module
            .classes
            .iter()
            .all(|(_, class)| !class.deferred_runtime_base)
    );
}

fn reject_integer(source: &str) {
    let mut db = ryupy_base::SourceDb::default();
    let (parsed, diagnostics) = ryupy_syntax::parse(db.add("strict.py", source), source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (_, errors) = lower_module(&parsed, &ModuleInfo::default(), source);
    assert!(
        errors
            .iter()
            .any(|e| e.code == Some("E0100") && e.message == "未知基类 `int`"),
        "{source}: {errors:?}"
    );
}

#[test]
fn int_subclass_fails_closed_for_other_bodies() {
    for body in [
        "__slots__ = ()",
        "@staticmethod\n    def __new__(cls): return 0",
        "def __init__(self): pass",
        "def __float__(self): return 4.0",
        "def __add__(self, rhs): return 8",
        "def type(self): return int",
        "def regular(self, value=print(7)): return value",
        "def __index__(self): return 4",
        "def __hash__(self): return -1",
        "def __reduce__(self, f=type(3), a=()): return f, a",
        "def __reduce__(self, f=print(7), a=()): return f, a",
        "@staticmethod\n    def __reduce__(self, f=type(None), a=()): return f, a",
    ] {
        reject_integer(&format!("class N(int):\n    {body}\n"));
    }
    reject_integer("if True:\n    class N(int): pass\n");
    reject_integer("def dec(cls): return cls\n@dec\nclass N(int): pass\n");
    reject_integer("def type(x): return int\nclass N(int): pass\n");
    #[cfg(not(feature = "native-int-subclass"))]
    reject_integer("class N(int): pass\n");
}

#[cfg(feature = "native-int-subclass")]
#[test]
fn int_subclass_preserves_visible_identity_and_source_shadowing() {
    let module = lower(
        "class M(int):\n    def __new__(cls, x): return int.__new__(cls, x)\nclass N(int):\n    'doc'\n    def __reduce__(item, f=type(None), a=()): return f, a\n",
        false,
    );
    assert_eq!(module.classes.len(), 2);
    for (_, class) in module.classes.iter() {
        assert!(class.int_subclass && class.deferred_runtime_base);
        assert!(class.decorated_binding.is_some());
        assert!(matches!(class.base, Some(ClassBase::Runtime(_))));
    }
    let shadow = lower("class int: pass\nclass N(int): pass\n", false);
    assert!(shadow.classes.iter().all(|(_, c)| !c.int_subclass));
}

#[test]
fn plain_dataclass_child_reads_real_base_and_does_not_redeclare_init() {
    let m = lower(
        "from dataclasses import dataclass\n@dataclass\nclass Event:\n    n:int\nclass Reading(Event):\n    unit:str\n",
        false,
    );
    let child = m.classes.iter().last().unwrap().1;
    assert!(matches!(child.base, Some(ClassBase::Runtime(_))));
    assert!(child.deferred_runtime_base);
    assert!(!child.runtime_dataclass);
    assert!(!child.is_exception);
}

#[test]
fn plain_dataclass_child_does_not_enable_frozen_or_redecorated_classes() {
    for (parent, child) in [
        ("@dataclass(frozen=True)", ""),
        ("@dataclass", "@dataclass\n"),
    ] {
        let source = format!(
            "from dataclasses import dataclass\n{parent}\nclass Root:\n    n:int\n{child}class Bad(Root):\n    pass\n"
        );
        let mut db = ryupy_base::SourceDb::default();
        let (parsed, errors) = ryupy_syntax::parse(db.add("guard.py", &source), &source);
        assert!(errors.is_empty());
        let (_, errors) = lower_module(&parsed, &ModuleInfo::default(), &source);
        assert!(errors.iter().any(|d| d.code == Some("E0100")), "{source}");
    }
}
