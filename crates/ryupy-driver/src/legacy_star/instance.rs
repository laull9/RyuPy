//! 单条直接包边的资格来自本次解析后的源码图，不能由静态导出名单或运行报告补足。
use super::{Leaves, Plans, Session, SourceKind, SourceModule};
use crate::{HasErrors, ModuleEnvironmentPolicy, module_environments::package_globals_allowed};
use ryupy_base::{Diagnostic, Span, TextRange};

pub(crate) fn validate(
    sess: &mut Session,
    sources: &[SourceModule],
    entry: usize,
    aot: bool,
) -> anyhow::Result<Option<Plans>> {
    let Some(name) = sess.experimental_instance_star_source.as_deref() else {
        if sess.experimental_instance_star_overlap {
            anyhow::bail!("实例覆盖需要显式星号来源");
        }
        return Ok(None);
    };
    let accepted = || {
        if !sess.experimental_package_globals
            || sess.native_aot_package
            || sess.instance_direct_globals
            || sess.module_environment_policy == ModuleEnvironmentPolicy::OrdinaryDynamicPilot
        {
            return None;
        }
        let (owner, _) = name.rsplit_once('.')?;
        let parent = sources.iter().find(|s| s.name == owner)?;
        let child = sources.iter().find(|s| s.name == name)?;
        if !package_globals_allowed(sess, parent, aot)
            || !sess.instance_modules.contains(&parent.name)
            || child.kind != SourceKind::ModuleFile
            || child.package != owner
            || !child.hard
            || child.candidate
            || child.catalog.is_some()
            || !crate::modules::package_prefixes(name).iter().all(|prefix| {
                sources
                    .iter()
                    .any(|s| &s.name == prefix && package_globals_allowed(sess, s, aot))
            })
        {
            return None;
        }
        let leaf = if sess.experimental_instance_star_overlap {
            ryupy_hir::legacy_star::stable_instance_edge(
                &parent.parsed,
                owner,
                &child.parsed,
                name,
            )?
        } else {
            ryupy_hir::legacy_star::instance_edge(&parent.parsed, owner, &child.parsed, name)?
        };
        Some(Plans {
            instance_edge: true,
            users: [owner.to_owned()].into(),
            leaves: [(name.to_owned(), leaf)].into(),
            denied: Leaves::new(),
        })
    };
    if let Some(edge) = accepted() {
        return Ok(Some(edge));
    }
    sess.diagnostics.push(
        Diagnostic::error(
            Span::new(sources[entry].parsed.file, TextRange::default()),
            format!("实例星号边需要原生 JIT 显式包首条直系源码导入：{name}"),
        )
        .with_code("E0100"),
    );
    Err(HasErrors.into())
}
