//! HIR（High-level IR）：去糖后的、名字已解析的 Python 子集。
//!
//! 与 AST 的区别：
//! - 名字已解析：变量引用是 [`LocalId`] / [`FuncId`] / [`Builtin`]，不再是字符串。
//! - 语法糖已展开：`x += 1` → `x = x + 1`；`for i in range(..)` → [`StmtKind::ForRange`]；
//!   `elif` → 嵌套 `If`；`a and b and c` → 嵌套二元 `BoolOp`。
//! - 顶层语句被收拢进隐式入口函数 [`Module::main`]，后续编译为 CIL 的 `Main`。
//!
//! 数据布局采用 rust-analyzer 风格：每个函数体一组 arena，节点之间用 `Idx` 引用，
//! 避免生命周期在各层之间传染。

mod annotation_format;
mod annotation_stmts;
pub use annotation_stmts::has_eager_module_annotations;
mod assign_target;
mod async_for;
#[cfg(test)]
mod async_for_tests;
mod aug_assign;
mod await_context;
mod expr_types;
mod fstring;
#[cfg(test)]
mod ordinary_annotation_tests;
pub use await_context::AwaitContext;
mod chain_assign;
pub mod class;
mod class_bases;
mod class_hir;
mod closures;
mod closures_decl;
mod closures_find;
mod closures_lower;
mod closures_walk;
mod comparisons;
mod comprehension_ast;
mod comprehensions;
mod control_flow;
mod debug_constant;
mod decorators;
mod definition_metadata;
mod enum_class;
mod exception_imports;
mod exception_targets;
mod handler_semantics;
mod static_exec;
pub use handler_semantics::HandlerSemantics;
pub mod expr;
mod function_definition;
mod function_exception_imports;
pub use function_definition::{DefinitionInfo, mark_owned_closure_sites};
#[cfg(test)]
mod function_definition_tests;
mod future_imports;
mod generator_scan;
mod hir;
pub mod imports;
mod legacy_package_guard;
pub mod legacy_star;
mod lexical_class_lower;
mod lexical_class_registry;
mod lexical_private;
pub mod lower;
mod lower_fn;
mod lower_stmt_helpers;
mod named_local;
mod named_module;
#[cfg(feature = "native-class-private")]
mod private_names;
pub use lexical_class_lower::LexicalBinding;
pub use lexical_class_registry::LexicalClassDefinition;
#[cfg(test)]
mod lexical_private_tests;
mod lower_stmts;
mod module_definition_bindings;
mod module_deletions;
pub use module_deletions::uses_deleted_builtin_fallback;
mod module_definitions;
mod module_vars;
mod native_bases;
pub mod operator;
pub mod pretty;
mod scope;
mod source_lines;
mod typed_dict;
mod with;

pub use hir::*;
pub use lower::{lower_module, lower_module_with_native_exceptions, lower_module_with_stars};

#[cfg(test)]
mod lower_tests;

#[cfg(test)]
mod exception_imports_tests;

#[cfg(test)]
mod native_bases_tests;

#[cfg(test)]
mod enum_class_tests;

#[cfg(test)]
mod annotation_tests;

mod sequence_target;

mod abc_bases;
mod aot_view_layout;
mod linked_diamond;
pub use aot_view_layout::candidates as aot_view_layout_candidates;
mod ordinary_mi;
pub use linked_diamond::{
    LinkedCachedSite, LinkedCombinedPlan, LinkedPropertyAlias, LinkedPropertyPlan,
    LinkedPropertyUpdate, LinkedSetterSite, ORDINARY_GRAPH_BASE_LIMIT, declared_slot_candidates,
    entry_local_graph_candidates, linked_cached_aliases, linked_combined_protocol_sites,
    linked_graph_candidates, linked_ordinary_candidates, linked_property_sites,
    linked_qualified_base_sites, linked_setter_sites, static_linked_candidates,
};
mod sibling_diamond;
pub use ordinary_mi::{aot_abc_candidates, native_view_candidates};
pub use sibling_diamond::aot_sibling_candidates;
mod runtime_bases;

mod unresolved_globals;

mod imports_lower;

#[cfg(test)]
mod function_exception_import_tests;
#[cfg(test)]
mod function_import_tests;

mod integer_literal;

#[cfg(test)]
mod typed_dict_tests;

mod class_body;
mod class_generator;
#[cfg(test)]
mod class_if_tests;
mod class_scope;
mod pretty_class;

#[cfg(test)]
mod flag_tests;

#[cfg(test)]
mod module_location_tests;

#[cfg(test)]
mod string_class_publication_tests;

#[cfg(test)]
mod module_function_binding_tests;

#[cfg(test)]
mod dynamic_except_tests;

mod function_locals;

#[cfg(test)]
mod function_locals_tests;

#[cfg(test)]
mod instance_globals_tests;

mod instance_aot;
mod instance_aot_lambda;
#[cfg(test)]
mod instance_aot_tests;
#[doc(hidden)]
pub mod instance_factory;
mod instance_globals;
mod provider_namespace;
pub use provider_namespace::{provider_namespace_capabilities, validate_provider_namespace_aot};
mod stock_entry;
mod stock_thin;
pub use instance_aot::{
    validate_instance_aot, validate_instance_aot_direct_globals,
    validate_instance_aot_inspect_profile, validate_instance_aot_nested_direct_globals,
    validate_instance_aot_owned_closures, validate_instance_factory_aot,
    validate_package_aot_direct_globals,
};
pub use stock_entry::{stock_entry_capabilities, stock_entry_supported};
mod ordinary_dynamic;
pub use ordinary_dynamic::{
    OrdinaryDynamicEligibility, has_defined_functions, instance_ast_supported,
    ordinary_dynamic_eligibility,
};
#[cfg(test)]
mod ordinary_dynamic_tests;

#[cfg(test)]
mod module_delete_tests;

#[cfg(test)]
mod class_cell_tests;
#[cfg(test)]
mod lexical_super_tests;

#[cfg(test)]
mod lexical_class_tests;

#[cfg(test)]
mod lexical_class_boundary_tests;

#[cfg(test)]
mod direct_globals_tests;

mod direct_globals;
pub use direct_globals::{
    ReceiverStarRequest, ReceiverStarSite, ordinary_direct_globals_required,
    ordinary_nested_direct_globals_required, ordinary_receiver_star_request,
    ordinary_receiver_star_sites, package_direct_globals_required,
};

#[cfg(test)]
mod coroutine_tests;

mod escaping_initialization;
pub use escaping_initialization::published_before_raise;

mod cycle_escape;
pub use cycle_escape::{imports_before_raise, retains_active_origin};

mod instance_dictionary_demand;
mod reflection_demand;
pub use reflection_demand::{
    NamespaceDemand, has_direct_reflectable_definition, namespace_demands,
};
mod reentry_relay;
pub use reentry_relay::{declarations_only, transparent_import_target};
mod recoverable_imports;
pub use recoverable_imports::{potential_reentry, recoverable_imports};
