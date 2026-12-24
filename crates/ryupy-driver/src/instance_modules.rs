//! 显式实例能力的构建边界：不隐式加入模块图，AOT 必须通过图、AST 与部署相对来源合同。
use crate::{
    HasErrors, Session,
    modules::{SourceKind, SourceModule},
};
use anyhow::Result;
use ryupy_base::{Diagnostic, Span, TextRange};

#[path = "package_aot.rs"]
mod package_aot;
impl Session {
    /// CLI 与嵌入式调用共用；静态名字只筛空段和重复，包身份仍须由完整来源图证明。
    pub fn valid_package_selection(names: &[String]) -> bool {
        let mut unique = std::collections::HashSet::new();
        !names.is_empty()
            && names.iter().all(|name| {
                name.split('.')
                    .all(|part| !part.is_empty() && !part.chars().any(char::is_whitespace))
                    && unique.insert(name)
            })
    }
}

pub(crate) fn validate_selection(
    sess: &mut Session,
    sources: &[SourceModule],
    entry: usize,
    aot: bool,
    has_resources: bool,
    roots: &[std::path::PathBuf],
) -> Result<()> {
    // 选择检查只负责自己的诊断，不能提前消费解析阶段已有的错误。
    if sess.native_aot_package {
        if let Err(error) = package_aot::check(sess, sources, entry, aot, has_resources, roots) {
            reject(sess, &sources[entry], &format!("单包静态闭图：{error:#}"))?;
        }
        return Ok(());
    }
    if sess.experimental_package_globals
        && (!Session::valid_package_selection(&sess.instance_modules)
            || sess.instance_modules.iter().any(|name| {
                !sources.iter().any(|m| {
                    &m.name == name
                        && crate::module_environments::package_globals_allowed(sess, m, aot)
                })
            }))
    {
        sess.diagnostics.push(
            Diagnostic::error(
                Span::new(sources[entry].parsed.file, TextRange::default()),
                "实验包globals仅允许原生JIT图中已确认的普通源码包",
            )
            .with_code("E0100"),
        );
        return Err(HasErrors.into());
    }
    if sess.instance_modules.is_empty() {
        return Ok(());
    }
    let mut invalid_selection = false;
    let file = sources[entry].parsed.file;
    let bundled_provider = sess.cpython_provider_state.plan.is_some();
    if aot && (sess.fixed_binding_build || (!has_resources && !bundled_provider)) {
        invalid_selection = true;
        sess.diagnostics.push(
            Diagnostic::error(
                Span::new(file, TextRange::default()),
                "显式实例 AOT 需要资源清单且不支持原生绑定",
            )
            .with_code("E0100"),
        );
    }
    for name in &sess.instance_modules {
        if aot
            && sources
                .iter()
                .any(|m| &m.name == name && m.kind != SourceKind::ModuleFile)
        {
            invalid_selection = true;
            sess.diagnostics.push(
                Diagnostic::error(
                    Span::new(file, TextRange::default()),
                    format!("显式实例 AOT 只允许普通 ModuleFile，不能选择入口或包 `{name}`"),
                )
                .with_code("E0100"),
            );
        }
        if !sources.iter().any(|module| &module.name == name) {
            invalid_selection = true;
            // 缺图仍拒绝；只有合法名字的实际源码证据才检查祖先并细化原因。
            // 不把证据读入图，也不以第二root补齐第一root已经选中的包。
            let missing_parent = (aot && crate::modules::source_evidence(roots, name))
                .then(|| {
                    crate::modules::package_prefixes(name)
                        .into_iter()
                        .find(|prefix| {
                            !matches!(
                                crate::modules::resolve_in(roots, prefix),
                                Some((_, SourceKind::Package))
                            )
                        })
                })
                .flatten();
            let message = if let Some(prefix) = missing_parent {
                format!("显式实例 AOT 模块 `{name}`：包祖先 `{prefix}` 缺少真实 Package 来源")
            } else {
                format!("实例模块 `{name}` 不在实际源码依赖图中；请先导入或显式 --include-module")
            };
            sess.diagnostics.push(
                Diagnostic::error(Span::new(file, TextRange::default()), message)
                    .with_code("E0100"),
            );
        }
    }
    if invalid_selection {
        return Err(HasErrors.into());
    }
    Ok(())
}

/// 只能由本模块在完整前置检查成功后构造；不是手构 IR 的安全边界。
pub(crate) struct ValidatedAot<'a> {
    // 定义签发须核对真实来源，不可把另一闭图中恰好相同的索引当成已验证来源。
    sources: &'a [SourceModule],
    selected: Vec<usize>,
    nested_direct: std::collections::BTreeSet<usize>,
    explicit_owned: std::collections::BTreeMap<usize, (String, std::path::PathBuf, String)>,
    required: Vec<usize>,
    package: Option<package_aot::Proof>,
    // 默认包只有已证的这个源码索引可以使用其规范部署锚。
    default_packages: std::collections::BTreeMap<usize, (String, std::path::PathBuf, String)>,
}
impl ValidatedAot<'_> {
    pub(crate) fn selects_definition_at(&self, index: usize, source: &SourceModule) -> bool {
        self.sources
            .get(index)
            .is_some_and(|item| std::ptr::eq(item, source))
            && self.selects(index)
            && !self.nested_direct.contains(&index)
            && !self.explicit_owned.contains_key(&index)
    }

    pub(crate) fn selects_nested_at(&self, index: usize, source: &SourceModule) -> bool {
        self.sources
            .get(index)
            .is_some_and(|item| std::ptr::eq(item, source))
            && self.selects(index)
            && self.nested_direct.contains(&index)
    }

    pub(crate) fn selects_explicit_owned_at(&self, index: usize, source: &SourceModule) -> bool {
        self.sources
            .get(index)
            .is_some_and(|item| std::ptr::eq(item, source))
            && self.selects(index)
            && self.explicit_owned.contains_key(&index)
    }

    pub(crate) fn selects(&self, index: usize) -> bool {
        self.selected.contains(&index)
    }

    pub(crate) fn package_at(&self, index: usize, source: &SourceModule) -> bool {
        self.package
            .as_ref()
            .is_some_and(|proof| proof.selects(index, source))
    }

    pub(crate) fn validate_location(
        &self,
        sess: &mut Session,
        index: usize,
        source: &SourceModule,
        location: &ryupy_mir::ModuleLocation,
    ) -> Result<()> {
        if self
            .package
            .as_ref()
            .is_some_and(|proof| !proof.matches(index, source, location))
        {
            reject(sess, source, "单包最终位置不匹配已冻结来源")?;
        }
        if let Some((name, path, anchor)) = self.default_packages.get(&index)
            && (source.kind != SourceKind::Package
                || &source.name != name
                || &source.package != name
                || &source.resolved_source_path != path
                || !matches!(location,
                    ryupy_mir::ModuleLocation::ExecutableRelative(actual) if actual == anchor))
        {
            reject(sess, source, "默认包的最终模块身份或部署位置发生变化")?;
        }
        if let Some((name, path, anchor)) = self.explicit_owned.get(&index)
            && (source.kind != SourceKind::ModuleFile
                || &source.name != name
                || &source.resolved_source_path != path
                || !matches!(location,
                    ryupy_mir::ModuleLocation::ExecutableRelative(actual) if actual == anchor))
        {
            reject(sess, source, "显式公开cell最终模块来源或部署位置变化")?;
        }
        let bundled = match (location, sess.cpython_provider_state.plan.as_ref()) {
            (ryupy_mir::ModuleLocation::BundleRelative(value), Some(provider)) => {
                let expected = crate::bundled_sources::bundled_relative_path(
                    provider.delegation.bundle_data.layout_root(),
                    source,
                )?;
                value == &format!("python/{expected}")
                    && provider.delegation.compiled_sources.iter().any(|entry| {
                        entry.source == source.resolved_source_path && entry.destination == expected
                    })
            }
            _ => false,
        };
        if self.required.contains(&index)
            && !matches!(location, ryupy_mir::ModuleLocation::ExecutableRelative(_))
            && !bundled
        {
            reject(
                sess,
                source,
                "最终 UnitMeta 缺少 ExecutableRelative 或已冻结provider bundle来源",
            )?;
        }
        Ok(())
    }
}

fn reject(sess: &mut Session, source: &SourceModule, reason: &str) -> Result<()> {
    sess.diagnostics.push(
        Diagnostic::error(
            Span::new(source.parsed.file, TextRange::default()),
            format!("显式实例 AOT 模块 `{}`：{reason}", source.name),
        )
        .with_code("E0100"),
    );
    Err(HasErrors.into())
}

/// 资源计划已解析、但尚未编译任何模块时验证全源码闭包及显式 AST。
pub(crate) fn validate_aot<'a>(
    sess: &mut Session,
    sources: &'a [SourceModule],
    entry: usize,
    aot: bool,
    resources: Option<&crate::resources::ResourcePlan>,
) -> Result<Option<ValidatedAot<'a>>> {
    if !aot || (sess.instance_modules.is_empty() && !sess.experimental_stock_module_namespaces) {
        return Ok(None);
    }
    let selected: Vec<_> = sources
        .iter()
        .enumerate()
        .filter_map(|(i, source)| {
            (sess.experimental_stock_module_namespaces
                || sess.instance_modules.contains(&source.name))
            .then_some(i)
        })
        .collect();
    let mut validated = validate_indices(sess, sources, entry, resources, &selected, &[])?;
    if sess.native_aot_package {
        let proof = package_aot::freeze(sess, sources, entry, resources)?;
        if let Some(value) = &mut validated {
            value.package = Some(proof);
        }
    }
    Ok(validated)
}

/// 私有调用者已证默认来源；仍复用完整包祖先、位置及AST检查。
pub(crate) fn validate_indices<'a>(
    sess: &mut Session,
    sources: &'a [SourceModule],
    entry: usize,
    resources: Option<&crate::resources::ResourcePlan>,
    selected: &[usize],
    automatic_direct_globals: &[usize],
) -> Result<Option<ValidatedAot<'a>>> {
    validate_indices_nested(
        sess,
        sources,
        entry,
        resources,
        selected,
        automatic_direct_globals,
        &Default::default(),
    )
}

pub(crate) fn validate_indices_nested<'a>(
    sess: &mut Session,
    sources: &'a [SourceModule],
    entry: usize,
    resources: Option<&crate::resources::ResourcePlan>,
    selected: &[usize],
    automatic_direct_globals: &[usize],
    nested: &std::collections::BTreeMap<usize, crate::nested_direct_globals::SelectedFile<'a>>,
) -> Result<Option<ValidatedAot<'a>>> {
    let mut validated = ValidatedAot {
        sources,
        package: None,
        default_packages: Default::default(),
        selected: Vec::new(),
        nested_direct: Default::default(),
        explicit_owned: Default::default(),
        required: Vec::new(),
    };
    for (index, source) in sources.iter().enumerate() {
        if index != entry {
            // 图加载允许未解析的名字留给 native；AOT 来源合同不能把 namespace
            // 或普通文件父路径误当已注册包。每个源码祖先必须是真实 Package。
            let mut parent = source.name.as_str();
            while let Some((prefix, _)) = parent.rsplit_once('.') {
                if !sources
                    .iter()
                    .any(|m| m.name == prefix && m.kind == SourceKind::Package)
                {
                    reject(
                        sess,
                        source,
                        &format!("包祖先 `{prefix}` 缺少真实 Package 来源"),
                    )?;
                }
                parent = prefix;
            }
            // provider在后续UnitMeta构建中冻结同一源码路径及目标；最终位置还需精确核对该映射。
            if sess.cpython_provider_state.plan.is_none()
                && resources
                    .and_then(|p| p.module_location(index as u32))
                    .is_none()
            {
                reject(
                    sess,
                    source,
                    "源码闭包缺少 ExecutableRelative 资源元数据锚点",
                )?;
            }
            validated.required.push(index);
        }
        if selected.contains(&index) {
            #[cfg(feature = "native-instance-factory")]
            let direct = crate::module_factory::select(sess, source);
            #[cfg(not(feature = "native-instance-factory"))]
            let direct = None;
            let validation = if let Some(&ticket) = nested.get(&index) {
                if !ticket.matches(index, source) || source.kind != SourceKind::ModuleFile {
                    reject(sess, source, "普通嵌套实例缺少真实本源资格")?;
                }
                if ticket.is_explicit_owned() {
                    let anchor = format!("{}{}", crate::resources::PREFIX, source.logical_source);
                    let requested = if ticket.is_discovered() {
                        sess.discover_owned_closures
                            && !sess.instance_owned_closures
                            && sess.instance_modules.is_empty()
                    } else {
                        sess.instance_owned_closures
                            && !sess.discover_owned_closures
                            && sess.instance_modules.len() == 1
                            && sess.instance_modules.first() == Some(&source.name)
                    };
                    if !requested
                        || sess.instance_direct_globals
                        || automatic_direct_globals.contains(&index)
                        || resources.and_then(|p| p.module_location(index as u32))
                            != Some(anchor.as_str())
                    {
                        reject(sess, source, "显式公开cell缺少真实单文件请求或部署锚")?;
                    }
                    validated.explicit_owned.insert(
                        index,
                        (
                            source.name.clone(),
                            source.resolved_source_path.clone(),
                            anchor,
                        ),
                    );
                    ryupy_hir::validate_instance_aot_owned_closures(&source.parsed)
                } else {
                    if !automatic_direct_globals.contains(&index) {
                        reject(sess, source, "普通嵌套直接globals缺少真实本源资格")?;
                    }
                    validated.nested_direct.insert(index);
                    ryupy_hir::validate_instance_aot_nested_direct_globals(&source.parsed)
                }
            } else if source.kind == SourceKind::Package
                && automatic_direct_globals.contains(&index)
            {
                let anchor = format!("{}{}", crate::resources::PREFIX, source.logical_source);
                if resources.and_then(|p| p.module_location(index as u32)) != Some(anchor.as_str())
                {
                    reject(sess, source, "默认包缺少该源码的部署相对位置")?;
                }
                validated.default_packages.insert(
                    index,
                    (
                        source.name.clone(),
                        source.resolved_source_path.clone(),
                        anchor,
                    ),
                );
                ryupy_hir::validate_package_aot_direct_globals(&source.parsed)
            } else if let Some(site) = direct {
                ryupy_hir::validate_instance_factory_aot(&source.parsed, site)
            } else if sess.experimental_stock_module_namespaces {
                ryupy_hir::validate_provider_namespace_aot(&source.parsed)
            } else if inspect_profile(sess) {
                ryupy_hir::validate_instance_aot_inspect_profile(
                    &source.parsed,
                    sess.instance_direct_globals,
                )
            } else {
                ryupy_hir::validate_instance_aot_direct_globals(
                    &source.parsed,
                    sess.instance_direct_globals || automatic_direct_globals.contains(&index),
                )
            };
            sess.diagnostics.extend(validation);
            validated.selected.push(index);
        }
    }
    anyhow::ensure!(
        validated.nested_direct.len() + validated.explicit_owned.len() == nested.len(),
        "嵌套实例来源资格未被实际消费"
    );
    crate::stop_if_errors(sess)?;
    Ok(Some(validated))
}

/// 只读已冻结的显式能力请求；不从模块库存/用户名称或运行时环境猜反射消费者。
pub(crate) fn inspect_profile(sess: &Session) -> bool {
    sess.cpython_provider_state
        .plan
        .as_ref()
        .is_some_and(|provider| {
            provider
                .delegation
                .dynamic_modules
                .iter()
                .any(|name| name == "inspect")
        })
}
