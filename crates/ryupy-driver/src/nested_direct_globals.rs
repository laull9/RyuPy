//! 只有真实普通硬文件中原先静态拒绝的直接globals可进入新嵌套环境；不改变其它选择器。
use crate::{
    Session, default_package_globals, escaping_initialization, module_environments,
    modules::{SourceKind, SourceModule},
};
use std::collections::BTreeMap;
use std::path::PathBuf;

#[derive(Clone, Copy)]
pub(crate) struct SelectedFile<'a> {
    index: usize,
    source: &'a SourceModule,
    explicit_owned: bool,
    discovered: bool,
}

impl SelectedFile<'_> {
    pub(crate) fn matches(self, index: usize, source: &SourceModule) -> bool {
        self.index == index && std::ptr::eq(self.source, source)
    }

    pub(crate) fn is_explicit_owned(self) -> bool {
        self.explicit_owned
    }

    pub(crate) fn is_discovered(self) -> bool {
        self.discovered
    }
}

pub(super) fn select<'a>(
    sess: &Session,
    sources: &'a [SourceModule],
    roots: &[PathBuf],
) -> BTreeMap<usize, SelectedFile<'a>> {
    if !cfg!(target_os = "linux")
        || sess.module_environment_policy
            != module_environments::ModuleEnvironmentPolicy::CatalogOnly
        || !module_environments::default_direct_allowed(sess)
    {
        return Default::default();
    }
    let mut protected = None;
    sources
        .iter()
        .enumerate()
        .filter_map(|(index, source)| {
            (source.kind == SourceKind::ModuleFile
                && !source.name.contains('.')
                && source.hard
                && !source.candidate
                && source.catalog.is_none()
                && source.parse_diagnostics.is_empty()
                && ryupy_hir::ordinary_nested_direct_globals_required(&source.parsed)
                && escaping_initialization::genuine(source, roots)
                && !protected
                    .get_or_insert_with(|| default_package_globals::protected(sources))
                    .contains(&source.name))
            .then_some((
                index,
                SelectedFile {
                    index,
                    source,
                    explicit_owned: false,
                    discovered: false,
                },
            ))
        })
        .collect()
}

fn explicit_graph_allowed(
    sess: &Session,
    sources: &[SourceModule],
    entry: usize,
    roots: &[PathBuf],
) -> bool {
    let eligible = cfg!(target_os = "linux")
        && sess.include_modules.is_empty()
        && roots.len() == 1
        && sess.module_environment_policy
            == module_environments::ModuleEnvironmentPolicy::CatalogOnly
        && !sess.instance_direct_globals
        && !sess.fixed_binding_build
        && !sess.native_aot_package
        && sess.cpython_provider.is_none()
        && sess.cpython_provider_state.plan.is_none()
        && !sess.cpython_entry
        && sess.cpython_modules.is_empty()
        && sess.cpython_dynamic_modules.is_empty()
        && sess.cpython_native_components.is_none()
        && sess.bundle_data.is_none()
        && sess.distribution_metadata.is_none()
        && sess.native_locales.is_none()
        && !sess.trace_product_v1
        && !sess.experimental_package_globals
        && sess.experimental_instance_star_source.is_none()
        && !sess.experimental_instance_star_overlap
        && sess.experimental_instance_star_plan.is_none()
        && !sess.experimental_stock_module_namespaces
        && !sess.experimental_stock_thin_functions
        && sources
            .iter()
            .enumerate()
            .all(|(i, source)| i == entry || escaping_initialization::genuine(source, roots))
        && default_package_globals::protected(sources).is_empty();
    #[cfg(feature = "native-forward")]
    let eligible = eligible && sess.frozen_forward_bank.is_none();
    eligible
}

/// 与默认直接globals需求无关的实验显式来源。只接受一份同根普通硬文件，
/// JIT/AOT 共用严格AST与实际来源资格；AOT另由资源/最终UnitMeta冻结。
pub(super) fn select_explicit<'a>(
    sess: &mut Session,
    sources: &'a [SourceModule],
    entry: usize,
    roots: &[PathBuf],
) -> anyhow::Result<BTreeMap<usize, SelectedFile<'a>>> {
    if !sess.instance_owned_closures {
        return Ok(BTreeMap::new());
    }
    let eligible_mode = sess.instance_modules.len() == 1
        && !sess.discover_owned_closures
        && explicit_graph_allowed(sess, sources, entry, roots);
    let selected = eligible_mode
        .then(|| {
            sources
                .iter()
                .enumerate()
                .find(|(i, source)| *i != entry && source.name == sess.instance_modules[0])
        })
        .flatten();
    if let Some((index, source)) = selected {
        let diagnostics = ryupy_hir::validate_instance_aot_owned_closures(&source.parsed);
        if diagnostics.is_empty() {
            return Ok(BTreeMap::from([(
                index,
                SelectedFile {
                    index,
                    source,
                    explicit_owned: true,
                    discovered: false,
                },
            )]));
        }
        sess.diagnostics.extend(diagnostics);
    }
    sess.diagnostics.push(
        ryupy_base::Diagnostic::error(
            ryupy_base::Span::new(sources[entry].parsed.file, ryupy_base::TextRange::default()),
            "显式普通嵌套公开cell需要同根硬源码闭图、单一普通模块及严格同步词法定义",
        )
        .with_code("E0100"),
    );
    Err(crate::HasErrors.into())
}

/// 自动发现只在独立显式请求中发生；没有证明则不迁移任何来源。
pub(super) fn select_discovered<'a>(
    sess: &mut Session,
    sources: &'a [SourceModule],
    entry: usize,
    roots: &[PathBuf],
) -> anyhow::Result<Option<(SelectedFile<'a>, crate::returned_owner::Proof<'a>)>> {
    if !sess.discover_owned_closures {
        return Ok(None);
    }
    if sess.instance_owned_closures
        || !sess.instance_modules.is_empty()
        || !explicit_graph_allowed(sess, sources, entry, roots)
    {
        sess.diagnostics.push(
            ryupy_base::Diagnostic::error(
                ryupy_base::Span::new(sources[entry].parsed.file, ryupy_base::TextRange::default()),
                "显式发现返回函数所有者只接受同根普通硬源码闭图",
            )
            .with_code("E0100"),
        );
        return Err(crate::HasErrors.into());
    }
    Ok(
        crate::returned_owner::discover(sess, sources, entry).map(|proof| {
            let index = proof.index();
            (
                SelectedFile {
                    index,
                    source: &sources[index],
                    explicit_owned: true,
                    discovered: true,
                },
                proof,
            )
        }),
    )
}

pub(super) fn validate_unit(
    sess: &mut Session,
    source: &SourceModule,
    program: &ryupy_mir::Program,
) -> anyhow::Result<()> {
    if let Err(errors) = ryupy_mir::owned_nested_contract::require_nested_direct_owner(program) {
        sess.diagnostics.push(
            ryupy_base::Diagnostic::error(
                ryupy_base::Span::new(source.parsed.file, ryupy_base::TextRange::default()),
                format!("普通嵌套直接globals后置证明失败：{}", errors.join("；")),
            )
            .with_code("E0100"),
        );
        crate::stop_if_errors(sess)?;
    }
    Ok(())
}

pub(super) fn validate_explicit_unit(
    sess: &mut Session,
    source: &SourceModule,
    plan: &module_environments::ModuleEnvironmentPlan<'_>,
    program: &ryupy_mir::Program,
) -> anyhow::Result<()> {
    if !plan.proves_owned_closure_source(source)
        || plan.automatic
        || plan.capabilities.direct_globals
        || ryupy_mir::owned_nested_contract::require_nested_public_owner(program).is_err()
    {
        sess.diagnostics.push(
            ryupy_base::Diagnostic::error(
                ryupy_base::Span::new(source.parsed.file, ryupy_base::TextRange::default()),
                "显式普通嵌套公开cell缺少实际同源定义、State或Env冻结证明",
            )
            .with_code("E0100"),
        );
        crate::stop_if_errors(sess)?;
    }
    Ok(())
}

#[cfg(all(
    test,
    target_os = "linux",
    not(feature = "ordinary-dynamic-module-pilot")
))]
mod tests {
    use super::*;
    use crate::{instance_modules, modules, resources::ResourcePlan};
    use module_environments::AutomaticOwner;

    #[test]
    fn explicit_owned_ticket_is_independent_of_direct_globals_and_cannot_issue_linked_defs() {
        let dir = crate::test_temp::Root::new("explicit-nested-owner");
        let entry = dir.join("entry.py");
        std::fs::write(&entry, "import origin,decoy\n").unwrap();
        let content = "def factory(x):\n    def inner(): return x\n    return inner\n";
        std::fs::write(dir.join("origin.py"), content).unwrap();
        std::fs::write(dir.join("decoy.py"), content).unwrap();
        let roots = std::slice::from_ref(&*dir);
        let mut sess = Session {
            instance_modules: vec!["origin".into()],
            instance_owned_closures: true,
            ..Default::default()
        };
        let (sources, entry_index) = modules::load_program(&mut sess, &entry, &[]).unwrap();
        let i = sources.iter().position(|s| s.name == "origin").unwrap();
        let j = sources.iter().position(|s| s.name == "decoy").unwrap();
        let tickets = select_explicit(&mut sess, &sources, entry_index, roots).unwrap();
        assert!(select(&sess, &sources, roots).is_empty());
        assert_eq!(tickets.len(), 1);
        assert!(tickets[&i].is_explicit_owned());
        assert!(!tickets[&i].matches(j, &sources[j]));
        let resources = ResourcePlan::automatic(&sources).unwrap();
        let proof = instance_modules::validate_indices_nested(
            &mut sess,
            &sources,
            entry_index,
            Some(&resources),
            &[i],
            &[],
            &tickets,
        )
        .unwrap()
        .unwrap();
        assert!(proof.selects_explicit_owned_at(i, &sources[i]));
        assert!(!proof.selects_nested_at(i, &sources[i]));
        assert!(!proof.selects_definition_at(i, &sources[i]));
        for (source, index, aot, seen, want) in [
            (&sources[i], i, true, Some(&proof), true),
            (&sources[i], i, false, None, true),
            (&sources[i], i, true, None, false),
            (&sources[j], j, true, Some(&proof), false),
        ] {
            let plan = module_environments::plan_validated(
                &sess,
                source,
                aot,
                index,
                seen,
                AutomaticOwner::ExplicitOwnedClosures(tickets[&i]),
            );
            assert_eq!(plan.instance_globals(), want);
            assert_eq!(plan.proves_owned_closure_source(source), want);
            assert_eq!(plan.capabilities.owned_closure_reflection, want);
            assert!(!plan.capabilities.direct_globals && !plan.automatic);
            assert!(!plan.proves_file_definition(index, source));
        }
        let bad = module_environments::plan_validated(
            &sess,
            &sources[i],
            true,
            i,
            Some(&proof),
            AutomaticOwner::NestedDirectGlobals(tickets[&i]),
        );
        assert!(!bad.proves_owned_closure_source(&sources[i]));
        assert!(!bad.proves_file_definition(i, &sources[i]));
        let (other, _) = modules::load_program(&mut Session::default(), &entry, &[]).unwrap();
        assert!(!proof.selects_explicit_owned_at(i, &other[i]));
        sess.instance_owned_closures = false;
        assert!(
            select_explicit(&mut sess, &sources, entry_index, roots)
                .unwrap()
                .is_empty()
        );
    }

    #[test]
    fn explicit_owned_strict_source_graph_rejects_stars_and_direct_globals() {
        let dir = crate::test_temp::Root::new("explicit-nested-guard");
        let entry = dir.join("entry.py");
        let origin = dir.join("origin.py");
        for (entry_text, origin_text) in [
            (
                "from origin import *\n",
                "def outer(x):\n    def inner(): return x\n    return inner\n",
            ),
            (
                "import origin\n",
                "def outer(x):\n    def inner(): return globals()['x']\n    return inner\n",
            ),
            (
                "import origin\n",
                "def outer(x):\n    def inner(): return x\n    return inner\nclass Other: pass\n",
            ),
            (
                "import origin\n",
                "def outer(x):\n    def inner(): return x\n    return inner\ndef typed(x:int)->int: return x\n",
            ),
        ] {
            std::fs::write(&entry, entry_text).unwrap();
            std::fs::write(&origin, origin_text).unwrap();
            let mut sess = Session {
                instance_modules: vec!["origin".into()],
                instance_owned_closures: true,
                ..Default::default()
            };
            let (sources, entry_index) = modules::load_program(&mut sess, &entry, &[]).unwrap();
            assert!(
                select_explicit(
                    &mut sess,
                    &sources,
                    entry_index,
                    std::slice::from_ref(&*dir),
                )
                .is_err()
            );
        }
    }

    #[test]
    fn nested_ticket_requires_actual_hard_file_and_never_issues_linked_definition() {
        let dir = crate::test_temp::Root::new("nested-direct-owner");
        let entry = dir.join("entry.py");
        std::fs::write(
            &entry,
            "import origin,decoy,shadow\nfrom protected import *\n",
        )
        .unwrap();
        let positive = "ns=globals()\ndef outer(x):\n    def inner(): return x\n    return inner\n";
        std::fs::write(dir.join("origin.py"), positive).unwrap();
        std::fs::write(dir.join("protected.py"), positive).unwrap();
        std::fs::write(dir.join("decoy.py"), positive.replace("ns=globals()\n", "")).unwrap();
        std::fs::write(
            dir.join("shadow.py"),
            "def outer(globals):\n    def inner(): return globals()\n    return inner\n",
        )
        .unwrap();
        let roots = std::slice::from_ref(&*dir);
        let mut sess = Session::default();
        let (sources, e) = modules::load_program(&mut sess, &entry, &[]).unwrap();
        let i = sources.iter().position(|s| s.name == "origin").unwrap();
        let j = sources.iter().position(|s| s.name == "decoy").unwrap();
        let tickets = select(&sess, &sources, roots);
        assert_eq!(tickets.len(), 1);
        assert!(tickets[&i].matches(i, &sources[i]));
        assert!(!tickets[&i].matches(j, &sources[j]));
        let resources = ResourcePlan::automatic(&sources).unwrap();
        let proof = instance_modules::validate_indices_nested(
            &mut sess,
            &sources,
            e,
            Some(&resources),
            &[i],
            &[i],
            &tickets,
        )
        .unwrap()
        .unwrap();
        assert!(proof.selects_nested_at(i, &sources[i]));
        assert!(!proof.selects_definition_at(i, &sources[i]));
        let (other, _) = modules::load_program(&mut Session::default(), &entry, &[]).unwrap();
        let foreign = select(&sess, &other, roots);
        assert!(!proof.selects_nested_at(i, &other[i]));
        for (source, index, ticket, aot, seen, want) in [
            (&sources[i], i, tickets[&i], true, Some(&proof), true),
            (&sources[i], i, tickets[&i], false, None, true),
            (&sources[i], i, tickets[&i], true, None, false),
            (&sources[j], j, tickets[&i], true, Some(&proof), false),
            (&sources[i], i, foreign[&i], true, Some(&proof), false),
        ] {
            let plan = module_environments::plan_validated(
                &sess,
                source,
                aot,
                index,
                seen,
                AutomaticOwner::NestedDirectGlobals(ticket),
            );
            assert_eq!(plan.instance_globals(), want);
            assert_eq!(plan.proves_owned_closure_source(source), want);
            assert!(!plan.proves_owned_closure_source(&other[i]));
            assert!(!plan.proves_file_definition(index, source));
        }
        let explicit = Session {
            module_environment_policy: module_environments::ModuleEnvironmentPolicy::ExplicitOnly,
            ..Default::default()
        };
        assert!(select(&explicit, &sources, roots).is_empty());
    }

    #[test]
    fn new_nested_owner_cannot_silently_disable_real_hard_import_sites() {
        let dir = crate::test_temp::Root::new("nested-owner-hard-import");
        let entry = dir.join("entry.py");
        std::fs::create_dir_all(dir.join("lake")).unwrap();
        let origin = "ns=globals()\ndef outer(x):\n    def inner(): return x\n    return inner\ncallback=outer(7)\n";
        let reader = "def read():\n    from .child import x,y\n    return x+y\n";
        for (path, source) in [
            ("origin.py", origin),
            ("lake/__init__.py", "first=1\n"),
            ("lake/child.py", "x=2\ny=3\n"),
            ("lake/reader.py", reader),
        ] {
            std::fs::write(dir.join(path), source).unwrap();
        }
        let named = "from lake import first,child\nprint(first,child.x)\n";
        let relative = "import lake.reader as r\nprint(r.read())\n";
        let no_site = "import lake.child as c\nprint(c.x)\n";
        // 绝对多项来自真实普通文件，不是已认证 Package 的 fromlist；不能只按语法拒绝。
        let unproved = "from lake.child import x,y\nprint(x,y)\n";
        for aot in [false, true] {
            for (source, has_site) in [
                (named, true),
                (relative, true),
                (no_site, false),
                (unproved, false),
            ] {
                for nested in [false, true] {
                    let body = if nested {
                        format!("{source}import origin\nprint(origin.callback())\n")
                    } else {
                        source.to_owned()
                    };
                    std::fs::write(&entry, body).unwrap();
                    let mut sess = Session::default();
                    sess.default_source_state.aot_request = aot;
                    let result =
                        crate::compile_linked_locations(&mut sess, &entry, &[], true, None, aot);
                    if has_site && nested {
                        assert!(result.is_err());
                        assert!(
                            sess.render_diagnostics(false).contains(
                                "普通嵌套 globals 与已认证具名/相对导入的同图执行尚未证明"
                            ),
                            "{:?}",
                            sess.diagnostics
                        );
                        continue;
                    }
                    let (linked, _, _) = result.unwrap_or_else(|error| {
                        panic!(
                            "{source} nested={nested} aot={aot}: {error:?}: {:?}",
                            sess.diagnostics
                        )
                    });
                    assert_eq!(!linked.hard_named_sources.is_empty(), has_site);
                    let owned = linked
                        .modules
                        .iter()
                        .filter(|(_, module)| {
                            module.execution == ryupy_mir::ModuleExecutionKind::InstanceGlobals
                        })
                        .map(|(_, module)| module.name.as_str())
                        .collect::<Vec<_>>();
                    if nested {
                        assert_eq!(owned, ["origin"]);
                    } else {
                        assert!(owned.is_empty());
                    }
                }
            }
        }
    }
}
