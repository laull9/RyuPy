//! 仅在实际选入的普通源码文件之间组合星号计划；环、缺失来源或不确定形状不授予导出资格。
use crate::modules::SourceModule;
use ryupy_hir::legacy_star::{Leaves, edges, plan, plan_composed};
use std::collections::{BTreeMap, BTreeSet};

pub(super) fn leaves<'a>(sources: impl Iterator<Item = &'a SourceModule>) -> Leaves {
    let mut leaves = Leaves::new();
    let mut ready = Vec::new();
    let mut waiting = BTreeMap::new();
    let mut users: BTreeMap<String, Vec<&str>> = BTreeMap::new();
    for src in sources {
        if let Some(proof) = plan(&src.parsed) {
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
