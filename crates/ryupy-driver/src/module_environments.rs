//! 一次编译的模块环境计划；build/dump/link共同消费，运行时仍只有既有两种ABI。
//! 默认仅自动接入认证标准库；普通模块试点仍由编译期 feature 开启。
use crate::{
    Session,
    modules::{SourceKind, SourceModule},
};
use ryupy_hir::{OrdinaryDynamicEligibility, ordinary_dynamic_eligibility};
use ryupy_mir::ModuleExecutionKind;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ModuleEnvironmentPolicy {
    ExplicitOnly,
    /// 只为编译器认证 catalog 启用实例环境；普通用户模块沿用显式策略。
    CatalogOnly,
    OrdinaryDynamicPilot,
}
impl Default for ModuleEnvironmentPolicy {
    fn default() -> Self {
        if cfg!(feature = "ordinary-dynamic-module-pilot") {
            Self::OrdinaryDynamicPilot
        } else {
            Self::CatalogOnly
        }
    }
}
impl ModuleEnvironmentPolicy {
    pub fn identity(self) -> &'static str {
        match self {
            Self::ExplicitOnly => "explicit-only",
            Self::CatalogOnly => "catalog-only",
            Self::OrdinaryDynamicPilot => "ordinary-dynamic-module-pilot",
        }
    }
}

/// 计划只决定编译期环境，不能在模块已发生副作用后切换或重放。
#[derive(Debug, Clone)]
pub(crate) struct ModuleEnvironmentPlan<'a> {
    pub capabilities: ryupy_base::InstanceCapabilities,
    pub execution: ModuleExecutionKind,
    pub automatic: bool,
    // 不写进可序列化审计报告。其他调用方能构造“没有凭据”，不能造出通过位置验证的来源。
    pub(crate) definition_issuer: Option<RegisteredFileDefinitionIssuer<'a>>,
    // 独立冷公开cell资格；不会借新实例环境签发类域函数。
    pub(crate) nested_closure_source: Option<NestedClosureSource<'a>>,
    pub reason: String,
}
/// 仅关联本次闭图的原始位置与解析文件；不是 Python 函数对象或运行时执行凭据。
#[derive(Clone, Copy)]
pub(crate) struct RegisteredFileDefinitionIssuer<'a> {
    index: usize,
    // 借用本次解析对象本身，不允许另一编译复用同号 FileId；不复制绝对路径或源码。
    source: &'a SourceModule,
}

impl std::fmt::Debug for RegisteredFileDefinitionIssuer<'_> {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_tuple("RegisteredFileDefinitionIssuer")
            .field(&self.index)
            .field(&self.source.parsed.file)
            .finish()
    }
}

#[derive(Clone)]
pub(crate) struct NestedClosureSource<'a> {
    index: usize,
    source: &'a SourceModule,
    witness: Option<crate::returned_owner::Witness>,
}
impl std::fmt::Debug for NestedClosureSource<'_> {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_tuple("NestedClosureSource")
            .field(&self.index)
            .field(&self.source.parsed.file)
            .finish()
    }
}

impl ModuleEnvironmentPlan<'_> {
    pub(crate) fn proves_file_definition(&self, index: usize, source: &SourceModule) -> bool {
        self.automatic
            && self.instance_globals()
            && self
                .definition_issuer
                .is_some_and(|owner| owner.index == index && std::ptr::eq(owner.source, source))
    }
    pub(crate) fn proves_owned_closure_source(&self, source: &SourceModule) -> bool {
        self.instance_globals()
            && self.capabilities.owned_closure_reflection
            && self
                .nested_closure_source
                .as_ref()
                .is_some_and(|proof| std::ptr::eq(proof.source, source))
    }
    pub(crate) fn discovery_witness(
        &self,
        source: &SourceModule,
    ) -> Option<&crate::returned_owner::Witness> {
        if !self.proves_owned_closure_source(source) {
            return None;
        }
        self.nested_closure_source.as_ref()?.witness.as_ref()
    }
    pub fn instance_globals(&self) -> bool {
        self.execution == ModuleExecutionKind::InstanceGlobals
    }
}

pub(crate) fn plan<'a>(
    session: &Session,
    source: &'a SourceModule,
    aot: bool,
) -> ModuleEnvironmentPlan<'a> {
    plan_validated(
        session,
        source,
        aot,
        usize::MAX,
        None,
        if direct_globals_candidate(session, source) {
            AutomaticOwner::DirectGlobals
        } else {
            AutomaticOwner::None
        },
    )
}

// 身份只取本次闭图事实，绝不迁移子模块、入口、候选来源、AOT或provider。
pub(crate) fn package_globals_allowed(session: &Session, source: &SourceModule, aot: bool) -> bool {
    !aot && !session.fixed_binding_build
        && session.cpython_provider.is_none()
        && session.cpython_provider_state.plan.is_none()
        && !session.experimental_stock_module_namespaces
        && !session.experimental_stock_thin_functions
        && source.kind == SourceKind::Package
        && source.hard
        && !source.candidate
        && source.name == source.package
        && source.catalog.is_none()
}

/// 源码角色来自本次硬依赖图；不改变入口、包、provider 或已有显式策略的决策。
pub(crate) fn default_direct_allowed(session: &Session) -> bool {
    session.module_environment_policy != ModuleEnvironmentPolicy::ExplicitOnly
        && session.instance_modules.is_empty()
        && session.include_modules.is_empty()
        && !session.fixed_binding_build
        && session.cpython_provider.is_none()
        && session.cpython_provider_state.plan.is_none()
        && !session.experimental_stock_thin_functions
        && !session.experimental_stock_module_namespaces
        && session.distribution_metadata.is_none()
        && !session.trace_product_v1
}

pub(crate) fn direct_globals_candidate(session: &Session, source: &SourceModule) -> bool {
    default_direct_allowed(session)
        && source.kind == SourceKind::ModuleFile
        && source.hard
        && !source.candidate
        && source.catalog.is_none()
        && source.parse_diagnostics.is_empty()
        && ryupy_hir::ordinary_direct_globals_required(&source.parsed)
}

#[derive(Clone, Copy)]
pub(crate) enum AutomaticOwner<'a> {
    None,
    DirectGlobals,
    ReceiverStar(&'a crate::receiver_star::Receiver<'a>),
    StarPublisher(&'a crate::receiver_star::Publisher<'a>),
    NestedDirectGlobals(crate::nested_direct_globals::SelectedFile<'a>),
    ExplicitOwnedClosures(crate::nested_direct_globals::SelectedFile<'a>),
    DiscoveredOwnedClosures(
        crate::nested_direct_globals::SelectedFile<'a>,
        &'a crate::returned_owner::Proof<'a>,
    ),
    EscapedExecution,
    CyclicExecution,
    RecoveredExecution,
    ReflectedNamespace(crate::reflection_namespaces::SelectedFile<'a>),
}
impl AutomaticOwner<'_> {
    // 必须穷举：新增普通环境不能仅因也是 Instance 而自动获得 def 签发位置。
    fn definition_issuer<'a>(
        self,
        index: usize,
        source: &'a SourceModule,
        location: Option<&crate::instance_modules::ValidatedAot<'_>>,
    ) -> Option<RegisteredFileDefinitionIssuer<'a>> {
        match self {
            Self::None
            | Self::ReceiverStar(_)
            | Self::StarPublisher(_)
            | Self::NestedDirectGlobals(_)
            | Self::ExplicitOwnedClosures(_)
            | Self::DiscoveredOwnedClosures(_, _) => {
                return None;
            }
            Self::ReflectedNamespace(origin) if !origin.matches(index, source) => return None,
            Self::ReflectedNamespace(_)
            | Self::DirectGlobals
            | Self::EscapedExecution
            | Self::CyclicExecution
            | Self::RecoveredExecution => {}
        }
        (location.is_some_and(|proof| proof.selects_definition_at(index, source))
            && source.kind == SourceKind::ModuleFile
            && source.hard
            && !source.candidate
            && source.catalog.is_none()
            && source.parse_diagnostics.is_empty())
        .then_some(RegisteredFileDefinitionIssuer { index, source })
    }
}
pub(crate) fn plan_validated<'a>(
    session: &Session,
    source: &'a SourceModule,
    aot: bool,
    index: usize,
    validated: Option<&crate::instance_modules::ValidatedAot<'_>>,
    automatic_owner: AutomaticOwner<'_>,
) -> ModuleEnvironmentPlan<'a> {
    if session.experimental_stock_module_namespaces {
        return ModuleEnvironmentPlan {
            capabilities: ryupy_hir::provider_namespace_capabilities(),
            execution: ModuleExecutionKind::InstanceGlobals,
            automatic: false,
            definition_issuer: None,
            nested_closure_source: None,
            reason: "experimental-stock-module-namespaces".into(),
        };
    }
    if session.experimental_stock_thin_functions {
        return ModuleEnvironmentPlan {
            capabilities: ryupy_hir::stock_entry_capabilities(),
            execution: ModuleExecutionKind::InstanceGlobals,
            automatic: false,
            definition_issuer: None,
            nested_closure_source: None,
            reason: "experimental-stock-thin-functions".into(),
        };
    }
    if !session.fixed_binding_build
        && source.kind == SourceKind::Entry
        && session.cpython_provider_state.plan.is_some()
        && ryupy_hir::stock_entry_supported(&source.parsed)
    {
        return ModuleEnvironmentPlan {
            capabilities: ryupy_hir::stock_entry_capabilities(),
            execution: ModuleExecutionKind::InstanceGlobals,
            automatic: true,
            definition_issuer: None,
            nested_closure_source: None,
            reason: "stock-entry-live-namespace-no-owned-callables".into(),
        };
    }
    let explicit = match automatic_owner {
        AutomaticOwner::ExplicitOwnedClosures(ticket) => Some((ticket, None)),
        AutomaticOwner::DiscoveredOwnedClosures(ticket, proof) => Some((ticket, Some(proof))),
        _ => None,
    };
    if let Some((ticket, discovery)) = explicit {
        let requested = if let Some(proof) = discovery {
            session.discover_owned_closures
                && !session.instance_owned_closures
                && proof.matches(index, source)
                && ticket.is_discovered()
        } else {
            session.instance_owned_closures
                && !session.discover_owned_closures
                && !ticket.is_discovered()
        };
        if requested
            && ticket.is_explicit_owned()
            && ticket.matches(index, source)
            && (!aot || validated.is_some_and(|v| v.selects_explicit_owned_at(index, source)))
        {
            return ModuleEnvironmentPlan {
                capabilities: ryupy_base::InstanceCapabilities {
                    owned_closure_reflection: true,
                    ordinary_name_handlers: true,
                    relative_from_import: true,
                    aot_class_guards: aot,
                    ..Default::default()
                },
                execution: ModuleExecutionKind::InstanceGlobals,
                automatic: false,
                definition_issuer: None,
                nested_closure_source: Some(NestedClosureSource {
                    index,
                    source,
                    witness: discovery.map(|proof| proof.witness.clone()),
                }),
                reason: if discovery.is_some() {
                    "discovered-ordinary-owned-closures"
                } else {
                    "explicit-ordinary-owned-closures"
                }
                .into(),
            };
        }
        // 错位来源不能退回普通显式实例签发；调用者必须核销请求。
        return ModuleEnvironmentPlan {
            capabilities: Default::default(),
            execution: ModuleExecutionKind::LegacySingleton,
            automatic: false,
            definition_issuer: None,
            nested_closure_source: None,
            reason: "explicit-owned-closure-unverified".into(),
        };
    }
    let admitted = (!aot || validated.is_some_and(|v| v.selects(index)))
        && match automatic_owner {
            AutomaticOwner::ReceiverStar(ticket) => ticket.matches(index, source),
            AutomaticOwner::StarPublisher(ticket) => ticket.matches(index, source),
            AutomaticOwner::NestedDirectGlobals(ticket) => {
                !ticket.is_explicit_owned()
                    && ticket.matches(index, source)
                    && (!aot || validated.is_some_and(|v| v.selects_nested_at(index, source)))
            }
            _ => true,
        };
    if admitted && !matches!(automatic_owner, AutomaticOwner::None) {
        let package = source.kind == SourceKind::Package;
        return ModuleEnvironmentPlan {
            capabilities: ryupy_base::InstanceCapabilities {
                direct_globals: matches!(
                    automatic_owner,
                    AutomaticOwner::DirectGlobals | AutomaticOwner::NestedDirectGlobals(_)
                ) || matches!(automatic_owner,AutomaticOwner::ReceiverStar(ticket) if ticket.direct_globals()),
                owned_closure_reflection: matches!(
                    automatic_owner,
                    AutomaticOwner::NestedDirectGlobals(_)
                ),
                ordinary_name_handlers: true,
                relative_from_import: true,
                package_globals: package,
                aot_class_guards: aot && !package,
                ..Default::default()
            },
            execution: ModuleExecutionKind::InstanceGlobals,
            automatic: true,
            definition_issuer: if aot {
                automatic_owner.definition_issuer(index, source, validated)
            } else {
                None
            },
            nested_closure_source: matches!(
                automatic_owner,
                AutomaticOwner::NestedDirectGlobals(_)
            )
            .then_some(NestedClosureSource {
                index,
                source,
                witness: None,
            }),
            reason: if matches!(automatic_owner, AutomaticOwner::ReceiverStar(_)) {
                "ordinary-receiver-star"
            } else if matches!(automatic_owner, AutomaticOwner::StarPublisher(_)) {
                "ordinary-star-publisher"
            } else if matches!(automatic_owner, AutomaticOwner::NestedDirectGlobals(_)) {
                "ordinary-nested-direct-globals"
            } else if matches!(automatic_owner, AutomaticOwner::ReflectedNamespace(_)) {
                "ordinary-reflected-namespace"
            } else if matches!(automatic_owner, AutomaticOwner::RecoveredExecution) {
                "ordinary-recovery-may-reexecute"
            } else if matches!(automatic_owner, AutomaticOwner::CyclicExecution) {
                "ordinary-retained-during-failing-cycle"
            } else if matches!(automatic_owner, AutomaticOwner::EscapedExecution) {
                "ordinary-published-before-failure"
            } else if package {
                "owned-package-direct-globals"
            } else {
                "ordinary-direct-globals"
            }
            .into(),
        };
    }
    let ordered = session.experimental_instance_star_plan.as_deref();
    let ordinal = ordered.and_then(|names| {
        names
            .iter()
            .position(|n| crate::legacy_star::instance::source_name(n) == source.name)
    });
    let star_child = session.experimental_package_globals
        && !aot
        && (ordinal.is_some()
            || session.experimental_instance_star_source.as_ref() == Some(&source.name))
        && source.kind == SourceKind::ModuleFile;
    if admitted && (star_child || session.instance_modules.contains(&source.name)) {
        let package_globals = (session.experimental_package_globals
            && package_globals_allowed(session, source, aot))
            || (aot
                && session.native_aot_package
                && validated.is_some_and(|v| v.package_at(index, source)));
        let ordinary = source.kind == SourceKind::ModuleFile && !session.fixed_binding_build;
        return ModuleEnvironmentPlan {
            capabilities: ryupy_base::InstanceCapabilities {
                stable_star: if let Some(names) = ordered {
                    if let Some(index) = ordinal {
                        ryupy_base::StableStarRole::OrderedLeaf(index)
                    } else if package_globals {
                        ryupy_base::StableStarRole::OrderedOwner(names.len())
                    } else {
                        ryupy_base::StableStarRole::None
                    }
                } else if !session.experimental_instance_star_overlap {
                    ryupy_base::StableStarRole::None
                } else if star_child {
                    ryupy_base::StableStarRole::Leaf
                } else if package_globals
                    && !aot
                    && session
                        .experimental_instance_star_source
                        .as_deref()
                        .and_then(|name| name.rsplit_once('.'))
                        .is_some_and(|(p, _)| p == source.name)
                {
                    ryupy_base::StableStarRole::Owner
                } else {
                    ryupy_base::StableStarRole::None
                },
                package_globals,
                provider_namespace: false,
                entry_namespace: false,
                aot_class_guards: aot
                    && source.kind == SourceKind::ModuleFile
                    && !session.fixed_binding_build
                    && validated.is_some_and(|v| v.selects(index)),
                direct_globals: package_globals || (session.instance_direct_globals && ordinary),
                owned_closure_reflection: false,
                ordinary_name_handlers: package_globals || ordinary,
                relative_from_import: package_globals || ordinary,
            },
            execution: ModuleExecutionKind::InstanceGlobals,
            automatic: false,
            definition_issuer: None,
            nested_closure_source: None,
            reason: if star_child {
                "explicit-instance-star-source"
            } else {
                "explicit-instance"
            }
            .into(),
        };
    }
    // 令牌只证明来源；角色与完整Instance AST能力分别准入，不catch后重编或授新协议。
    let catalog_capabilities = ryupy_base::InstanceCapabilities {
        stable_star: Default::default(),
        package_globals: false,
        provider_namespace: false,
        entry_namespace: false,
        aot_class_guards: aot && validated.is_some_and(|v| v.selects(index)),
        direct_globals: false,
        owned_closure_reflection: false,
        ordinary_name_handlers: true,
        relative_from_import: true,
    };
    if (!aot || validated.is_some_and(|v| v.selects(index)))
        && (!session.fixed_binding_build || session.default_source_state.binding_catalog)
        && session.module_environment_policy != ModuleEnvironmentPolicy::ExplicitOnly
        && source.kind == SourceKind::ModuleFile
        && source.catalog.as_ref().is_some_and(|token| {
            token.authenticates(&source.resolved_source_path, source.text.as_bytes())
        })
        && ryupy_hir::has_defined_functions(&source.parsed)
        && ryupy_hir::instance_ast_supported(&source.parsed, catalog_capabilities)
    {
        return ModuleEnvironmentPlan {
            capabilities: catalog_capabilities,
            execution: ModuleExecutionKind::InstanceGlobals,
            automatic: true,
            definition_issuer: None,
            nested_closure_source: None,
            reason: "compiler-catalog-authenticated-source".into(),
        };
    }
    let boundary =
        if session.module_environment_policy != ModuleEnvironmentPolicy::OrdinaryDynamicPilot {
            Some("policy-disabled")
        } else if session.fixed_binding_build {
            Some("fixed-binding-build")
        } else if aot {
            Some("aot-not-migrated")
        } else if source.kind != SourceKind::ModuleFile {
            Some("entry-or-package")
        } else {
            None
        };
    let reason = if let Some(boundary) = boundary {
        boundary.to_owned()
    } else {
        match ordinary_dynamic_eligibility(&source.parsed) {
            OrdinaryDynamicEligibility::Eligible { functions } => {
                return ModuleEnvironmentPlan {
                    capabilities: Default::default(),
                    execution: ModuleExecutionKind::InstanceGlobals,
                    automatic: true,
                    definition_issuer: None,
                    nested_closure_source: None,
                    reason: format!("ordinary-dynamic-pilot:{functions}-functions"),
                };
            }
            boundary => format!("hir-boundary:{boundary:?}"),
        }
    };
    ModuleEnvironmentPlan {
        capabilities: Default::default(),
        execution: ModuleExecutionKind::LegacySingleton,
        automatic: false,
        definition_issuer: None,
        nested_closure_source: None,
        reason,
    }
}

/// 本次真实编译计划的可序列化审计事实；不靠重扫Python猜测入选数量。
#[derive(Debug, Clone, serde::Serialize)]
pub struct ModuleEnvironmentDecision {
    pub candidate: bool,
    pub hard: bool,
    pub catalog_authenticated: bool,
    pub module: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub resource_discovery: Option<crate::modules::ResourceDiscovery>,
    pub execution: String,
    pub reason: String,
    pub compiled: bool,
    pub relative_from_import: bool,
    pub ordinary_name_handlers: bool,
    #[serde(skip_serializing_if = "direct_globals_disabled")]
    pub direct_globals: bool,
    #[serde(skip_serializing_if = "direct_globals_disabled")]
    pub provider_namespace: bool,
    #[serde(skip_serializing_if = "direct_globals_disabled")]
    pub package_globals: bool,
}
pub(crate) fn record(
    session: &mut Session,
    sources: &[SourceModule],
    plans: &[ModuleEnvironmentPlan],
) {
    session.module_environment_report = sources
        .iter()
        .zip(plans)
        .map(|(source, plan)| ModuleEnvironmentDecision {
            candidate: source.candidate,
            hard: source.hard,
            catalog_authenticated: source.catalog.as_ref().is_some_and(|token| {
                token.authenticates(&source.resolved_source_path, source.text.as_bytes())
            }),
            module: source.name.clone(),
            resource_discovery: source.resource_discovery.clone(),
            execution: format!("{:?}", plan.execution),
            reason: plan.reason.clone(),
            compiled: false,
            relative_from_import: plan.capabilities.relative_from_import,
            ordinary_name_handlers: plan.capabilities.ordinary_name_handlers,
            direct_globals: plan.capabilities.direct_globals,
            provider_namespace: plan.capabilities.provider_namespace,
            package_globals: plan.capabilities.package_globals,
        })
        .collect();
}
impl Session {
    /// 普通JIT无交付manifest；此报告独立记录构建策略/选择，不冒称运行或AOT证明。
    pub fn module_environment_report_json(&self) -> Result<Vec<u8>, serde_json::Error> {
        serde_json::to_vec_pretty(&serde_json::json!({
            "compiled_feature": cfg!(feature = "ordinary-dynamic-module-pilot"),
            "session_policy": self.module_environment_policy.identity(),
            "modules": self.module_environment_report,
        }))
    }
}

// 默认报告保持原字段集合，只有显式新增能力才发布新键。
fn direct_globals_disabled(value: &bool) -> bool {
    !*value
}

#[cfg(test)]
#[path = "definition_issuer_tests.rs"]
mod definition_issuer_tests;
