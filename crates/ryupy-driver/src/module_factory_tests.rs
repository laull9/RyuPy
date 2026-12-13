//! 从真实编译入口开始；先验证正常发布，再独立破坏登记和上下文。
use super::*;

fn session() -> Session {
    Session {
        instance_modules: vec!["orders".into()],
        ..Default::default()
    }
}

fn source(body: &str) -> (crate::test_temp::Root, SourceModule) {
    let root = crate::test_temp::Root::new("ordinary-factory");
    std::fs::write(root.join("main.py"), "import orders\n").unwrap();
    std::fs::write(root.join("orders.py"), body).unwrap();
    let mut isolated = session();
    let (mut graph, _) =
        crate::modules::load_build_graph(&mut isolated, &root.join("main.py"), &[], true).unwrap();
    assert_eq!(graph.len(), 2);
    (root, graph.remove(1))
}

const GOOD: &str = "rate = 5\nasync def price(q, scale=rate):\n    return q * scale\n";

#[test]
fn linked_before_mutation() {
    let mut s = session();
    let (root, src) = source(GOOD);
    let site = select(&s, &src).unwrap();
    let (mut linked, _, _) =
        crate::compile_linked(&mut s, &root.join("main.py"), &[], false, None).unwrap();
    let (id, m) = linked.modules.iter().nth(1).unwrap();
    let init = m.init;
    let proof = Record::new(
        site,
        &src,
        1,
        m.instance_capabilities,
        &m.location,
        false,
        None,
    )
    .unwrap();
    proof.linked(&linked).unwrap();
    linked.modules[id].name.push('X');
    assert!(proof.linked(&linked).is_err());
    assert_eq!(linked.modules[id].name.pop(), Some('X'));
    proof.linked(&linked).unwrap();
    let old = linked.modules[id].location.clone();
    linked.modules[id].location = ModuleLocation::SourceAbsolute("/another/orders.py".into());
    assert!(proof.linked(&linked).is_err());
    linked.modules[id].location = old;
    let old = linked.modules[id].file.clone();
    linked.modules[id].file = "foreign.py".into();
    assert!(proof.linked(&linked).is_err());
    linked.modules[id].file = old;
    linked.external_provider = Some("untrusted.json".into());
    assert!(proof.linked(&linked).is_err());
    linked.external_provider = None;
    linked.functions[init].source_file = "foreign.py".into();
    assert!(proof.linked(&linked).is_err());
    linked.functions[init].source_file = src.file.clone();
    proof.linked(&linked).unwrap();
    let body = &mut linked.functions[init];
    let state = body.module_state.unwrap();
    let ctx = body
        .body
        .blocks
        .iter_mut()
        .flat_map(|(_, b)| b.stmts.iter_mut())
        .find_map(|s| match s {
            Statement::Assign {
                value:
                    Rvalue::MakeFunction {
                        instance_context, ..
                    },
                ..
            } => Some(instance_context),
            _ => None,
        })
        .unwrap();
    assert_ne!(*ctx, Some(Operand::Local(state)));
    *ctx = Some(Operand::Local(state));
    assert!(proof.linked(&linked).is_err());
}

#[test]
fn borrowed_tree_and_foreign_settings() {
    let mut s = session();
    let (root, mut src) = source(GOOD);
    let (_, second) = source(GOOD);
    let site = select(&s, &src).unwrap();
    assert!(ryupy_hir::validate_instance_factory_aot(&src.parsed, site).is_empty());
    assert!(!ryupy_hir::validate_instance_factory_aot(&second.parsed, site).is_empty());
    assert!(!ryupy_hir::validate_instance_aot(&src.parsed).is_empty());
    let mut plan = crate::module_environments::plan(&s, &src, false);
    assert!(admit(&s, &src, &plan).is_some());
    plan.automatic = true;
    assert!(admit(&s, &src, &plan).is_none());
    let other = ModuleLocation::SourceAbsolute(second.resolved_source_path.display().to_string());
    assert!(Record::new(site, &second, 1, plan.capabilities, &other, false, None).is_err());
    assert!(Record::new(site, &src, 1, plan.capabilities, &other, false, None).is_err());
    let (_, _, token) = crate::source_catalog::resolve(&root, "colorsys")
        .unwrap()
        .unwrap();
    src.catalog = Some(token);
    assert!(select(&s, &src).is_none());
    src.catalog = None;
    src.kind = SourceKind::Entry;
    assert!(select(&s, &src).is_none());
    src.kind = SourceKind::Package;
    assert!(select(&s, &src).is_none());
    src.kind = SourceKind::ModuleFile;
    src.candidate = true;
    assert!(select(&s, &src).is_none());
    src.candidate = false;
    src.hard = false;
    assert!(select(&s, &src).is_none());
    src.hard = true;
    s.include_modules.push(src.name.clone());
    assert!(select(&s, &src).is_none());
    s.include_modules.clear();
    s.cpython_provider = Some("not-read".into());
    assert!(select(&s, &src).is_none());
}

#[test]
fn ast_cannot_borrow_direct_definition() {
    let s = session();
    for bad in [
        "if False:\n    pass\nelse:\n    async def price(): return 1\n",
        "def f():\n    async def price(): return 1\n",
        "async def price(): yield 1\n",
        "@identity\nasync def price(): return 1\n",
        "async def price(): return 1\nprice = None\n",
        "async def price(): return 1\nif False: del price\n",
        "async def price(): return 1\nimport random as price\n",
        "async def price(): return 1\nfrom other import *\n",
        "async def price(): return 1\nif False:\n    def price(): pass\n",
        "async def price(): return 1\ndef g():\n    global price\n    price = 3\n",
        "async def price(): return 1\ntry: pass\nexcept Exception as price: pass\n",
        "async def price(): return 1\nmatch x:\n    case price: pass\n",
        "async def price(): return 1\nasync def cost(): return 2\n",
    ] {
        let (_root, src) = source(bad);
        assert!(select(&s, &src).is_none(), "{bad}");
    }
}

#[test]
fn explicit_resource_anchor() {
    let mut s = session();
    let (root, src) = source(GOOD);
    let site = select(&s, &src).unwrap();
    let resources = root.join("resources.json");
    std::fs::write(
        &resources,
        r#"{"schema_version":1,"modules":[{"module":"orders","files":[]}]}"#,
    )
    .unwrap();
    let (mut p, _, plan) =
        crate::compile_linked(&mut s, &root.join("main.py"), &[], true, Some(&resources)).unwrap();
    let plan = plan.unwrap();
    let anchor = plan.module_location(1).unwrap();
    let (id, m) = p.modules.iter().nth(1).unwrap();
    let caps = m.instance_capabilities;
    let proof = Record::new(site, &src, 1, caps, &m.location, true, Some(anchor)).unwrap();
    proof.linked(&p).unwrap();
    assert!(Record::new(site, &src, 1, caps, &m.location, true, None).is_err());
    let wrong = ModuleLocation::ExecutableRelative(format!("other/{anchor}"));
    assert!(Record::new(site, &src, 1, caps, &wrong, true, Some(anchor)).is_err());
    p.modules[id].location = wrong;
    assert!(proof.linked(&p).is_err());
}
