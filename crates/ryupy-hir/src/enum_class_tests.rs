//! Enum首切不能静默放行普通类语义；公开绑定与成员名单在HIR显式保存。
use crate::{ClassBase, ModuleInfo, NativeBase, lower_module_with_native_exceptions};
use ryupy_base::SourceDb;
fn lower(source: &str, native: &[&str]) -> (crate::Module, Vec<ryupy_base::Diagnostic>) {
    let mut db = SourceDb::default();
    let file = db.add("enums.py", source);
    let (parsed, errors) = ryupy_syntax::parse(file, source);
    assert!(errors.is_empty());
    lower_module_with_native_exceptions(
        &parsed,
        &ModuleInfo {
            stock_thin_functions: false,
            foreign_class_construction: false,
            introspection_profile: false,
            instance_capabilities: Default::default(),
            instance_globals: false,
            resolve_file_at_runtime: false,
            name: "__main__".into(),
            package: String::new(),
            file: "enums.py".into(),
        },
        source,
        native,
    )
}
#[test]
fn native_enum_records_member_aliases_and_requires_delayed_public_binding() {
    let (module, errors) = lower(
        "from enum import Enum as Base\nclass Values(Base):\n    A = 1\n    B = A\n    C = 'text'\n    D = True\n    E = None\n    F = -2\n    def label(self):\n        return self.name\n",
        &["enum"],
    );
    assert!(errors.is_empty(), "{errors:?}");
    let (_, class) = module.classes.iter().next().unwrap();
    assert!(matches!(
        class.base,
        Some(ClassBase::Native {
            kind: NativeBase::Enum,
            ..
        })
    ));
    assert!(class.decorated_binding.is_some());
    assert!(!class.is_exception);
    assert_eq!(
        class
            .enum_members
            .as_ref()
            .unwrap()
            .iter()
            .map(|name| name.as_str())
            .collect::<Vec<_>>(),
        ["A", "B", "C", "D", "E", "F"]
    );
    assert_eq!(module.protected_exports, ["Base"]);
}
#[test]
fn dynamic_members_special_hooks_duplicate_names_and_enum_subclasses_are_rejected() {
    for body in [
        "A = []",
        "__private = 1",
        "mro = 1",
        "def name(self):\n        return 1",
        "@staticmethod\n    def label():\n        return 1",
        "A = 1.5",
        "A = int('1')",
        "A = unknown",
        "_ignore_ = 'A'",
        "A = 1\n    A = 2",
        "A: int = 1",
        "def __new__(cls):\n        pass",
        "A = 1\n    def A(self):\n        pass",
        "def label(self):\n        pass\n    label = 1",
    ] {
        let source = format!("from enum import Enum\nclass Value(Enum):\n    {body}\n");
        assert!(
            lower(&source, &["enum"])
                .1
                .iter()
                .any(|d| d.code == Some("E0100")),
            "{source}"
        );
    }
    let mixed = "from enum import Enum\nfrom dataclasses import dataclass\n@dataclass\nclass C(Enum):\n    A = 1\n";
    assert!(
        lower(mixed, &["enum", "dataclasses"])
            .1
            .iter()
            .any(|d| d.code == Some("E0100"))
    );
    let source =
        "from enum import Enum\nclass First(Enum):\n    A = 1\nclass Second(First):\n    B = 2\n";
    assert!(
        lower(source, &["enum"])
            .1
            .iter()
            .any(|d| d.code == Some("E0100"))
    );
    // 缺少原生身份时只能走普通运行时守卫，不能偷用EnumFinalize。
    let (module, errors) = lower(
        "from enum import Enum\nclass First(Enum):\n    A = 1\n",
        &[],
    );
    assert!(errors.is_empty(), "{errors:?}");
    assert!(module.classes.iter().all(|(_, class)| matches!(
        class.base,
        Some(crate::ClassBase::Runtime(_))
    ) && class.enum_members.is_none()));
}

#[test]
fn auto_requires_native_stable_import_and_plain_integer_enum() {
    for source in [
        "import enum as e\nclass X(e.Enum):\n    A = e.auto()\n    B = A\n",
        "from enum import Enum as E, auto as pick\nclass X(E):\n    A = pick()\n",
    ] {
        let (module, errors) = lower(source, &["enum"]);
        assert!(errors.is_empty(), "{errors:?}");
        assert!(module.classes.iter().any(|(_, c)| {
            c.body
                .iter()
                .any(|item| matches!(item.kind, crate::ClassItemKind::EnumAuto { line: 3, .. }))
        }));
        let (shadowed, _) = lower(source, &[]);
        assert!(!shadowed.classes.iter().any(|(_, c)| {
            c.body
                .iter()
                .any(|item| matches!(item.kind, crate::ClassItemKind::EnumAuto { .. }))
        }));
    }
    for body in [
        "X = pick(1)",
        "X = pick(value=1)",
        "X = pick(*[])",
        "X = unknown()",
        "X = e.something.auto()",
        "pick = 1\n    X = pick()",
        "e = 1\n    X = e.auto()",
        "X = 'text'\n    Y = pick()",
        "X = pick()\n    Y = None",
        "def _generate_next_value_(name, start, count, last):\n        return 77\n    X = pick()",
    ] {
        let source = format!(
            "import enum as e\nfrom enum import auto as pick\nclass Values(e.Enum):\n    {body}\n"
        );
        assert!(
            lower(&source, &["enum"])
                .1
                .iter()
                .any(|d| d.code == Some("E0100")),
            "{source}"
        );
    }
    for source in [
        "from enum import Enum, auto\nauto = int\nclass C(Enum):\n    A = auto()\n",
        "from enum import Enum, auto\nclass C(Enum):\n    A = auto()\nauto = int\n",
        "from enum import Enum\nfrom other import auto\nclass C(Enum):\n    A = auto()\n",
        "from enum import Flag, auto\nclass C(Flag):\n    A = auto()\n",
        "from enum import Enum\nclass C(Enum):\n    A = auto()\nfrom enum import auto\n",
    ] {
        assert!(
            lower(source, &["enum"])
                .1
                .iter()
                .any(|d| d.code == Some("E0100")),
            "{source}"
        );
    }
    let (normal, _) = lower(
        "from enum import auto\nclass C:\n    X = auto()\n",
        &["enum"],
    );
    assert!(normal.classes.iter().all(|(_, c)| {
        c.enum_members.is_none()
            && !c
                .body
                .iter()
                .any(|item| matches!(item.kind, crate::ClassItemKind::EnumAuto { .. }))
    }));
}

#[test]
fn direct_enum_order_slots_are_methods_and_do_not_enter_the_members() {
    let (module, errors) = lower(
        "import enum as e\nclass Level(e.Enum):\n    LOW = 1\n    HIGH = 2\n    def __lt__(self, other):\n        return NotImplemented\n    def __le__(self, other):\n        return NotImplemented\n    def __gt__(self, other):\n        return NotImplemented\n    def __ge__(self, other):\n        return NotImplemented\n",
        &["enum"],
    );
    assert!(errors.is_empty(), "{errors:?}");
    let (_, class) = module.classes.iter().next().unwrap();
    assert_eq!(
        class
            .enum_members
            .as_ref()
            .unwrap()
            .iter()
            .map(|n| n.as_str())
            .collect::<Vec<_>>(),
        ["LOW", "HIGH"]
    );
    for body in [
        "def __eq__(self, other):\n        return True",
        "def __hash__(self):\n        return 0",
        "async def __lt__(self, other):\n        return True",
        "@staticmethod\n    def __lt__(other):\n        return True",
        "def __lt__(self, other):\n        return True\n    __lt__ = 1",
    ] {
        let source = format!("from enum import Enum\nclass C(Enum):\n    A = 1\n    {body}\n");
        assert!(
            lower(&source, &["enum"])
                .1
                .iter()
                .any(|d| d.code == Some("E0100")),
            "{source}"
        );
    }
    assert!(lower("from enum import Flag\nclass C(Flag):\n    A = 1\n    def __lt__(self, other):\n        return True\n", &["enum"])
        .1.iter().any(|d| d.code == Some("E0100")));
}
