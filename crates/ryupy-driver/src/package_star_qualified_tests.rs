use super::*;
fn built() -> ryupy_mir::LinkedProgram {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/native_star_qualified_functions/entry.py")
        .canonicalize()
        .unwrap();
    let mut sess = Session {
        experimental_qualified_origins: Some("umber".into()),
        ..Default::default()
    };
    crate::compile_linked(&mut sess, &path, &[], false, None)
        .unwrap()
        .0
}
#[test]
fn self_fromlists_need_the_real_direct_node_and_same_owner() {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/native_star_self_children/entry.py")
        .canonicalize()
        .unwrap();
    for damage in ["node", "candidate", "path", "owner", "tag"] {
        let mut s = Session {
            experimental_qualified_origins: Some("shipyard".into()),
            ..Default::default()
        };
        let (mut p, _, _) = crate::compile_linked(&mut s, &path, &[], false, None).unwrap();
        let a = p
            .modules
            .iter()
            .find(|(_, m)| m.name == "shipyard.dock")
            .unwrap()
            .0;
        let g = p.package_star_dag.as_mut().unwrap();
        let root = g.root;
        assert_eq!(
            g.mixed
                .as_ref()
                .unwrap()
                .iter()
                .find(|(id, _)| *id == root)
                .unwrap()
                .1[0]
                .names()
                .len(),
            3
        );
        match damage {
            "node" => g.nodes.retain(|(id, _, _)| *id != a),
            "candidate" => p.candidate_modules.push("shipyard.dock".into()),
            "path" => {
                p.modules[a].location =
                    ryupy_mir::ModuleLocation::SourceAbsolute("/wrong/dock.py".into())
            }
            "owner" => g.nodes.iter_mut().find(|(id, _, _)| *id == root).unwrap().1[0] = a,
            _ => {
                let tags = &mut g
                    .mixed
                    .as_mut()
                    .unwrap()
                    .iter_mut()
                    .find(|(id, _)| *id == root)
                    .unwrap()
                    .1;
                tags[0] = MixedFrom::Named(tags[0].names().to_vec());
            }
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{damage}"
        );
    }
}
#[test]
fn active_parent_fromlists_need_separate_owner_direct_child_and_new_mode() {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/native_star_parent_children/entry.py")
        .canonicalize()
        .unwrap();
    for damage in ["old_mode", "child", "candidate", "path", "owner"] {
        let mut s = Session {
            experimental_origin_parents: Some("plaza".into()),
            ..Default::default()
        };
        let (mut p, _, _) = crate::compile_linked(&mut s, &path, &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let child = p
            .modules
            .iter()
            .find(|(_, m)| m.name == "plaza.first")
            .unwrap()
            .0;
        let reader = p
            .modules
            .iter()
            .find(|(_, m)| m.name == "plaza.hall.reader")
            .unwrap()
            .0;
        let g = p.package_star_dag.as_mut().unwrap();
        match damage {
            "old_mode" => g.ancestor_search = false,
            "child" => g.nodes.retain(|(id, _, _)| *id != child),
            "candidate" => p.candidate_modules.push("plaza.first".into()),
            "path" => {
                p.modules[child].location =
                    ryupy_mir::ModuleLocation::SourceAbsolute("/other/first.py".into())
            }
            _ => {
                g.nodes
                    .iter_mut()
                    .find(|(id, _, _)| *id == reader)
                    .unwrap()
                    .1[0] = reader
            }
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{damage}"
        );
    }
}
#[test]
fn registry_requires_distinct_complete_project_root_and_native_request() {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/native_star_registry_package/entry.py")
        .canonicalize()
        .unwrap();
    for edit in ["root", "mode", "shadow", "candidate", "order", "third"] {
        let mut s = Session {
            experimental_origin_registry: Some("atlas".into()),
            ..Default::default()
        };
        let (mut p, _, _) = crate::compile_linked(&mut s, &path, &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let g = p.package_star_dag.as_mut().unwrap();
        let occ = g.registry_occupancy.as_mut().unwrap();
        assert!(occ.iter().any(|v| v == "atlas"));
        match edit {
            "root" => occ.retain(|v| v != "atlas"),
            "mode" => g.registry_occupancy = None,
            "shadow" => {
                occ.push("urllib".into());
                occ.sort();
            }
            "candidate" => p.candidate_modules.push("collections.hidden".into()),
            "order" => {
                let v = occ[0].clone();
                occ.insert(0, v);
            }
            _ => *g.native_sites.values_mut().next().unwrap() = "foo.bar.baz".into(),
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{edit}"
        );
    }
}
#[test]
fn structural_ancestors_are_real_normal_packages_not_endpoint_members() {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/native_star_lineage_chain/entry.py")
        .canonicalize()
        .unwrap();
    for damage in ["order", "erase", "child", "cap", "file", "role"] {
        let mut sess = Session {
            experimental_origin_lineage: Some("harbor.basin.market".into()),
            ..Default::default()
        };
        let (mut p, _, _) = crate::compile_linked(&mut sess, &path, &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let dag = p.package_star_dag.as_mut().unwrap();
        let parent = dag.structural_ancestors[1];
        assert_eq!(
            dag.structural_ancestors
                .iter()
                .map(|i| p.modules[*i].name.as_str())
                .collect::<Vec<_>>(),
            ["harbor", "harbor.basin"]
        );
        assert!(
            dag.structural_ancestors
                .iter()
                .all(|i| dag.nodes.iter().all(|(node, _, _)| node != i))
        );
        match damage {
            "order" => dag.structural_ancestors.swap(0, 1),
            "erase" => {
                dag.structural_ancestors.remove(1);
            }
            "child" => dag.structural_ancestors[1] = dag.root,
            "cap" => p.modules[parent].instance_capabilities.package_globals = false,
            "file" => {
                p.modules[parent].location = ryupy_mir::ModuleLocation::SourceAbsolute(
                    "/fake/harbor/basin/__init__.py".into(),
                )
            }
            "role" => {
                p.modules[parent].instance_capabilities.stable_star = Role::QualifiedOrigin(0)
            }
            _ => unreachable!(),
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{damage}"
        );
    }
}
#[test]
fn native_sites_are_not_source_ids_or_authority_for_other_names() {
    for damage in ["key", "ordinal", "source", "erase", "inject", "mode"] {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/native_star_interface_cold/entry.py")
            .canonicalize()
            .unwrap();
        let mut sess = Session {
            experimental_origin_native_names: Some("works".into()),
            ..Default::default()
        };
        let (mut p, _, _) = crate::compile_linked(&mut sess, &path, &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let dag = p.package_star_dag.as_mut().unwrap();
        let root = dag.root;
        let child = dag.nodes.iter().find(|(i, _, _)| *i != root).unwrap().0;
        assert_eq!(dag.native_sites.len(), 1);
        assert_eq!(dag.native_sites[&(root, 0)], "operator");
        assert_eq!(
            dag.nodes
                .iter()
                .find(|(i, _, _)| *i == root)
                .unwrap()
                .1
                .as_slice(),
            &[child]
        );
        match damage {
            "key" => {
                dag.mixed
                    .as_mut()
                    .unwrap()
                    .iter_mut()
                    .find(|(i, _)| *i == root)
                    .unwrap()
                    .1[0] = MixedFrom::Named(vec![("other".into(), "merge".into())]);
            }
            "ordinal" => {
                dag.native_sites.insert((root, 2), "operator".into());
            }
            "source" => {
                dag.native_sites.insert((root, 0), "works".into());
            }
            "erase" => dag.native_sites.clear(),
            "inject" => {
                dag.native_sites.insert((child, 0), "operator".into());
            }
            "mode" => dag.qualified = false,
            _ => unreachable!(),
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{damage}"
        );
    }
}
#[test]
fn link_checks_the_actual_registered_paths_functions_and_recipes() {
    use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
    for change in [
        "old_abi",
        "location",
        "cross_function",
        "context",
        "effect",
        "site",
    ] {
        let mut p = built();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let (id, init) = p
            .modules
            .iter()
            .find(|(_, m)| m.name == "umber.layers.deep.producer")
            .map(|(i, m)| (i, m.init))
            .unwrap();
        match change {
            "old_abi" => p.package_star_dag.as_mut().unwrap().qualified = false,
            "location" => {
                p.modules[id].location =
                    ryupy_mir::ModuleLocation::SourceAbsolute("/other/producer.py".into())
            }
            "cross_function" => {
                let root = p.package_star_dag.as_ref().unwrap().root;
                let marker =
                    ryupy_mir::source_provenance::for_function(&p.globals, p.modules[root].init)
                        .unwrap();
                // 故意换另一模块的真函数（同样捕获实例），不能靠排除模块入口冒充所有者证明。
                let root_fn = p
                    .functions
                    .iter()
                    .find(|(i, f)| {
                        f.module_state_source
                            == Some(ryupy_mir::InstanceStateSource::FunctionParameter)
                            && ryupy_mir::source_provenance::for_function(&p.globals, *i)
                                == Some(marker)
                    })
                    .map(|(i, _)| i)
                    .unwrap();
                let mut found = false;
                for (_, b) in p.functions[init].body.blocks.iter_mut() {
                    for st in &mut b.stmts {
                        if let Statement::Assign {
                            value: Rvalue::MakeFunction { func, .. },
                            ..
                        } = st
                        {
                            *func = root_fn;
                            found = true;
                        }
                    }
                }
                assert!(found);
            }
            "site" => {
                let root = p.package_star_dag.as_ref().unwrap().root;
                let init = p.modules[root].init;
                let mut found = false;
                for (_, b) in p.functions[init].body.blocks.iter_mut() {
                    for st in &mut b.stmts {
                        if let Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::InstanceImportMixedSite),
                            args,
                        }) = st
                        {
                            args[2] = Operand::Const(Constant::Str("wrong".into()));
                            found = true;
                        }
                    }
                }
                assert!(found);
            }
            _ => {
                let f = &mut p.functions[init];
                let b = &mut f.body.blocks[f.body.entry];
                if change == "effect" {
                    b.stmts.push(Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::InstanceImportName),
                        args: vec![],
                    }));
                } else {
                    b.stmts.push(Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::InstanceStoreName),
                        args: vec![
                            Operand::Const(Constant::Null),
                            Operand::Const(Constant::Str("bad".into())),
                            Operand::Const(Constant::I64(1)),
                        ],
                    }));
                }
            }
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{change}"
        );
    }
}

#[test]
fn forwarded_values_need_exact_owner_opcode_rhs_and_target_order() {
    use ryupy_mir::{Callee, RuntimeFn, Rvalue, Statement};
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/native_origin_value_chain/entry.py")
        .canonicalize()
        .unwrap();
    for damage in ["mode", "old_owner", "call", "order", "two_reads"] {
        let mut s = Session {
            experimental_origin_values: Some("larch".into()),
            ..Default::default()
        };
        let (mut p, _, _) = crate::compile_linked(&mut s, &path, &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let g = p.package_star_dag.as_mut().unwrap();
        let (_, tags) = g
            .mixed
            .as_mut()
            .unwrap()
            .iter_mut()
            .find(|(owner, _)| *owner == g.root)
            .unwrap();
        assert!(matches!(&tags[1],MixedFrom::Copy(keys) if keys.len()==2 && keys[0].0==keys[1].0));
        match damage {
            "mode" => g.value_flow = false,
            "old_owner" => g.ancestor_search = false,
            "call" => {
                let init = p.modules[g.root].init;
                let mut count = 0;
                for (_, b) in p.functions[init].body.blocks.iter_mut() {
                    for stmt in &mut b.stmts {
                        if let Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(op),
                            ..
                        }) = stmt
                            && *op == RuntimeFn::InstancePublishQualifiedValue
                        {
                            *op = RuntimeFn::InstanceImportMixedSite;
                            count += 1;
                        }
                    }
                }
                assert_eq!(count, 3);
            }
            _ => {
                let MixedFrom::Copy(keys) = &mut tags[1] else {
                    panic!()
                };
                if damage == "order" {
                    keys.swap(0, 1)
                } else {
                    keys[1].0 = "different".into();
                }
            }
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{damage}"
        );
    }
}

#[test]
fn nested_registry_needs_real_request_exact_root_and_independent_tree_mode() {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/native_registry_lineage_tree/entry.py")
        .canonicalize()
        .unwrap();
    for change in ["old", "occupancy", "key", "owner"] {
        let mut s = Session {
            experimental_origin_registry_tree: Some("boreal".into()),
            ..Default::default()
        };
        let (mut p, _, _) = crate::compile_linked(&mut s, &path, &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let g = p.package_star_dag.as_mut().unwrap();
        let (at, _) = g
            .native_sites
            .iter()
            .find(|(_, n)| n.as_str() == "xml.etree.ElementTree")
            .unwrap();
        let at = *at;
        match change {
            "old" => g.registry_tree = false,
            "occupancy" => g
                .registry_occupancy
                .as_mut()
                .unwrap()
                .push("xml".to_owned()),
            "key" => {
                let keys = &mut g
                    .mixed
                    .as_mut()
                    .unwrap()
                    .iter_mut()
                    .find(|(id, _)| *id == at.0)
                    .unwrap()
                    .1[at.1];
                *keys = MixedFrom::Named(vec![("not_the_actual_source_key".into(), "make".into())]);
            }
            _ => {
                *g.native_sites.get_mut(&at).unwrap() = "xml.etree.false_owner".into();
            }
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{change}"
        );
    }
}

#[test]
fn named_package_sites_require_actual_resolved_owner_and_exact_recipe() {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/native_resolved_fromlist_graph/entry.py")
        .canonicalize()
        .unwrap();
    for change in ["gate", "source", "kind", "syntax", "receipt"] {
        let mut s = Session {
            experimental_origin_package_fromlist: Some("oriole".into()),
            ..Default::default()
        };
        let (mut p, _, _) = crate::compile_linked(&mut s, &path, &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let g = p.package_star_dag.as_mut().unwrap();
        let root = g.root;
        let target = p
            .modules
            .iter()
            .find(|(_, m)| m.name == "oriole.nest")
            .unwrap()
            .0;
        match change {
            "gate" => g.package_fromlist = false,
            "source" => g.nodes.iter_mut().find(|n| n.0 == root).unwrap().1[1] = target,
            "kind" => p.modules[target].is_package = false,
            _ => {
                let tags = &mut g
                    .mixed
                    .as_mut()
                    .unwrap()
                    .iter_mut()
                    .find(|n| n.0 == root)
                    .unwrap()
                    .1;
                let mut names = tags[1].names().to_vec();
                if change == "syntax" {
                    tags[1] = MixedFrom::Parent(names)
                } else {
                    names[0].1 = "wrong".into();
                    tags[1] = MixedFrom::Named(names);
                }
            }
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{change}"
        );
    }
}

#[test]
fn module_object_sites_keep_ordinary_op_owner_component_and_alias_ordinal() {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/native_module_object_graph/entry.py")
        .canonicalize()
        .unwrap();
    for change in ["flag", "source", "raw", "binding", "order"] {
        let mut s = Session {
            experimental_origin_module_values: Some("saffron".into()),
            ..Default::default()
        };
        let (mut p, _, _) = crate::compile_linked(&mut s, &path, &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let g = p.package_star_dag.as_mut().unwrap();
        let owner = p
            .modules
            .iter()
            .find(|(_, m)| m.name == "saffron.reader")
            .unwrap()
            .0;
        let wrong = p
            .modules
            .iter()
            .find(|(_, m)| m.name == "saffron.seed")
            .unwrap()
            .0;
        let rows = &mut g
            .mixed
            .as_mut()
            .unwrap()
            .iter_mut()
            .find(|n| n.0 == owner)
            .unwrap()
            .1;
        match change {
            "flag" => g.module_values = false,
            "source" => g.nodes.iter_mut().find(|n| n.0 == owner).unwrap().1[2] = wrong,
            "order" => rows.swap(2, 3),
            "binding" => {
                let MixedFrom::Module { binding, .. } = &mut rows[2] else {
                    panic!("ordinary import")
                };
                binding[0].1 = "changed".into();
            }
            _ => rows[2] = MixedFrom::Named(rows[2].names().to_vec()),
        }
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p).is_err(),
            "{change}"
        );
    }
}
