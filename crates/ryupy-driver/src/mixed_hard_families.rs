//! 显式普通硬包家族和独立嵌套实例同图：部署锚不等于真实注册权限。
//! 不扩大任何旧选择器，仅消费同一闭图中原本可签发的实际导入站点。
use crate::{
    HasErrors, Session, default_aot, hard_named_sites, hard_package_locations, instance_modules,
    module_environments::ModuleEnvironmentPlan,
    modules::{SourceKind, SourceModule},
    nested_direct_globals::SelectedFile,
    resources::ResourcePlan,
};
use anyhow::{Context, Result, ensure};
use ryupy_mir::{LinkedProgram, ModuleExecutionKind, ModuleLocation};
use ryupy_syntax::ast::StmtImportFrom;
use serde_json::json;
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs::File,
    io::Read,
    os::unix::fs::MetadataExt,
    path::{Path, PathBuf},
};

const MODE: &str = "independent_hard_family_authority_and_instance_locations";

/// 只读实际来源/位置，不从名称签发。保留完整原始源表和同一源的物理身份。
pub(super) struct Proof<'a> {
    sources: &'a [SourceModule],
    entry: usize,
    all_hard: BTreeSet<usize>,
    family: BTreeSet<usize>,
    nested: BTreeSet<usize>,
    sites: hard_named_sites::Plan,
    identities: Vec<(u64, u64)>,
}

fn reject<T>(
    sess: &mut Session,
    source: &SourceModule,
    range: ryupy_base::TextRange,
    reason: &str,
) -> Result<T> {
    sess.diagnostics.push(
        ryupy_base::Diagnostic::error(
            ryupy_base::Span::new(source.parsed.file, range),
            format!("混合硬源实验：{reason}"),
        )
        .with_code("E0100"),
    );
    Err(HasErrors.into())
}

/// 未认证的包/相对站点不能因显式实验而回到静态错误路径。普通文件多项from并非包站点。
fn relevant(sources: &[SourceModule], site: &StmtImportFrom) -> bool {
    site.level > 0
        || site.module.as_ref().is_none_or(|name| {
            !sources.iter().any(|s| {
                s.name == name.as_str()
                    && s.kind == SourceKind::ModuleFile
                    && s.hard
                    && !s.candidate
                    && s.catalog.is_none()
            })
        })
}

pub(super) fn reject_unproved(
    sess: &mut Session,
    sources: &[SourceModule],
    raw: &[(&str, &StmtImportFrom)],
) -> Result<()> {
    if let Some(&(caller, site)) = raw.iter().find(|(_, site)| relevant(sources, site)) {
        let source = sources
            .iter()
            .find(|s| s.name == caller)
            .context("实际调用源码丢失")?;
        return reject(
            sess,
            source,
            site.range,
            "未证明独立普通硬家族及嵌套实例组合",
        );
    }
    Ok(())
}

fn same_sites(a: &hard_named_sites::Plan, b: &hard_named_sites::Plan) -> bool {
    a.participants == b.participants
        && a.callers.len() == b.callers.len()
        && a.callers.iter().all(|(caller, sites)| {
            b.callers.get(caller).is_some_and(|other| {
                sites.len() == other.len()
                    && sites.iter().all(|(range, site)| {
                        other.get(range).is_some_and(|right| {
                            site.module == right.module
                                && site.members == right.members
                                && site.absent == right.absent
                                && match (&site.relative, &right.relative) {
                                    (None, None) => true,
                                    (Some(l), Some(r)) => {
                                        l.level == r.level
                                            && l.raw == r.raw
                                            && l.targets == r.targets
                                    }
                                    _ => false,
                                }
                        })
                    })
            })
        })
}

fn identity(source: &SourceModule) -> Result<(u64, u64)> {
    use crate::manifest_files::{plain_metadata, unchanged};
    for path in source.resolved_source_path.ancestors() {
        plain_metadata(path)?;
    }
    let path = &source.resolved_source_path;
    let before = plain_metadata(path)?;
    let input = File::open(path)?;
    let opened = input.metadata()?;
    ensure!(
        opened.is_file() && opened.nlink() == 1 && unchanged(&before, &opened)?,
        "混合源不是唯一物理文件"
    );
    let mut body = Vec::new();
    (&input)
        .take(source.text.len() as u64 + 1)
        .read_to_end(&mut body)?;
    ensure!(body == source.text.as_bytes(), "混合源字节在验证期间变化");
    ensure!(
        unchanged(&opened, &input.metadata()?)? && unchanged(&opened, &plain_metadata(path)?)?,
        "混合源身份在验证期间变化"
    );
    Ok((opened.dev(), opened.ino()))
}

fn no_other_plan(sess: &Session) -> bool {
    let plan = &sess.default_source_state.plan;
    plan.generated_payload.is_none()
        && plan.payload.is_none()
        && plan.metadata_unavailable.is_none()
        && !plan.explicit_metadata
        && plan.roots.is_empty()
        && plan.dependencies.is_empty()
        && plan.deferred.is_empty()
        && plan.outside.is_empty()
        && plan.closed_unplanned.is_empty()
        && plan.locations.is_empty()
}

impl<'a> Proof<'a> {
    /// 输入只来自原 hard_package_locations、hard_named_sites 与实际 SelectedFile 的同图结果。
    pub(super) fn freeze(
        sess: &mut Session,
        sources: &'a [SourceModule],
        entry: usize,
        all_hard: BTreeSet<usize>,
        sites: hard_named_sites::Plan,
        raw: &[(&str, &StmtImportFrom)],
        nested: &BTreeMap<usize, SelectedFile<'a>>,
    ) -> Result<Self> {
        let result = (|| -> Result<Self> {
            ensure!(
                !sites.callers.is_empty() && !nested.is_empty() && no_other_plan(sess),
                "缺少独立来源域"
            );
            for &(caller, site) in raw {
                if relevant(sources, site) {
                    ensure!(
                        sites
                            .callers
                            .get(caller)
                            .is_some_and(|ss| ss.contains_key(&(
                                site.range.start().to_usize(),
                                site.range.end().to_usize()
                            ))),
                        "存在未认证的具名或相对站点"
                    );
                }
            }
            // 名称只用于归组已证明的物理源；所有被签发家族仍保留完整真实祖先和孩子。
            let roots: BTreeSet<_> = sites
                .participants
                .iter()
                .map(|name| name.split('.').next().unwrap_or(""))
                .collect();
            ensure!(
                !roots.is_empty()
                    && roots.iter().all(|name| {
                        all_hard.iter().any(|&i| {
                            let s = &sources[i];
                            s.name.as_str() == *name && s.kind == SourceKind::Package
                        })
                    }),
                "缺实际硬家族根"
            );
            let family: BTreeSet<_> = all_hard
                .iter()
                .copied()
                .filter(|&i| roots.contains(sources[i].name.split('.').next().unwrap_or("")))
                .collect();
            ensure!(
                sites
                    .participants
                    .iter()
                    .all(|name| family.iter().any(|&i| sources[i].name == *name)),
                "实际站点参与者不在家族"
            );
            let nested_indices: BTreeSet<_> = nested.keys().copied().collect();
            ensure!(
                family.is_disjoint(&nested_indices)
                    && nested
                        .iter()
                        .all(|(&index, ticket)| ticket.matches(index, &sources[index])),
                "硬家族与嵌套实例来源混合"
            );
            for (caller, actual_sites) in &sites.callers {
                let i = sources
                    .iter()
                    .position(|s| s.name == *caller)
                    .context("调用来源丢失")?;
                ensure!(
                    !nested_indices.contains(&i)
                        && (!actual_sites.values().any(|s| s.relative.is_some())
                            || family.contains(&i)),
                    "硬导入调用者不属于已证普通源"
                );
            }
            let identities = sources.iter().map(identity).collect::<Result<Vec<_>>>()?;
            ensure!(
                identities.iter().collect::<BTreeSet<_>>().len() == identities.len(),
                "混合图有物理源码别名"
            );
            Ok(Self {
                sources,
                entry,
                all_hard,
                family,
                nested: nested_indices,
                sites,
                identities,
            })
        })();
        match result {
            Ok(proof) => Ok(proof),
            Err(e) => reject(
                sess,
                &sources[entry],
                ryupy_base::TextRange::default(),
                &e.to_string(),
            ),
        }
    }

    fn family_contains(&self, name: &str) -> bool {
        self.family.iter().any(|&i| self.sources[i].name == name)
    }

    /// 原 Instance 验证完全独立成功后，才消费本票据恢复真实 Legacy 站点。
    pub(super) fn activate(
        &self,
        sess: &mut Session,
        sources: &[SourceModule],
        plans: &[ModuleEnvironmentPlan<'_>],
        aot: bool,
        validated: Option<&instance_modules::ValidatedAot<'_>>,
    ) -> Result<hard_named_sites::Plan> {
        let sound = std::ptr::eq(self.sources, sources)
            && sources.len() == plans.len()
            && plans.iter().enumerate().all(|(i, plan)| {
                if self.nested.contains(&i) {
                    plan.execution == ModuleExecutionKind::InstanceGlobals
                        && plan.proves_owned_closure_source(&sources[i])
                        && (!aot || validated.is_some_and(|v| v.selects_nested_at(i, &sources[i])))
                } else {
                    plan.execution == ModuleExecutionKind::LegacySingleton
                }
            });
        if !sound {
            return reject(
                sess,
                &sources[self.entry],
                ryupy_base::TextRange::default(),
                "实际执行模式或嵌套来源证明不符",
            );
        }
        Ok(hard_named_sites::Plan {
            callers: self.sites.callers.clone(),
            participants: self.sites.participants.clone(),
        })
    }

    /// 真正已有选择器输出才判断冲突；不把模块名当类凭据。
    pub(super) fn reject_class_intersection(
        &self,
        sess: &mut Session,
        class_keys: impl Iterator<Item = String>,
        function_keys: impl Iterator<Item = String>,
        captures: &crate::ordinary_mi::linked_diamond::transits::Captures,
    ) -> Result<()> {
        if class_keys
            .chain(function_keys)
            .any(|m| self.family_contains(&m))
            || captures.iter().any(|(caller, sites)| {
                self.family_contains(caller)
                    || sites
                        .values()
                        .any(|(source, _, _)| self.family_contains(source))
            })
        {
            return reject(
                sess,
                &self.sources[self.entry],
                ryupy_base::TextRange::default(),
                "尚未证明硬家族与普通类/函数来源或包中转的共同授权",
            );
        }
        Ok(())
    }

    /// 实际编译与链接都完成后再次验证物理来源、目录负项、真实发射位置和执行域。
    /// JIT只沿用Kind1；只有AOT发布独立家族的V3冷权威，不把其它锚变成注册权限。
    pub(super) fn finish(
        &self,
        sess: &mut Session,
        roots: &[PathBuf],
        mapping: &[Option<u32>],
        linked: &LinkedProgram,
        resources: Option<&ResourcePlan>,
        aot: bool,
    ) -> Result<Option<(String, default_aot::Audit)>> {
        let result = (|| -> Result<Option<(String, default_aot::Audit)>> {
            ensure!(
                no_other_plan(sess)
                    && linked.external_provider.is_none()
                    && linked.candidate_modules.is_empty()
                    && linked.hard_named_sources == self.sites.participants
                    && linked.modules.len() == self.sources.len()
                    && mapping.len() == self.sources.len(),
                "真实闭图或既有来源计划变化"
            );
            let actual = hard_package_locations::candidates(sess, self.sources, roots, self.entry)
                .context("硬家族真实物理证明变化")?;
            ensure!(actual == self.all_hard, "实际硬家族集合变化");
            let current = hard_named_sites::analyze(
                self.sources,
                hard_named_sites::collect(self.sources),
                Some(&actual),
            );
            ensure!(same_sites(&self.sites, &current), "实际导入站点证据变化");
            if aot {
                let plan = resources.context("缺少独立完整实例锚表")?;
                ensure!(
                    !plan.declared
                        && plan.claims.is_empty()
                        && plan.automatic.is_none()
                        && plan.locations.len() == self.sources.len()
                        && plan.selected.len() == self.sources.len(),
                    "混合来源误用显式资源或已有计划"
                );
            } else {
                ensure!(resources.is_none(), "JIT混合来源不使用假Kind2锚");
            }
            for (index, (source, (id, module))) in
                self.sources.iter().zip(linked.modules.iter()).enumerate()
            {
                let emitted = u32::try_from(index)?;
                ensure!(
                    mapping[index] == Some(emitted)
                        && u32::from(id.into_raw()) == emitted
                        && identity(source)? == self.identities[index]
                        && source.name == module.name
                        && source.package == module.package
                        && source.file == module.file
                        && module.file_backed_by_global
                        && module.is_package == (source.kind == SourceKind::Package)
                        && module.execution
                            == if self.nested.contains(&index) {
                                ModuleExecutionKind::InstanceGlobals
                            } else {
                                ModuleExecutionKind::LegacySingleton
                            },
                    "实际发射来源、文件身份或执行域改变"
                );
                if aot {
                    let anchor = format!("{}{}", crate::resources::PREFIX, source.logical_source);
                    ensure!(
                        resources.and_then(|plan| plan.module_location(emitted))
                            == Some(anchor.as_str())
                            && matches!(&module.location, ModuleLocation::ExecutableRelative(path) if *path == anchor),
                        "真实资源锚与发射位置不一致"
                    );
                } else {
                    ensure!(
                        matches!(&module.location, ModuleLocation::SourceAbsolute(path) if Path::new(path) == source.resolved_source_path.as_path()),
                        "JIT实际绝对来源变化"
                    );
                }
            }
            for (p, c) in &linked.warm_source_pairs {
                ensure!(
                    self.family_contains(&linked.modules[*p].name)
                        == self.family_contains(&linked.modules[*c].name),
                    "父子暖缓存混入不同家族授权"
                );
            }
            if !aot {
                return Ok(None);
            }
            let mut locations = serde_json::Map::new();
            for &index in &self.family {
                let source = &self.sources[index];
                let path = resources
                    .and_then(|r| r.module_location(index as u32))
                    .context("硬家族锚丢失")?;
                locations.insert(source.name.clone(), json!({"package":source.package,"file":source.file,
                    "kind":2,"path":path,"is_package":source.kind==SourceKind::Package,"registration":"active"}));
            }
            let authority: Vec<_> = locations
                .keys()
                .cloned()
                .collect::<BTreeSet<_>>()
                .into_iter()
                .collect();
            let automatic: BTreeSet<_> = self
                .nested
                .iter()
                .map(|&i| self.sources[i].name.clone())
                .collect();
            // V3仅携完整的已证Legacy家族，不发布候选、延期、provider、其他资源锚或全图实例权威。
            let payload = serde_json::to_string(
                &json!({"schema_version":3,"roots":[],"dependencies":{},
                "locations":locations,"deferred":{},"outside":[],"protected":[],"closed_unplanned":[],"external_dependencies":[]}),
            )?;
            // 与普通文件历史空摘要不同，此小型冷权限载荷明确记录真实身份，不重新hash源码或发布树。
            let digest = format!("{:x}", Sha256::digest(payload.as_bytes()));
            let audit = default_aot::Audit {
                source_to_emitted: mapping.to_vec(),
                manifest: json!({"schema_version":2,"mode":MODE,"candidate_payload_sha256":digest,
                    "hard_authority_modules":authority,"automatic_instance_modules":automatic,"deferred_sources":[]}),
            };
            Ok(Some((payload, audit)))
        })();
        match result {
            Ok(value) => Ok(value),
            Err(e) => reject(
                sess,
                &self.sources[self.entry],
                ryupy_base::TextRange::default(),
                &e.to_string(),
            ),
        }
    }
}

#[cfg(test)]
#[path = "mixed_hard_families_tests.rs"]
mod tests;
