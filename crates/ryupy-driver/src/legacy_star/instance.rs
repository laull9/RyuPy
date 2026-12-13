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
    if let Some(plan) = &sess.experimental_instance_star_plan {
        if let Some(edges) = ordered(sess, sources, aot, plan) {
            return Ok(Some(edges));
        }
        sess.diagnostics.push(
            Diagnostic::error(
                Span::new(sources[entry].parsed.file, TextRange::default()),
                if plan.iter().any(|n| n.contains(':')) {
                    "有序实例星号：缺少唯一、已发布的父包私有键或直接读者；不授权子模块发现"
                } else {
                    "有序实例星号要求唯一原生 JIT 包及逐点匹配的不同直系硬源码文件"
                },
            )
            .with_code("E0100"),
        );
        return Err(HasErrors.into());
    }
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
            publication: None,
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

fn ordered(sess: &Session, sources: &[SourceModule], aot: bool, names: &[String]) -> Option<Plans> {
    let [owner] = sess.instance_modules.as_slice() else {
        return None;
    };
    if !sess.experimental_package_globals
        || sess.native_aot_package
        || sess.instance_direct_globals
        || sess.experimental_instance_star_source.is_some()
        || sess.experimental_instance_star_overlap
        || sess.module_environment_policy == ModuleEnvironmentPolicy::OrdinaryDynamicPilot
        || owner.contains('.')
        || names.len() < 2
        || !Session::valid_package_selection(names)
    {
        return None;
    }
    let unique = |name: &str| {
        let mut matches = sources.iter().filter(|s| s.name == name);
        let source = matches.next()?;
        matches.next().is_none().then_some(source)
    };
    let package = unique(owner)?;
    if !package_globals_allowed(sess, package, aot) {
        return None;
    }
    let member = names.last()?.split_once(':').map(|(_, key)| key);
    if let Some(key) = member {
        if !ryupy_base::ordered_private_member(key)
            || sources.iter().any(|s| s.name == format!("{owner}.{key}"))
        {
            return None;
        }
        // 命名回读不能授权缺键时的子模块发现。保守拒绝同名文件、目录及不可判断的路径。
        let root = package.resolved_source_path.parent()?;
        if root.join(format!("{key}.py")).try_exists().ok()? || root.join(key).try_exists().ok()? {
            return None;
        }
    }
    let mut peers = Vec::new();
    for (i, item) in names.iter().enumerate() {
        if i + 1 < names.len() && item.contains(':') {
            return None;
        }
        let name = source_name(item);
        let source = unique(name)?;
        if source.kind != SourceKind::ModuleFile
            || source.package != *owner
            || !source.hard
            || source.candidate
            || source.catalog.is_some()
            || !name
                .rsplit_once('.')
                .is_some_and(|(p, n)| p == owner && !n.is_empty())
        {
            return None;
        }
        peers.push((name, &source.parsed));
    }
    let (leaves, site) =
        ryupy_hir::legacy_star::prove_ordered_sites(&package.parsed, owner, &peers, member)?;
    let issuer = peers[peers.len() - 2].0;
    if let (Some(key), Some(ryupy_base::PublicationSite::BeforeIssuerStar)) = (member, site)
        && sources.iter().any(|s| s.name == format!("{issuer}.{key}"))
    {
        return None;
    }
    Some(Plans {
        instance_edge: true,
        publication: match (member, site) {
            (Some(key), Some(site)) => Some(Publication {
                owner: owner.clone(),
                issuer: issuer.to_owned(),
                reader: peers[peers.len() - 1].0.to_owned(),
                key: key.to_owned(),
                site,
            }),
            (None, None) => None,
            _ => return None,
        },
        users: [owner.clone()].into(),
        leaves,
        denied: Leaves::new(),
    })
}

pub(crate) fn source_name(item: &str) -> &str {
    item.split_once(':').map_or(item, |(name, _)| name)
}

// 只在真实语法、来源、唯一性均通过后产生；链接不能从两个操作数反推授权。
pub(super) struct Publication {
    owner: String,
    issuer: String,
    reader: String,
    key: String,
    site: ryupy_base::PublicationSite,
}

impl Publication {
    pub(super) fn resolve(
        &self,
        program: &ryupy_mir::LinkedProgram,
    ) -> anyhow::Result<ryupy_mir::OrderedParentRead> {
        let id = |name: &str| {
            let mut ids = program.modules.iter().filter(|(_, m)| m.name == name);
            let Some((id, _)) = ids.next() else {
                anyhow::bail!("发布端点缺失");
            };
            anyhow::ensure!(ids.next().is_none(), "重复发布端点");
            Ok::<_, anyhow::Error>(id)
        };
        Ok(ryupy_mir::OrderedParentRead {
            owner: id(&self.owner)?,
            issuer: id(&self.issuer)?,
            reader: id(&self.reader)?,
            key: self.key.clone(),
            site: self.site,
        })
    }
}
