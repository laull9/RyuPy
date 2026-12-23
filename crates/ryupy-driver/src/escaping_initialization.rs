//! 只迁移已认证的文件执行：文件必须把具体函数/自身发布到本图的另一普通模块后仍可能失败。
use crate::{
    Session, default_package_globals, module_environments,
    modules::{self, SourceKind, SourceModule},
};
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

pub(super) fn genuine(source: &SourceModule, roots: &[PathBuf]) -> bool {
    if source.kind != SourceKind::ModuleFile
        || source.name.contains('.')
        || !source.hard
        || source.candidate
        || source.catalog.is_some()
        || source.resource_discovery.is_some()
        || !source.parse_diagnostics.is_empty()
    {
        return false;
    }
    let leaf = format!("{}.py", source.name);
    let Some((path, SourceKind::ModuleFile)) = modules::resolve_in(roots, &source.name) else {
        return false;
    };
    let Ok(path) = std::path::absolute(path) else {
        return false;
    };
    let Ok(real) = path.canonicalize() else {
        return false;
    };
    if path != real
        || source.resolved_source_path != real
        || !real.ends_with(Path::new(&leaf))
        || source.logical_source != format!("modules/{leaf}")
    {
        return false;
    }
    #[cfg(target_os = "linux")]
    {
        use std::os::unix::fs::MetadataExt;
        std::fs::symlink_metadata(real).is_ok_and(|m| m.is_file() && m.nlink() == 1)
    }
    #[cfg(not(target_os = "linux"))]
    false
}
pub(super) fn select(
    session: &Session,
    sources: &[SourceModule],
    roots: &[PathBuf],
) -> BTreeSet<usize> {
    if !cfg!(target_os = "linux") || !module_environments::default_direct_allowed(session) {
        return BTreeSet::new();
    }
    let mut chosen = BTreeSet::new();
    let mut stars = None;
    for (index, src) in sources.iter().enumerate() {
        if src.kind != SourceKind::ModuleFile
            || !src.hard
            || src.candidate
            || src.catalog.is_some()
            || src.name.contains('.')
            || !src.parse_diagnostics.is_empty()
        {
            continue;
        }
        let sinks = ryupy_hir::published_before_raise(&src.parsed, &src.name);
        if !sinks.is_empty()
            && genuine(src, roots)
            && !stars
                .get_or_insert_with(|| default_package_globals::protected(sources))
                .contains(&src.name)
            && sinks
                .iter()
                .any(|n| sources.iter().any(|s| s.name == *n && genuine(s, roots)))
        {
            chosen.insert(index);
        }
    }
    chosen
}

// 两端都要有实体文件；只迁移抛错的源，不迁移旁观者、其他循环成员、星号端点或包。
pub(super) fn select_cycles(
    session: &Session,
    sources: &[SourceModule],
    roots: &[PathBuf],
) -> BTreeSet<usize> {
    let mut selected = BTreeSet::new();
    if !cfg!(target_os = "linux") || !module_environments::default_direct_allowed(session) {
        return selected;
    }
    let mut stars = None;
    for (index, origin) in sources.iter().enumerate() {
        if origin.kind != SourceKind::ModuleFile
            || !origin.hard
            || origin.candidate
            || origin.catalog.is_some()
            || origin.name.contains('.')
            || !origin.parse_diagnostics.is_empty()
        {
            continue;
        }
        let peers = ryupy_hir::imports_before_raise(&origin.parsed);
        if peers.is_empty()
            || !genuine(origin, roots)
            || stars
                .get_or_insert_with(|| default_package_globals::protected(sources))
                .contains(&origin.name)
        {
            continue;
        }
        let paired = peers.iter().any(|(name, defs)| {
            name != &origin.name
                && sources.iter().any(|peer| {
                    peer.name == *name
                        && genuine(peer, roots)
                        && ryupy_hir::retains_active_origin(&peer.parsed, &origin.name, defs)
                })
        });
        if paired
            && ryupy_hir::validate_instance_aot_direct_globals(&origin.parsed, false).is_empty()
        {
            selected.insert(index);
        }
    }
    selected
}

// 发行默认与显式指定的普通动态试验是不同合同，后者自行签发来源与执行原因。
fn default_reentry(session: &Session) -> bool {
    cfg!(target_os = "linux")
        && session.module_environment_policy
            == module_environments::ModuleEnvironmentPolicy::CatalogOnly
        && module_environments::default_direct_allowed(session)
}

// 只在当前解析器认证的真实顶层普通文件之间传播。已知重试沿透明边；不透明/分支边只给冷失败保护。
// 每个源至多扩展一次，环不依赖最大深度；函数体中未执行的 import 不当作初始化边。
fn execution_targets(
    sources: &[SourceModule],
    roots: &[PathBuf],
    initial: BTreeSet<String>,
    transparent_only: bool,
) -> BTreeSet<String> {
    if initial.is_empty() {
        return initial;
    }
    let protected = default_package_globals::protected(sources);
    let by_name: std::collections::BTreeMap<_, _> =
        sources.iter().map(|s| (s.name.as_str(), s)).collect();
    let mut queue = initial.iter().cloned().collect::<Vec<_>>();
    let mut seen = BTreeSet::new();
    let mut result = BTreeSet::new();
    while let Some(name) = queue.pop() {
        if !seen.insert(name.clone()) {
            continue;
        }
        let Some(&s) = by_name.get(name.as_str()) else {
            continue;
        };
        if !genuine(s, roots) {
            continue;
        }
        if protected.contains(&name) {
            // 既有明确根的冷保护不撤销，但不能穿过星号端点推导新的所有权。
            if !transparent_only && initial.contains(&name) {
                result.insert(name);
            }
            continue;
        }
        if initial.contains(&name) || !ryupy_hir::declarations_only(&s.parsed) {
            result.insert(name);
        }
        if transparent_only {
            if let Some(t) = ryupy_hir::transparent_import_target(&s.parsed) {
                queue.push(t.to_owned());
            }
        } else {
            queue.extend(
                ryupy_hir::imports::collect_imports(&s.parsed.module.body, &s.package)
                    .into_iter()
                    .map(|r| r.module)
                    .filter(|n| !n.contains('.')),
            );
        }
    }
    result
}
// 捕获点和第二次请求来自真实消费者；不按目标的 raise、函数名或循环路径长度选路。
pub(super) fn recoverable(
    session: &Session,
    sources: &[SourceModule],
    roots: &[PathBuf],
) -> BTreeSet<usize> {
    if !default_reentry(session) {
        return BTreeSet::new();
    }
    let requested: BTreeSet<_> = sources
        .iter()
        .filter(|s| {
            s.hard
                && !s.candidate
                && s.catalog.is_none()
                && s.parse_diagnostics.is_empty()
                && s.text.contains("try")
        })
        .flat_map(|s| ryupy_hir::recoverable_imports(&s.parsed))
        .collect();
    let requested = execution_targets(sources, roots, requested, true);
    sources
        .iter()
        .enumerate()
        .filter_map(|(i, s)| {
            (requested.contains(&s.name)
                && ryupy_hir::validate_instance_aot_direct_globals(&s.parsed, false).is_empty())
            .then_some(i)
        })
        .collect()
}
// 完整实际源码身份与最终 Legacy 单元同时成立；旧 ABI、包、入口、provider、候选均不授予。
pub(super) fn bind_reentry_guard(
    session: &Session,
    sources: &[SourceModule],
    roots: &[PathBuf],
    callable_units: &BTreeSet<String>,
    linked: &mut ryupy_mir::LinkedProgram,
) {
    if !default_reentry(session) {
        return;
    }
    let targets: BTreeSet<_> = sources
        .iter()
        .filter(|s| {
            s.hard
                && !s.candidate
                && s.catalog.is_none()
                && s.parse_diagnostics.is_empty()
                && (s.text.contains("try") || s.text.contains("def"))
        })
        .flat_map(|s| ryupy_hir::potential_reentry(&s.parsed))
        .collect();
    let targets = execution_targets(sources, roots, targets, false);
    for (_, m) in linked.modules.iter_mut() {
        if targets.contains(&m.name)
            && !m.is_package
            && m.package.is_empty()
            && m.file_backed_by_global
            && m.execution == ryupy_mir::ModuleExecutionKind::LegacySingleton
            && sources
                .iter()
                .any(|s| s.name == m.name && s.file == m.file && genuine(s, roots))
        {
            m.guard_failed_generation = if callable_units.contains(&m.name) {
                ryupy_mir::FailedGenerationGuard::PossibleCallable
            } else {
                ryupy_mir::FailedGenerationGuard::ReturnedModule
            };
        }
    }
}
#[cfg(all(test, target_os = "linux"))]
mod tests {
    use super::*;
    #[test]
    fn selection_proves_both_files_and_does_not_steal_star_or_explicit_policy() {
        let root = crate::test_temp::Root::new("failed-init-ownership");
        let root = root.as_path();
        let write = |n: &str, v: &str| std::fs::write(root.join(n), v).unwrap();
        let selected = |mut session: Session| {
            let (sources, _) =
                modules::load_program(&mut session, &root.join("entry.py"), &[]).unwrap();
            select(&session, &sources, &[root.to_path_buf()])
                .iter()
                .map(|i| sources[*i].name.clone())
                .collect::<Vec<_>>()
        };
        write("entry.py", "import origin\n");
        write(
            "origin.py",
            "import sink\ndef callback(): return 1\nsink.item=callback\nraise ValueError()\n",
        );
        write("sink.py", "item=None\n");
        assert_eq!(selected(Session::default()), ["origin"]);
        assert!(
            selected(Session {
                module_environment_policy:
                    module_environments::ModuleEnvironmentPolicy::ExplicitOnly,
                ..Default::default()
            })
            .is_empty()
        );
        write("consumer.py", "from origin import *\n");
        write("entry.py", "import consumer\nimport origin\n");
        assert!(selected(Session::default()).is_empty());
        write("entry.py", "import origin\n");
        std::fs::rename(root.join("sink.py"), root.join("actual.py")).unwrap();
        std::os::unix::fs::symlink(root.join("actual.py"), root.join("sink.py")).unwrap();
        assert!(selected(Session::default()).is_empty());
    }
    #[test]
    fn retry_frontier_is_not_applied_to_explicit_policies() {
        use module_environments::ModuleEnvironmentPolicy::{
            CatalogOnly, ExplicitOnly, OrdinaryDynamicPilot,
        };
        for (policy, enabled) in [
            (CatalogOnly, true),
            (ExplicitOnly, false),
            (OrdinaryDynamicPilot, false),
        ] {
            assert_eq!(
                default_reentry(&Session {
                    module_environment_policy: policy,
                    ..Default::default()
                }),
                enabled
            );
        }
    }
    #[test]
    fn eager_graph_respects_opaque_branches_and_does_not_enter_package_or_function_frames() {
        let root = crate::test_temp::Root::new("eager-import-graph");
        for (name, text) in [
            ("entry", "import first\n"),
            ("first", "import relay as inner\n"),
            ("relay", "import active\n"),
            (
                "active",
                "import gate\nif gate.on:\n import late\ndef later():\n import delayed\nimport parentpkg\n",
            ),
            ("gate", "on=True\n"),
            ("late", "def callback(): return 9\nprint('late')\n"),
            ("delayed", "def callback(): return 10\nprint('deferred')\n"),
            ("outside", "def f(): return 2\nprint('outside')\n"),
        ] {
            std::fs::write(root.join(format!("{name}.py")), text).unwrap();
        }
        std::fs::create_dir(root.join("parentpkg")).unwrap();
        std::fs::write(root.join("parentpkg/__init__.py"), "import outside\n").unwrap();
        let (sources, _) =
            modules::load_program(&mut Session::default(), &root.join("entry.py"), &[]).unwrap();
        let expected = |items: &[&str]| {
            items
                .iter()
                .map(|v| (*v).to_owned())
                .collect::<BTreeSet<_>>()
        };
        let run = |known| {
            execution_targets(
                &sources,
                std::slice::from_ref(&*root),
                expected(&["first"]),
                known,
            )
        };
        assert_eq!(run(true), expected(&["first", "relay", "active"]));
        assert_eq!(run(false), expected(&["first", "relay", "active", "late"]));
    }
    #[test]
    fn incoming_and_outgoing_sources_must_be_the_same_real_pair() {
        let root = crate::test_temp::Root::new("cycle-escaped-retry");
        let write = |n: &str, v: &str| std::fs::write(root.join(n), v).unwrap();
        let chosen = || {
            let mut session = Session::default();
            let (sources, _) =
                modules::load_program(&mut session, &root.join("entry.py"), &[]).unwrap();
            select_cycles(&session, &sources, std::slice::from_ref(&*root))
                .iter()
                .map(|i| sources[*i].name.clone())
                .collect::<Vec<_>>()
        };
        write("entry.py", "import core\n");
        write(
            "core.py",
            "def current(): return 1\nimport observer\nraise ValueError()\n",
        );
        write("observer.py", "from core import current as keep\n");
        assert_eq!(chosen(), ["core"]);
        write(
            "observer.py",
            "from core import current as keep\nkeep=None\n",
        );
        assert!(chosen().is_empty());
        write("observer.py", "from core import current as keep\n");
        write(
            "core.py",
            "import observer\ndef current(): return 1\nraise ValueError()\n",
        );
        assert!(chosen().is_empty());
        write(
            "core.py",
            "def current(): return 1\nimport observer\nraise ValueError()\n",
        );
        write("entry.py", "from core import *\n");
        assert!(chosen().is_empty());
        write("entry.py", "import core\n");
        std::fs::rename(root.join("observer.py"), root.join("implicit.py")).unwrap();
        std::os::unix::fs::symlink(root.join("implicit.py"), root.join("observer.py")).unwrap();
        assert!(chosen().is_empty());
    }
}
