//! 仅在实际选入的普通源码文件之间组合星号计划；环、缺失来源或不确定形状不授予导出资格。
use crate::modules::SourceModule;
use ryupy_hir::legacy_star::{Leaves, edges, plan, plan_composed};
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

pub(super) fn leaves<'a>(sources: impl Iterator<Item = &'a SourceModule>) -> Leaves {
    let mut leaves = Leaves::new();
    let mut ready = Vec::new();
    let mut waiting = BTreeMap::new();
    let mut users: BTreeMap<String, Vec<&str>> = BTreeMap::new();
    for src in sources {
        if let Some(proof) = plan(&src.parsed)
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
}
