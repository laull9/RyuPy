use crate::legacy_star::{Leaves, plan};
use crate::{HandlerSemantics, ModuleInfo, StmtKind, lower_module_with_stars};

fn parse(source: &str) -> ryupy_syntax::ParsedModule {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("case.py", source);
    let (parsed, d) = ryupy_syntax::parse(file, source);
    assert!(d.is_empty(), "{d:?}");
    parsed
}

fn owner() -> ModuleInfo {
    ModuleInfo {
        name: "p.consumer".into(),
        package: "p".into(),
        file: "consumer.py".into(),
        resolve_file_at_runtime: true,
        ..Default::default()
    }
}

fn lower(
    input: &str,
    leaf: &str,
    info: &ModuleInfo,
) -> (crate::Module, Vec<ryupy_base::Diagnostic>) {
    let mut leaves = Leaves::new();
    leaves.insert("p.leaf".into(), plan(&parse(leaf)).unwrap());
    lower_module_with_stars(&parse(input), info, input, &["re", "json"], &leaves)
}

#[test]
fn only_overwritten_imports_lose_static_identity() {
    let input = "import re\nimport json\nfrom .util import alias\nfrom .leaf import *\n\
                 def first():\n    try: pass\n    except re.error: pass\n\
                 def second():\n    try: pass\n    except json.JSONDecodeError: pass\n";
    let leaf = "import re\nfrom .util import alias\nre = 5\nalias = 7\n";
    let (module, d) = lower(input, leaf, &owner());
    assert!(d.is_empty(), "{d:?}");
    assert_eq!(module.protected_exports, ["json"]);
    let handlers: Vec<_> = module
        .functions
        .iter()
        .flat_map(|(_, f)| f.body.handlers.iter().map(|(_, h)| h))
        .collect();
    assert_eq!(handlers.len(), 2);
    assert!(handlers.iter().any(|h| {
        h.semantics == HandlerSemantics::SourceDynamic && h.types.is_none() && h.type_expr.is_some()
    }));
    assert!(handlers.iter().any(|h| {
        h.semantics == HandlerSemantics::SourceStatic
            && h.types
                .as_deref()
                .is_some_and(|t| t == ["json.JSONDecodeError"])
    }));
    let body = &module.functions[module.main].body;
    let mut bindings = Vec::new();
    for id in &body.root {
        match &body.stmts[*id].kind {
            StmtKind::Import { module, bind, .. } if module == "re" => bindings.push(*bind),
            StmtKind::ImportFrom {
                star_explicit: Some(false),
                names,
                ..
            } => {
                assert_eq!(names[0].0, "re");
                assert_eq!(names[1].0, "alias");
                bindings.push(names[0].1);
            }
            _ => {}
        }
    }
    assert_eq!(bindings.len(), 2);
    assert_eq!(bindings[0], bindings[1]);
    let crate::Binding::ModuleVar(id) = bindings[0] else {
        panic!("不是模块槽")
    };
    assert!(module.vars[id].is_global);
}

fn denied(input: &str, leaf: &str, info: &ModuleInfo) {
    let (_, d) = lower(input, leaf, info);
    assert!(
        d.iter()
            .any(|e| e.code == Some("E0100") && e.message.contains("import *")),
        "{input} / {leaf}: {d:?}"
    );
}

#[test]
fn aliases_late_imports_layout_and_other_authorities_stay_closed() {
    let base = "import re\nfrom .leaf import *\n";
    for leaf in [
        "re = 1",
        "import other as re",
        "import re as re",
        "import re\nimport re",
        "import re\n__all__ = ['re']",
        "from .util import re",
        "import re.extra",
    ] {
        denied(base, leaf, &owner());
    }
    for input in [
        "import re as re\nfrom .leaf import *",
        "import re\nfrom p.leaf import *",
        "from .leaf import *\nimport re",
        "if True: import re\nfrom .leaf import *",
        "import re\nif False: import re\nfrom .leaf import *",
        "import re\nfrom .leaf import *\nclass A(re.Base): pass",
        "import re\nfrom .leaf import *\n@re.wrap\ndef f(): pass",
        "import re\nfrom .leaf import *\nre.error = 2",
        "import re\nfrom .leaf import *\ndel re",
        "import re\nfrom .leaf import *\ndef f():\n    global re\n    re = None",
    ] {
        denied(input, "import re", &owner());
    }
    denied(
        "from .other import alias\nfrom .leaf import *",
        "from .util import alias",
        &owner(),
    );
    for info in [
        ModuleInfo {
            name: "p".into(),
            file: "__init__.py".into(),
            ..owner()
        },
        ModuleInfo {
            file: "other.py".into(),
            ..owner()
        },
        ModuleInfo {
            stock_thin_functions: true,
            ..owner()
        },
        ModuleInfo {
            foreign_class_construction: true,
            ..owner()
        },
        ModuleInfo {
            introspection_profile: true,
            ..owner()
        },
    ] {
        denied(base, "import re", &info);
    }
}

#[test]
fn one_bad_overlap_keeps_the_original_protected_identity() {
    let source = "import re\nimport json\nfrom .leaf import *\n\
                  try: pass\nexcept re.error: pass\n";
    let (module, d) = lower(source, "import re\njson = 1", &owner());
    assert!(d.iter().any(|e| e.message.contains("import *")));
    assert_eq!(module.protected_exports, ["re"]);
}

#[test]
fn dynamic_execution_cannot_assume_a_published_name() {
    let input = "import re\nfrom .leaf import *\nexec('re = None')\n";
    let (_, d) = lower(input, "import re", &owner());
    assert_eq!(d.len(), 1);
    assert_eq!(d[0].code, Some("E0100"));
    assert_eq!(d[0].message, "内建名称 `exec` 尚未实现");
    // 兄弟源码新增另一条未认证的边时，不能复用先前的覆盖权限。
    let changed = "import re\nfrom .leaf import *\nfrom .unseen import *";
    let (_, d) = lower(changed, "import re", &owner());
    assert!(d.iter().any(|e| {
        e.message.contains("import *")
            && usize::from(e.primary.span.range.start()) == changed.find('*').unwrap()
    }));
    assert!(plan(&parse("import re\nif True: __all__ = ['re']")).is_none());
}

#[test]
fn another_star_protocol_cannot_inherit_the_first_exemption() {
    let mut leaves = Leaves::new();
    leaves.insert("p.leaf".into(), plan(&parse("import re")).unwrap());
    let source = "import re\nfrom .leaf import *\nfrom .other import *\n";
    for extra in [
        plan(&parse("__all__ = ['token']")).unwrap(),
        plan(&parse("if flag: token=1\nelse: token=2")).unwrap(),
        crate::legacy_star::facade(
            &parse("from .child import token"),
            "p.other",
            &leaves,
            &Default::default(),
        )
        .unwrap(),
    ] {
        leaves.insert("p.other".into(), extra);
        let (_, d) = lower_module_with_stars(&parse(source), &owner(), source, &["re"], &leaves);
        assert!(d.iter().any(|e| {
            e.message.contains("import *")
                && usize::from(e.primary.span.range.start()) == source.find('*').unwrap()
        }));
    }
}

// 普通单测用内联输入，不联网。CI 先核原归档字节，再要求相同登记检查在完整源码上通过。
#[test]
fn two_edges_reuse_the_live_slots() {
    let initial = "import re\nimport sys\nimport typing\nfrom .util import replaced_by_pep8\n";
    let core = format!("{initial}from .exceptions import *\nfrom .actions import *\n");
    registration(&core, initial, "from .util import replaced_by_pep8", [4, 1]);
    if let Some(root) = std::env::var_os("RYUPY_TEST_SIBLING_SOURCES") {
        let root = std::path::PathBuf::from(root);
        let load = |name: &str| std::fs::read_to_string(root.join(name)).unwrap();
        registration(
            &load("core.py"),
            &load("exceptions.py"),
            &load("actions.py"),
            [13, 14],
        );
        println!("sibling-registration: core exceptions actions 13 14");
    }
}

fn registration(core: &str, first: &str, last: &str, counts: [usize; 2]) {
    let parsed = parse(core);
    let info = ModuleInfo {
        package: "pyparsing".into(),
        name: "pyparsing.core".into(),
        file: "core.py".into(),
        ..owner()
    };
    let mut leaves = Leaves::new();
    let sources = [("exceptions", first), ("actions", last)];
    for ((key, text), count) in sources.into_iter().zip(counts) {
        let selected = plan(&parse(text)).unwrap();
        assert!(!selected.explicit && !selected.facade);
        assert_eq!(selected.names.len(), count);
        leaves.insert(format!("pyparsing.{key}"), selected);
    }
    assert!(plan(&parsed).is_none());
    let body = &parsed.module.body;
    let mut globals = crate::scope::GlobalScope {
        deleted_names: crate::module_deletions::collect(body),
        exception_imports: crate::exception_imports::collect(body, &["re"]),
        dataclass_markers: crate::decorators::dataclass_markers(body),
        ..Default::default()
    };
    let key = crate::Name::from("re");
    assert!(globals.exception_imports.contains_key(&key));
    let (mut vars, mut slots) =
        crate::module_vars::collect_module_vars(&parsed, &info, &globals.deleted_names, false);
    let before = slots.clone();
    crate::legacy_star::register(&parsed, &info, &leaves, &mut globals, &mut vars, &mut slots);
    assert_eq!(globals.star_imports.len(), 2);
    for (range, path) in crate::legacy_star::edges(&parsed, &info.package) {
        assert_eq!(globals.star_imports[&range].names, leaves[&path].names);
    }
    assert!(!globals.exception_imports.contains_key(&key));
    for name in ["re", "sys", "typing", "replaced_by_pep8"] {
        let n = crate::Name::from(name);
        assert_eq!(before[&n], slots[&n]);
        assert!(vars[slots[&n]].is_global);
    }
}
