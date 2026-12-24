//! 仅在实际选入的普通源码文件之间组合星号计划；环、缺失来源或不确定形状不授予导出资格。
use crate::modules::SourceModule;
use ryupy_hir::legacy_star::{
    Leaves, edges, plan, plan_annotated, plan_composed, plan_exception, plan_qualified_exception,
};
use std::collections::{BTreeMap, BTreeSet};

// 新控制流来源必须是实际硬源码解析出的唯一物理普通文件；不借候选或别名签发。
fn flow_source(src: &SourceModule) -> bool {
    use std::path::Path;
    let tail = format!("{}.py", src.name.replace('.', "/"));
    if !cfg!(target_os = "linux")
        || !src.hard
        || src.candidate
        || src.catalog.is_some()
        || src.resource_discovery.is_some()
        || !src.parse_diagnostics.is_empty()
        || src.logical_source != format!("modules/{tail}")
        || !src.resolved_source_path.ends_with(Path::new(&tail))
        || src.resolved_source_path.canonicalize().ok().as_ref() != Some(&src.resolved_source_path)
    {
        return false;
    }
    #[cfg(target_os = "linux")]
    {
        use std::os::unix::fs::MetadataExt;
        std::fs::symlink_metadata(&src.resolved_source_path)
            .is_ok_and(|m| m.is_file() && m.nlink() == 1)
    }
    #[cfg(not(target_os = "linux"))]
    false
}

pub(super) fn leaves<'a>(
    sess: &crate::Session,
    sources: impl Iterator<Item = &'a SourceModule>,
    qualified: &dyn Fn(&SourceModule) -> bool,
) -> Leaves {
    let mut leaves = Leaves::new();
    let mut ready = Vec::new();
    let mut waiting = BTreeMap::new();
    let mut users: BTreeMap<String, Vec<&str>> = BTreeMap::new();
    let mut known_sources = BTreeMap::new();
    for src in sources {
        known_sources.insert(src.name.as_str(), src);
        if let Some(proof) = plan(&src.parsed)
            .or_else(|| {
                // 有依赖的源仍须等待依赖实际证明；独立源不借名字列表制造权限。
                if edges(&src.parsed, &src.package).next().is_some() {
                    return None;
                }
                let own = crate::ordinary_annotations::source_role(sess, src);
                if own {
                    plan_annotated(&src.parsed, &src.package, &leaves, own)
                } else {
                    None
                }
            })
            .or_else(|| {
                if edges(&src.parsed, &src.package).next().is_some()
                    || !crate::ordinary_source::eligible(sess, src)
                {
                    return None;
                }
                if src.package.is_empty() {
                    plan_exception(&src.parsed, &src.package, &leaves)
                } else {
                    let proof = plan_qualified_exception(&src.parsed, &src.package)?;
                    qualified(src).then_some(proof)
                }
            })
            && (!proof.requires_flow() || flow_source(src))
        {
            leaves.insert(src.name.clone(), proof);
            ready.push(src.name.as_str());
            continue;
        }
        // 每个实际来源只解锁一次，重复语句的覆盖顺序另由 HIR 按源码重放。
        let deps: BTreeSet<_> = edges(&src.parsed, &src.package).map(|(_, n)| n).collect();
        if !deps.is_empty() {
            waiting.insert(src.name.as_str(), (src, deps.len()));
            for dep in deps {
                users.entry(dep).or_default().push(src.name.as_str());
            }
        }
    }
    while let Some(name) = ready.pop() {
        for user in users.remove(name).unwrap_or_default() {
            let Some((src, remaining)) = waiting.get_mut(user) else {
                continue;
            };
            *remaining -= 1;
            if *remaining == 0
                && let Some(proof) = plan_composed(&src.parsed, &src.package, &leaves)
                    .or_else(|| {
                        if !crate::module_environments::default_direct_allowed(sess) {
                            return None;
                        }
                        let own = crate::ordinary_annotations::source_role(sess, src);
                        if !own
                            && !edges(&src.parsed, &src.package).any(|(_, dependency)| {
                                leaves
                                    .get(&dependency)
                                    .is_some_and(|p| p.requires_annotation_flow())
                            })
                        {
                            return None;
                        }
                        plan_annotated(&src.parsed, &src.package, &leaves, own)
                    })
                    .or_else(|| {
                        if !src.package.is_empty() || !crate::ordinary_source::eligible(sess, src) {
                            return None;
                        }
                        let proof = plan_exception(&src.parsed, &src.package, &leaves)?;
                        // 仅新增证明成功才核物理依赖，旧静态图不增加磁盘查找。
                        edges(&src.parsed, &src.package)
                            .all(|(_, dependency)| {
                                known_sources.get(dependency.as_str()).is_some_and(|dep| {
                                    dep.package.is_empty()
                                        && crate::ordinary_source::eligible(sess, dep)
                                        && flow_source(dep)
                                })
                            })
                            .then_some(proof)
                    })
                && (!proof.requires_flow() || flow_source(src))
            {
                leaves.insert(user.to_owned(), proof);
                ready.push(user);
            }
        }
    }
    leaves
}

#[cfg(test)]
mod tests {
    use crate::{ModuleEnvironmentPolicy, Session, module_environments};
    use std::fs;

    #[cfg(target_os = "linux")]
    #[test]
    fn actual_exception_publication_uses_only_old_flow_and_plain_certified_owners() {
        use ryupy_mir::{Callee, RuntimeFn, Rvalue, Statement};
        let root = crate::test_temp::Root::new("exception-publication");
        fs::write(
            root.join("entry.py"),
            "from relay import *\nprint(alpha,base,end)\n",
        )
        .unwrap();
        fs::write(root.join("first.py"), "base=1\n").unwrap();
        fs::write(root.join("second.py"), "end=3\n").unwrap();
        fs::write(root.join("relay.py"),"from first import *\ntry:\n alpha=1\nexcept ValueError:\n alpha=2\nfrom second import *\n").unwrap();
        let entry = root.join("entry.py");
        let prove = || {
            let mut sess = Session::default();
            crate::compile_linked_locations(&mut sess, &entry, &[], true, None, false)
        };
        let (program, _, _) = prove().unwrap();
        let mut counts = [0; 3];
        for (_, f) in program.functions.iter() {
            for (_, b) in f.body.blocks.iter() {
                for stmt in &b.stmts {
                    match stmt {
                        Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::OpenFlowStar),
                            ..
                        }) => counts[0] += 1,
                        Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::ImportFlowStar),
                            ..
                        }) => counts[1] += 1,
                        Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::ImportStar),
                            ..
                        }) => counts[2] += 1,
                        _ => {}
                    }
                }
            }
        }
        assert_eq!(counts, [1, 1, 2]);
        fs::hard_link(root.join("relay.py"), root.join("alias.py")).unwrap();
        assert!(prove().is_err());
        fs::remove_file(root.join("alias.py")).unwrap();
        fs::hard_link(root.join("first.py"), root.join("alias.py")).unwrap();
        assert!(prove().is_err());
        fs::remove_file(root.join("alias.py")).unwrap();
        // 新来源不能递归晋升为另一普通导出源，也不能借顶层包接收资格。
        fs::write(
            root.join("middle.py"),
            "from relay import *\ntry:\n item=1\nexcept ValueError:\n item=2\n",
        )
        .unwrap();
        fs::write(&entry, "from middle import *\n").unwrap();
        assert!(prove().is_err());
        fs::create_dir(root.join("pkg")).unwrap();
        fs::write(root.join("pkg/__init__.py"), "from relay import *\n").unwrap();
        fs::write(&entry, "import pkg\n").unwrap();
        assert!(prove().is_err());
    }

    // 实际普通异常来源只签发动态星号顺序，不给静态类消费者或冲突别名授予新权限。
    #[cfg(target_os = "linux")]
    #[test]
    fn actual_exception_publication_keeps_static_consumers_and_alias_conflicts_closed() {
        let root = crate::test_temp::Root::new("exception-publication-consumer-guards");
        let entry = root.join("entry.py");
        let prove = || {
            let mut sess = Session::default();
            crate::compile_linked_locations(&mut sess, &entry, &[], true, None, false)
        };
        fs::write(
            root.join("origin.py"),
            "class First: pass\nclass Second: pass\n",
        )
        .unwrap();
        fs::write(
            root.join("leaf.py"),
            "from origin import First as _First,Second as _Second\ntry:\n Base=_First\nexcept ValueError:\n Base=_Second\n",
        )
        .unwrap();
        fs::write(
            &entry,
            "from leaf import *\nclass Derived(Base): pass\nprint(Derived.__bases__[0] is Base)\n",
        )
        .unwrap();
        assert!(prove().is_err());
        fs::write(root.join("other.py"), "choice=1\n").unwrap();
        fs::write(
            root.join("leaf.py"),
            "try:\n choice=2\nexcept ValueError:\n choice=3\n",
        )
        .unwrap();
        fs::write(
            &entry,
            "from other import choice\nfrom leaf import *\nprint(choice)\n",
        )
        .unwrap();
        assert!(prove().is_err());
    }

    #[test]
    fn chains_require_every_source_and_do_not_guess_cycles() {
        let root = crate::test_temp::Root::new("star-chain");
        let files = [
            ("main.py", "from box.outer import *"),
            ("box/__init__.py", ""),
            ("box/outer.py", "from .middle import *\nfrom .leaf import *"),
            ("box/middle.py", "from .leaf import *\nfrom .leaf import *"),
            ("box/leaf.py", "item = 1"),
        ];
        fs::create_dir(root.join("box")).unwrap();
        for (file, contents) in files {
            fs::write(root.join(file), contents).unwrap();
        }
        let proves = || {
            let mut sess = Session {
                module_environment_policy: ModuleEnvironmentPolicy::CatalogOnly,
                ..Default::default()
            };
            let (sources, _) =
                crate::modules::load_program(&mut sess, &root.join("main.py"), &[]).unwrap();
            let selected: Vec<_> = sources
                .iter()
                .map(|src| module_environments::plan(&sess, src, false))
                .collect();
            super::super::plans(&sess, &sources, &selected, &Default::default())
                .for_module("__main__")
                .contains_key("box.outer")
        };
        assert!(proves());
        for body in [
            "from .outer import *",
            "from .missing import *",
            "if True: x=1",
        ] {
            fs::write(root.join("box/leaf.py"), body).unwrap();
            assert!(!proves(), "{body}");
        }
    }
    #[cfg(target_os = "linux")]
    #[test]
    fn annotation_sources_require_actual_ordinary_role_and_new_dependency_proof() {
        let root = crate::test_temp::Root::new("annotation-star-mode");
        std::fs::write(root.join("main.py"), "from relay import *\n").unwrap();
        std::fs::write(
            root.join("relay.py"),
            "from origin import *\nspare:int\nlast=2\n",
        )
        .unwrap();
        std::fs::write(root.join("origin.py"), "item:int=1\nabsent:int\n").unwrap();
        let plans_for = |policy| {
            let mut sess = Session {
                module_environment_policy: policy,
                ..Default::default()
            };
            let (sources, _) =
                crate::modules::load_program(&mut sess, &root.join("main.py"), &[]).unwrap();
            let selected: Vec<_> = sources
                .iter()
                .map(|src| module_environments::plan(&sess, src, false))
                .collect();
            super::super::plans(&sess, &sources, &selected, &Default::default())
                .for_module("__main__")
                .clone()
        };
        let plans = plans_for(ModuleEnvironmentPolicy::CatalogOnly);
        assert!(
            plans["origin"].requires_annotation_flow() && plans["relay"].requires_annotation_flow()
        );
        assert!(!plans_for(ModuleEnvironmentPolicy::ExplicitOnly).contains_key("origin"));
        std::fs::rename(root.join("origin.py"), root.join("real.py")).unwrap();
        std::os::unix::fs::symlink(root.join("real.py"), root.join("origin.py")).unwrap();
        let plans = plans_for(ModuleEnvironmentPolicy::CatalogOnly);
        assert!(!plans.contains_key("origin") && !plans.contains_key("relay"));
        std::fs::remove_file(root.join("origin.py")).unwrap();
        std::fs::write(root.join("origin.py"), "item:int=1\n").unwrap();
        let plans = plans_for(ModuleEnvironmentPolicy::CatalogOnly);
        assert!(!plans["origin"].requires_flow());
        assert!(plans["relay"].requires_annotation_flow());
    }
}
