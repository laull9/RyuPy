//! 能力选择与实际模块图严格分离；只编译，不执行模块正文。
use super::*;
struct Tree(crate::test_temp::Root);
impl Tree {
    fn new() -> Self {
        Self(crate::test_temp::Root::new("instance"))
    }
    fn write(&self, name: &str, source: &str) {
        std::fs::write(self.0.join(name), source).unwrap();
    }
}

#[test]
fn instance_selection_does_not_include_unknown_module() {
    let tree = Tree::new();
    tree.write("main.py", "x = 1\n");
    tree.write("other.py", "y = 2\n");
    let mut session = Session {
        instance_modules: vec!["other".into()],
        ..Default::default()
    };
    assert!(compile_linked(&mut session, &tree.0.join("main.py"), &[], false, None).is_err());
    assert!(
        session
            .render_diagnostics(false)
            .contains("不在实际源码依赖图")
    );
}
#[test]
fn instance_selection_preserves_unselected_static_abi() {
    let tree = Tree::new();
    tree.write("main.py", "import other\nx = 1\n");
    tree.write("other.py", "x = injected\nx += 1\nprint(x)\n");
    let mut session = Session {
        instance_modules: vec!["other".into()],
        ..Default::default()
    };
    let (program, _, _) =
        compile_linked(&mut session, &tree.0.join("main.py"), &[], false, None).unwrap();
    assert!(session.diagnostics.is_empty());
    for (_, module) in program.modules.iter() {
        let function = &program.functions[module.init];
        if module.name == "other" {
            assert_eq!(
                module.execution,
                ryupy_mir::ModuleExecutionKind::InstanceGlobals
            );
            assert!(function.module_state.is_some());
            assert!(module.exports.is_empty());
        } else {
            assert_eq!(
                module.execution,
                ryupy_mir::ModuleExecutionKind::LegacySingleton
            );
            assert!(function.module_state.is_none());
            assert!(!module.exports.is_empty());
        }
    }
}

#[test]
fn instance_selection_rejects_aot_without_resource_before_codegen() {
    let tree = Tree::new();
    tree.write("main.py", "import other\n");
    tree.write("other.py", "x = 1\n");
    let mut session = Session {
        instance_modules: vec!["other".into()],
        ..Default::default()
    };
    assert!(
        compile_linked_locations(&mut session, &tree.0.join("main.py"), &[], true, None, true)
            .is_err()
    );
    assert!(session.render_diagnostics(false).contains("需要资源清单"));
}
#[test]
fn instance_dump_rejects_missing_single_module_target() {
    let tree = Tree::new();
    tree.write("main.py", "x = 1\n");
    let mut session = Session {
        instance_modules: vec!["other".into()],
        ..Default::default()
    };
    assert!(dump(&mut session, &tree.0.join("main.py"), Stage::Mir).is_err());
    assert!(session.render_diagnostics(false).contains("单模块图"));
}

#[test]
fn instance_selection_preserves_preexisting_parse_diagnostics() {
    let tree = Tree::new();
    tree.write("main.py", "x =\n");
    for selected in [false, true] {
        let mut session = Session::default();
        let module = modules::load_single(&mut session, &tree.0.join("main.py")).unwrap();
        assert!(session.diagnostics.has_errors());
        if selected {
            session.instance_modules.push(module.name.clone());
        }
        let before = session.render_diagnostics(false);
        assert!(
            instance_modules::validate_selection(&mut session, &[module], 0, false, false, &[])
                .is_ok()
        );
        assert_eq!(session.render_diagnostics(false), before);
    }
}

#[test]
fn instance_dump_ast_preserves_parse_error_stage_boundary() {
    let tree = Tree::new();
    tree.write("main.py", "x =\n");
    for selection in [vec![], vec!["__main__".into()]] {
        let mut session = Session {
            instance_modules: selection,
            ..Default::default()
        };
        assert!(dump(&mut session, &tree.0.join("main.py"), Stage::Ast).is_ok());
        assert!(session.diagnostics.has_errors());
    }
    let mut session = Session {
        instance_modules: vec!["missing".into()],
        ..Default::default()
    };
    assert!(dump(&mut session, &tree.0.join("main.py"), Stage::Ast).is_err());
    assert!(session.render_diagnostics(false).contains("单模块图"));
}

#[test]
fn direct_globals_original_thirteen_fixtures_reject_in_real_session() {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/validation/instance_globals/negative");
    let cases: serde_json::Value =
        serde_json::from_slice(&std::fs::read(root.join("CASES.json")).unwrap()).unwrap();
    let cases = cases["cases"].as_array().unwrap();
    assert_eq!(cases.len(), 13);
    for case in cases {
        let id = case["id"].as_str().unwrap();
        let selected: Vec<String> = case["selected"]
            .as_array()
            .unwrap()
            .iter()
            .map(|v| v.as_str().unwrap().to_owned())
            .collect();
        assert_eq!(case["policy"], "OrdinaryDynamicPilot");
        assert_eq!(case["aot"], false);
        let input = root.join(case["input"].as_str().unwrap());
        let source = match id {
            "entry" => input.clone(),
            "package" => input.parent().unwrap().join("pkg/__init__.py"),
            _ => input.parent().unwrap().join("subject.py"),
        };
        let text = std::fs::read_to_string(&source).unwrap();
        let syntax = match id {
            "bare" => "return globals\n",
            "positional" | "parameter_positional" => "return globals(1)",
            "star" => "globals(*[])",
            "keyword_star" => "globals(**{})",
            "list_comp" => "[x for x in globals()]",
            "set_comp" => "{x for x in globals()}",
            "dict_comp" => "{x: x for x in globals()}",
            "generator_expr" => "(x for x in globals())",
            "generator_function" => "yield globals()",
            "default_off" => "return globals()",
            "entry" | "package" => "top = globals()",
            _ => panic!("未知手写输入ID：{id}"),
        };
        assert!(text.contains(syntax), "{id}: {text}");
        if id == "parameter_positional" {
            assert!(text.contains("def f(globals)"));
        }
        let mut session = Session {
            module_environment_policy: ModuleEnvironmentPolicy::OrdinaryDynamicPilot,
            instance_modules: selected,
            instance_direct_globals: case["instance_direct_globals"].as_bool().unwrap(),
            ..Default::default()
        };
        let error = match compile_linked(&mut session, &input, &[], false, None) {
            Ok(_) => panic!("{id}: unexpectedly compiled"),
            Err(error) => error,
        };
        assert!(error.is::<HasErrors>(), "{id}: {error:#}");
        assert!(session.render_diagnostics(false).contains("E0100"), "{id}");
        println!("A1_REJECT {id}: HasErrors/E0100");
    }
}

#[test]
fn package_globals_prove_package_ownership_and_frame_inheritance() {
    use ryupy_mir::{Operand, Rvalue, Statement};
    let input =
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../tests/cases/package_globals/main.py");
    let mut session = Session {
        instance_modules: vec!["orbit".into(), "outer.inner".into()],
        experimental_package_globals: true,
        ..Default::default()
    };
    let (mut program, _, _) = compile_linked(&mut session, &input, &[], false, None).unwrap();
    let mut selected = 0;
    for (_, m) in program.modules.iter() {
        let expected = matches!(m.name.as_str(), "orbit" | "outer.inner");
        assert_eq!(m.instance_capabilities.package_globals, expected);
        if expected {
            selected += 1;
            assert!(m.is_package && m.name == m.package && m.exports.is_empty());
            assert!(!m.instance_capabilities.provider_namespace);
        }
    }
    assert_eq!(selected, 2);
    let mut eager = 0;
    for (_, f) in program
        .functions
        .iter()
        .filter(|(_, f)| f.instance_capabilities.package_globals)
    {
        for s in f.body.blocks.iter().flat_map(|(_, b)| &b.stmts) {
            if let Statement::Assign {
                value:
                    Rvalue::MakeFunction {
                        func,
                        instance_context,
                        ..
                    },
                ..
            } = s
                && program.functions[*func].is_comprehension
            {
                assert_eq!(*instance_context, f.module_state.map(Operand::Local));
                eager += 1;
            }
        }
    }
    assert!(eager >= 8);
    let (_, forged) = program
        .modules
        .iter_mut()
        .find(|(_, m)| m.name == "orbit")
        .unwrap();
    forged.is_package = false;
    assert!(ryupy_mir::validate::validate_linked_exports(&program).is_err());
}

#[test]
fn package_globals_do_not_admit_entry_module_aot_or_lazy_frame() {
    let tree = Tree::new();
    std::fs::create_dir(tree.0.join("pkg")).unwrap();
    tree.write("main.py", "import pkg\nimport other\n");
    tree.write("other.py", "value = 1\n");
    tree.write("pkg/__init__.py", "value = 1\n");
    for (name, aot) in [
        ("__main__", false),
        ("other", false),
        ("missing", false),
        ("pkg", true),
    ] {
        let mut session = Session {
            instance_modules: vec![name.into()],
            experimental_package_globals: true,
            ..Default::default()
        };
        assert!(
            compile_linked_locations(&mut session, &tree.0.join("main.py"), &[], false, None, aot)
                .is_err()
        );
        assert!(session.render_diagnostics(false).contains("实验包globals"));
    }
    for source in [
        "def f():\n    return (x for x in globals())\n",
        "if False:\n    exec('pass')\n",
        "alias = globals\n",
    ] {
        tree.write("pkg/__init__.py", source);
        let mut session = Session {
            instance_modules: vec!["pkg".into()],
            experimental_package_globals: true,
            ..Default::default()
        };
        assert!(compile_linked(&mut session, &tree.0.join("main.py"), &[], false, None).is_err());
        assert!(session.render_diagnostics(false).contains("E0100"));
    }
}

#[test]
fn stable_star_link_requires_both_actual_endpoints_and_one_fixed_op() {
    use ryupy_mir::validate::validate_linked_exports;
    use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
    let t = Tree::new();
    std::fs::create_dir(t.0.join("post")).unwrap();
    t.write("main.py", "import post\nprint(post.head)\n");
    t.write("post/__init__.py", "head=1\nfrom .sheet import *\n");
    t.write("post/sheet.py", "head=12\n");
    let mut session = Session {
        instance_modules: vec!["post".into()],
        experimental_package_globals: true,
        experimental_instance_star_source: Some("post.sheet".into()),
        experimental_instance_star_overlap: true,
        ..Default::default()
    };
    let (mut program, _, _) =
        compile_linked(&mut session, &t.0.join("main.py"), &[], false, None).unwrap();
    validate_linked_exports(&program).unwrap();
    let (leaf, target) = program
        .modules
        .iter()
        .find(|(_, m)| m.name == "post.sheet")
        .unwrap();
    let init = target.init;
    let caps = target.instance_capabilities;
    assert_eq!(caps.stable_star, ryupy_base::StableStarRole::Leaf);
    program.modules[leaf].instance_capabilities.stable_star = Default::default();
    program.functions[init].instance_capabilities.stable_star = Default::default();
    assert!(validate_linked_exports(&program).is_err());
    program.modules[leaf].instance_capabilities = caps;
    program.functions[init].instance_capabilities = caps;
    let (_, owner) = program
        .modules
        .iter()
        .find(|(_, m)| m.name == "post")
        .unwrap();
    assert_eq!(
        owner.instance_capabilities.stable_star,
        ryupy_base::StableStarRole::Owner
    );
    let entry = owner.init;
    let (bb, index) = program.functions[entry]
        .body
        .blocks
        .iter()
        .find_map(|(b, block)| {
            block
                .stmts
                .iter()
                .position(|stmt| {
                    matches!(
                        stmt,
                        Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::InstanceImportStableStar),
                            ..
                        })
                    )
                })
                .map(|i| (b, i))
        })
        .unwrap();
    let original = program.functions[entry].body.blocks[bb].stmts[index].clone();
    for i in 0..4 {
        let mut forged = original.clone();
        let Statement::Eval(Rvalue::Call { callee, args }) = &mut forged else {
            panic!()
        };
        match i {
            0 => *callee = Callee::Runtime(RuntimeFn::InstanceImportStar),
            1 => args[0] = Operand::Const(Constant::Null),
            2 => args[2] = Operand::Const(Constant::Str("post.other".into())),
            _ => args.push(Operand::Const(Constant::Bool(true))),
        }
        program.functions[entry].body.blocks[bb].stmts[index] = forged;
        assert!(validate_linked_exports(&program).is_err());
    }
    program.functions[entry].body.blocks[bb].stmts[index] = original.clone();
    validate_linked_exports(&program).unwrap();
    program.functions[entry].body.blocks[bb]
        .stmts
        .push(original);
    assert!(validate_linked_exports(&program).is_err());
}

#[test]
fn ordered_star_link_proves_every_site_in_cfg_order() {
    use ryupy_mir::validate::validate_linked_exports;
    use ryupy_mir::{
        BasicBlock, Callee, Constant, Operand, RuntimeFn, Rvalue, Statement, Terminator,
    };
    let tree = Tree::new();
    std::fs::create_dir(tree.0.join("book")).unwrap();
    tree.write("main.py", "import book\nprint(book.mark)\n");
    tree.write(
        "book/__init__.py",
        "from .z import *\nfrom .b import *\nfrom .a import *\n",
    );
    for (name, value) in [("z", "1"), ("b", "2"), ("a", "3")] {
        tree.write(&format!("book/{name}.py"), &format!("mark={value}\n"));
    }
    let mut session = Session {
        instance_modules: vec!["book".into()],
        experimental_package_globals: true,
        experimental_instance_star_plan: Some(vec![
            "book.z".into(),
            "book.b".into(),
            "book.a".into(),
        ]),
        ..Default::default()
    };
    let (mut p, _, _) =
        compile_linked(&mut session, &tree.0.join("main.py"), &[], false, None).unwrap();
    validate_linked_exports(&p).unwrap();
    let init = |name: &str| {
        p.modules
            .iter()
            .find(|(_, m)| m.name == name)
            .unwrap()
            .1
            .init
    };
    let owner = init("book");
    let leaf = init("book.z");
    let (bb, positions) = p.functions[owner]
        .body
        .blocks
        .iter()
        .find_map(|(id, b)| {
            let sites: Vec<_> = b
                .stmts
                .iter()
                .enumerate()
                .filter_map(|(i, s)| {
                    matches!(
                        s,
                        Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::InstanceImportOrderedStar),
                            ..
                        })
                    )
                    .then_some(i)
                })
                .collect();
            (sites.len() == 3).then_some((id, sites))
        })
        .unwrap();
    let (first, second, third) = (positions[0], positions[1], positions[2]);
    let original = p.functions[owner].body.blocks[bb].clone();
    for mutation in 0..7 {
        let b = &mut p.functions[owner].body.blocks[bb];
        match mutation {
            0 => b.stmts.swap(first, second),
            1 => b.stmts.insert(second, original.stmts[first].clone()),
            2 => {
                b.stmts.remove(second);
            }
            3 => {
                b.stmts[second] = original.stmts[first].clone();
            }
            _ => {
                let Statement::Eval(Rvalue::Call { callee, args }) = &mut b.stmts[second] else {
                    unreachable!()
                };
                match mutation {
                    4 => args[0] = Operand::Const(Constant::Null),
                    5 => args[2] = Operand::Const(Constant::Str("book.other".into())),
                    _ => *callee = Callee::Runtime(RuntimeFn::InstanceImportStableStar),
                }
            }
        }
        assert!(validate_linked_exports(&p).is_err(), "mutation {mutation}");
        p.functions[owner].body.blocks[bb] = original.clone();
    }
    let moved = p.functions[owner].body.blocks[bb].stmts.remove(second);
    let other = p.functions[leaf].body.entry;
    p.functions[leaf].body.blocks[other].stmts.push(moved);
    assert!(validate_linked_exports(&p).is_err());
    p.functions[leaf].body.blocks[other].stmts.pop().unwrap();
    p.functions[owner].body.blocks[bb] = original.clone();

    // 故意按反序分配两个块：唯一 Goto 顺序仍合法，直接跳到末块或分支绕过必须拒绝。
    let blocks = &mut p.functions[owner].body.blocks;
    let end = blocks.alloc(BasicBlock {
        stmts: original.stmts[third..].to_vec(),
        terminator: original.terminator.clone(),
    });
    let middle = blocks.alloc(BasicBlock {
        stmts: original.stmts[second..third].to_vec(),
        terminator: Terminator::Goto(end),
    });
    blocks[bb].stmts.truncate(second);
    blocks[bb].terminator = Terminator::Goto(middle);
    validate_linked_exports(&p).unwrap();
    p.functions[owner].body.blocks[bb].terminator = Terminator::Goto(end);
    assert!(validate_linked_exports(&p).is_err());
    p.functions[owner].body.blocks[bb].terminator = Terminator::Branch {
        cond: Operand::Const(Constant::Bool(true)),
        then_: middle,
        else_: end,
    };
    assert!(validate_linked_exports(&p).is_err());
}

#[test]
fn published_star_link_rejects_joint_operand_drift_and_missing_authority() {
    check_publication_sites(ryupy_base::PublicationSite::AfterIssuerStar);
    check_publication_sites(ryupy_base::PublicationSite::BeforeIssuerStar);
}

fn check_publication_sites(site: ryupy_base::PublicationSite) {
    use ryupy_base::PublicationSite::{AfterIssuerStar, BeforeIssuerStar};
    use ryupy_mir::validate::validate_linked_exports;
    use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement, Terminator};
    let tree = Tree::new();
    std::fs::create_dir(tree.0.join("atlas")).unwrap();
    tree.write("main.py", "import atlas\nprint(atlas.out)\n");
    tree.write(
        "atlas/__init__.py",
        match site {
            AfterIssuerStar => {
                "from .seed import *\nfrom .seed import _token\nfrom .viewer import *\n"
            }
            BeforeIssuerStar => {
                "from .seed import _token\nfrom .seed import *\nfrom .viewer import *\n"
            }
        },
    );
    tree.write("atlas/seed.py", "_token=[]\n");
    tree.write("atlas/viewer.py", "from . import _token\nout=_token\n");
    let mut session = Session {
        instance_modules: vec!["atlas".into()],
        experimental_package_globals: true,
        experimental_instance_star_plan: Some(vec![
            "atlas.seed".into(),
            "atlas.viewer:_token".into(),
        ]),
        ..Default::default()
    };
    let (mut p, _, _) =
        compile_linked(&mut session, &tree.0.join("main.py"), &[], false, None).unwrap();
    validate_linked_exports(&p).unwrap();
    let edge = p.ordered_parent_read.as_ref().unwrap();
    assert_eq!(edge.key, "_token");
    assert_eq!(edge.site, site);
    let owner = p.modules[edge.owner].init;
    let reader = p.modules[edge.reader].init;
    let issuer = p.modules[edge.issuer].init;
    let locate = |id: ryupy_mir::FnId, which: RuntimeFn| {
        p.functions[id]
            .body
            .blocks
            .iter()
            .find_map(|(bb, b)| {
                b.stmts
                    .iter()
                    .position(|s| {
                        matches!(s, Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(op), ..
            }) if *op == which)
                    })
                    .map(|i| (bb, i))
            })
            .unwrap()
    };
    let (w, wi) = locate(owner, RuntimeFn::InstancePublishOrderedName);
    let (r, ri) = locate(reader, RuntimeFn::InstanceReadOrderedParent);
    let pub_block = p.functions[owner].body.blocks[w].clone();
    let read_block = p.functions[reader].body.blocks[r].clone();
    for mutation in 0..9 {
        // 即使两个站点都改成同一个合法私有键，也不能改变链接前的授权。
        for (id, bb, i) in [(owner, w, wi), (reader, r, ri)] {
            let block = &mut p.functions[id].body.blocks[bb];
            let Statement::Eval(Rvalue::Call { args, callee }) = &mut block.stmts[i] else {
                panic!()
            };
            match mutation {
                0 => args[2] = Operand::Const(Constant::Str("_drift".into())),
                1 if id == reader => args[1] = Operand::Const(Constant::Str("atlas.seed".into())),
                2 if id == owner => args[1] = Operand::Const(Constant::Str("atlas.viewer".into())),
                3 if id == owner => args[0] = Operand::Const(Constant::Null),
                4 if id == reader => {
                    *callee = Callee::Runtime(RuntimeFn::InstancePublishOrderedName)
                }
                5 if id == reader => {
                    block.stmts.remove(i);
                }
                6 if id == owner => block.stmts.push(pub_block.stmts[i].clone()),
                7 if id == reader => block.terminator = Terminator::Goto(r),
                8 if id == owner => {
                    let pos = block
                        .stmts
                        .iter()
                        .position(|s| {
                            matches!(
                                s,
                                Statement::Eval(Rvalue::Call {
                                    callee: Callee::Runtime(RuntimeFn::InstanceImportOrderedStar),
                                    ..
                                })
                            )
                        })
                        .unwrap();
                    block.stmts.swap(pos, i);
                }
                _ => {}
            }
        }
        assert!(
            validate_linked_exports(&p).is_err(),
            "publication mutation {mutation}"
        );
        p.functions[owner].body.blocks[w] = pub_block.clone();
        p.functions[reader].body.blocks[r] = read_block.clone();
    }
    if site == BeforeIssuerStar {
        let state = p.functions[owner].module_state.unwrap();
        let mut refused = Vec::new();
        for key in ["_token", "seed"] {
            let put = Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::InstanceStoreName),
                args: vec![
                    Operand::Local(state),
                    Operand::Const(Constant::Str(key.into())),
                    Operand::Const(Constant::I64(123)),
                ],
            });
            p.functions[owner].body.blocks[w].stmts.insert(wi, put);
            refused.push(validate_linked_exports(&p).is_err());
            p.functions[owner].body.blocks[w].stmts.remove(wi);
        }
        for alias in ["atlas._token", "atlas.seed._token"] {
            p.candidate_modules.push(alias.to_owned());
            refused.push(validate_linked_exports(&p).is_err());
            p.candidate_modules.pop();
        }
        p.optional_sources = Some("{}".into());
        refused.push(validate_linked_exports(&p).is_err());
        p.optional_sources = None;
        assert_eq!(refused, [true; 5], "post-link named effects");
        p.candidate_modules.push("atlas.seed".to_owned());
        assert!(validate_linked_exports(&p).is_err());
        p.candidate_modules.pop();
        validate_linked_exports(&p).unwrap();
    }
    let moved = p.functions[reader].body.blocks[r].stmts.remove(ri);
    let other = p.functions[issuer].body.entry;
    p.functions[issuer].body.blocks[other].stmts.push(moved);
    assert!(validate_linked_exports(&p).is_err());
    p.functions[issuer].body.blocks[other].stmts.pop().unwrap();
    p.functions[reader].body.blocks[r] = read_block;
    validate_linked_exports(&p).unwrap();
    let proof = p.ordered_parent_read.take().unwrap();
    assert!(validate_linked_exports(&p).is_err());
    p.ordered_parent_read = Some(proof);
    p.ordered_parent_read.as_mut().unwrap().site = match site {
        BeforeIssuerStar => AfterIssuerStar,
        AfterIssuerStar => BeforeIssuerStar,
    };
    assert!(validate_linked_exports(&p).is_err());
    p.ordered_parent_read.as_mut().unwrap().site = site;
    validate_linked_exports(&p).unwrap();
    let edge = p.ordered_parent_read.as_mut().unwrap();
    edge.reader = edge.issuer;
    assert!(validate_linked_exports(&p).is_err());
}
