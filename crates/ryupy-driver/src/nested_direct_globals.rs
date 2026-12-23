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
}

impl SelectedFile<'_> {
    pub(crate) fn matches(self, index: usize, source: &SourceModule) -> bool {
        self.index == index && std::ptr::eq(self.source, source)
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
            .then_some((index, SelectedFile { index, source }))
        })
        .collect()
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
}
