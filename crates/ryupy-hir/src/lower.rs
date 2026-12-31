//! AST → HIR 降级。
//!
//! 流程：
//! 1. **收集**：遍历模块顶层，为每个 `def` / `class` 分配 `FuncId` / `ClassId`，填入 [`GlobalScope`]。
//!    同时创建隐式 `main` 函数。
//! 2. **降级**：逐个函数体
//!    - 用 [`collect_assigned_names`] 预扫描，建立 [`FunctionScope`]；
//!    - 把参数分配为 `Local { is_param: true }`；
//!    - 递归降级语句与表达式，同时完成去糖（见 crate 文档）。
//!
//! 不支持的语法一律报诊断（错误码 `E01xx`）并产出 `ExprKind::Missing` / 跳过语句，
//! **不要 panic**——这样一次编译能报出尽可能多的错误。

use la_arena::Arena;
use rustc_hash::FxHashMap;
use ryupy_base::{Diagnostic, FileId, Ranged, Span};
use ryupy_syntax::ParsedModule;
use ryupy_syntax::ast;

use crate::expr::ExprLowerCtx;
use crate::hir::{
    Body, ExprId, Function, FunctionKind, Module, ModuleInfo, ModuleVar, ModuleVarId, Name, Stmt,
    StmtKind,
};
use crate::lower_fn::{FnSource, LowerArgs, lower_function_body};
use crate::scope::{FunctionScope, GlobalScope, Resolution};

#[path = "lower_context.rs"]
mod context;
#[path = "script_package.rs"]
mod script_package;
pub(crate) use context::{StmtLowerCtx, lower_default_expr};
#[path = "lower_entry.rs"]
mod entry;
pub use entry::{
    lower_legacy_source, lower_module, lower_module_with_native_exceptions,
    lower_module_with_stars, lower_with_sites,
};

#[cfg(feature = "native-forward")]
pub use entry::ForwardSites;

#[doc(hidden)]
#[allow(clippy::too_many_arguments)]
pub fn lower_with_factory(
    direct: Option<crate::instance_factory::Site<'_>>,
    #[cfg(feature = "native-forward")] forward_sites: Option<ForwardSites>,
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
    leaves: &crate::legacy_star::Leaves,
    package_key_guards: bool,
) -> (Module, Vec<Diagnostic>) {
    lower_with_file_role(
        direct,
        #[cfg(feature = "native-forward")]
        forward_sites,
        parsed,
        info,
        source,
        native_exceptions,
        leaves,
        package_key_guards,
        false,
        false,
        false,
    )
}

#[doc(hidden)]
#[allow(clippy::too_many_arguments)]
pub fn lower_with_file_role(
    direct: Option<crate::instance_factory::Site<'_>>,
    #[cfg(feature = "native-forward")] forward_sites: Option<ForwardSites>,
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
    leaves: &crate::legacy_star::Leaves,
    package_key_guards: bool,
    native_script: bool,
    ordinary_module_annotations: bool,
    ordinary_flow_alias_role: bool,
) -> (Module, Vec<Diagnostic>) {
    lower_with_package_flow_role(
        direct,
        #[cfg(feature = "native-forward")]
        forward_sites,
        parsed,
        info,
        source,
        native_exceptions,
        leaves,
        package_key_guards,
        native_script,
        ordinary_module_annotations,
        ordinary_flow_alias_role,
        &[],
    )
}

#[doc(hidden)]
#[allow(clippy::too_many_arguments)]
pub fn lower_with_package_flow_role(
    direct: Option<crate::instance_factory::Site<'_>>,
    #[cfg(feature = "native-forward")] forward_sites: Option<ForwardSites>,
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
    leaves: &crate::legacy_star::Leaves,
    package_key_guards: bool,
    native_script: bool,
    ordinary_module_annotations: bool,
    ordinary_flow_alias_role: bool,
    package_flow_edges: &[crate::legacy_star::PackageFlowEdge],
) -> (Module, Vec<Diagnostic>) {
    lower_with_receiver_star_sites(
        direct,
        #[cfg(feature = "native-forward")]
        forward_sites,
        parsed,
        info,
        source,
        native_exceptions,
        leaves,
        package_key_guards,
        native_script,
        ordinary_module_annotations,
        ordinary_flow_alias_role,
        package_flow_edges,
        &[],
    )
}

#[doc(hidden)]
#[allow(clippy::too_many_arguments)]
pub fn lower_with_receiver_star_sites(
    direct: Option<crate::instance_factory::Site<'_>>,
    #[cfg(feature = "native-forward")] forward_sites: Option<ForwardSites>,
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
    leaves: &crate::legacy_star::Leaves,
    package_key_guards: bool,
    native_script: bool,
    ordinary_module_annotations: bool,
    ordinary_flow_alias_role: bool,
    package_flow_edges: &[crate::legacy_star::PackageFlowEdge],
    receiver_sites: &[crate::ReceiverStarSite],
) -> (Module, Vec<Diagnostic>) {
    let script_package = native_script
        && !info.instance_globals
        && !info.foreign_class_construction
        && info.name == "__main__"
        && info.package.is_empty()
        && script_package::demanded(parsed);
    #[cfg(feature = "native-forward")]
    let needs_forward_sites = forward_sites.is_some();
    let ordinary_docstring_profile = direct.is_none()
        && !info.instance_globals
        && !info.foreign_class_construction
        && !info.stock_thin_functions
        && !info.introspection_profile
        && info.instance_capabilities == Default::default();
    #[cfg(feature = "native-forward")]
    let ordinary_docstring_profile = ordinary_docstring_profile && !needs_forward_sites;
    if let Some(rejected) =
        entry::reject_instance_profile(direct, parsed, info, source, native_exceptions)
    {
        return rejected;
    }
    let mut diagnostics = crate::lexical_private::validate(parsed.file, &parsed.module.body);
    crate::debug_constant::validate(parsed.file, &parsed.module.body, &mut diagnostics);
    crate::future_imports::validate(&parsed.module.body, parsed.file, &mut diagnostics);
    #[cfg(feature = "native-class-private")]
    let private_tree = (!info.instance_globals
        // Ruff 会先做 NFKC；源码的第二个下划线可以不是 ASCII。
        && (!source.is_ascii() || source.contains("__"))
        && crate::module_definitions::definitions(&parsed.module.body)
            .into_iter()
            .any(|stmt| matches!(stmt, ast::Stmt::ClassDef(_))))
    .then(|| crate::private_names::rewrite(parsed, &mut diagnostics));
    #[cfg(feature = "native-class-private")]
    let parsed = private_tree.as_ref().unwrap_or(parsed);
    let line_starts = crate::source_lines::line_starts(source);
    let mut functions = Arena::default();
    let mut classes = Arena::default();
    let requested_annotated_flow = leaves
        .get(&info.name)
        .is_some_and(|p| p.own_eager_annotations);
    let mut global_scope = GlobalScope {
        #[cfg(feature = "native-forward")]
        forward_sites,
        source_text: source.to_owned(),
        package_key_guards: package_key_guards
            && info.resolve_file_at_runtime
            && !info.instance_globals
            && !info.stock_thin_functions
            && !info.foreign_class_construction
            && !info.instance_capabilities.provider_namespace
            && !info.package.is_empty()
            && info.name == info.package,
        ordinary_flow_alias_role: ordinary_flow_alias_role
            && info.resolve_file_at_runtime
            && !info.instance_globals
            && !info.foreign_class_construction
            && !info.stock_thin_functions
            && !info.introspection_profile
            && info.instance_capabilities == Default::default()
            && (info.package.is_empty() || info.name != info.package)
            && !crate::future_imports::annotations(&parsed.module.body),
        package_flow_alias_sites: if package_key_guards
            && info.resolve_file_at_runtime
            && !info.instance_globals
            && !info.foreign_class_construction
            && !info.stock_thin_functions
            && !info.introspection_profile
            && info.instance_capabilities == Default::default()
            && !info.package.is_empty()
            && info.name == info.package
            && !leaves.contains_key(&info.name)
            && !crate::future_imports::annotations(&parsed.module.body)
        {
            package_flow_edges.iter().map(|site| site.range).collect()
        } else {
            Default::default()
        },
        ordinary_module_annotations: ordinary_module_annotations
            && info.resolve_file_at_runtime
            && !info.instance_globals
            && !info.foreign_class_construction
            && !info.stock_thin_functions
            && !info.instance_capabilities.provider_namespace
            && crate::annotation_stmts::has_eager_module_annotations(parsed)
            && (requested_annotated_flow
                || (!leaves.contains_key(&info.name)
                    && crate::legacy_star::edges(parsed, &info.package)
                        .next()
                        .is_none())),
        receiver_star_sites: if info.instance_globals
            && info.package.is_empty()
            && !info.foreign_class_construction
            && !info.stock_thin_functions
            && !info.instance_capabilities.provider_namespace
            && !receiver_sites.is_empty()
            && crate::ordinary_receiver_star_request(parsed).is_some_and(|request| {
                request.sites() == receiver_sites
                    && request.direct_globals() == info.instance_capabilities.direct_globals
            }) {
            receiver_sites
                .iter()
                .map(|s| (s.range(), s.clone()))
                .collect()
        } else {
            Default::default()
        },
        instance_globals: info.instance_globals,
        provider_namespace: info.instance_capabilities.provider_namespace,
        foreign_class_construction: info.foreign_class_construction,
        deleted_names: crate::module_deletions::collect(&parsed.module.body),
        postponed_annotations: crate::future_imports::annotations(&parsed.module.body),
        native_exception_modules: native_exceptions
            .iter()
            .map(|name| (*name).to_owned())
            .collect(),
        exception_imports: crate::exception_imports::collect(
            &parsed.module.body,
            native_exceptions,
        ),
        dataclass_markers: if info.instance_capabilities.provider_namespace {
            Default::default()
        } else {
            crate::decorators::dataclass_markers(&parsed.module.body)
        },
        ..GlobalScope::default()
    };

    if requested_annotated_flow && !global_scope.ordinary_module_annotations {
        diagnostics.push(
            Diagnostic::error(
                Span::new(parsed.file, parsed.module.range),
                "星号急切注解来源缺少真实普通模块权限",
            )
            .with_code("E0100"),
        );
    }

    crate::decorators::validate_mutable_markers(
        &parsed.module.body,
        &global_scope.dataclass_markers,
        parsed.file,
        &mut diagnostics,
    );

    // 只在独立普通无星号模块中接通真实文档槽。已有受保护绑定、定义与删除仍走旧路。
    let doc_name = Name::from("__doc__");
    let ordinary_docstring = ordinary_docstring_profile
        && leaves.is_empty()
        && receiver_sites.is_empty()
        && package_flow_edges.is_empty()
        && !ordinary_flow_alias_role
        && crate::legacy_star::edges(parsed, &info.package)
            .next()
            .is_none()
        && !global_scope.deleted_names.contains(&doc_name)
        && !global_scope.exception_imports.contains_key(&doc_name)
        && !crate::closures_find::collect_def_names(&parsed.module.body).contains(&doc_name)
        && !crate::imports::collect_imports(&parsed.module.body, &info.package)
            .iter()
            .any(|request| request.bind == "__doc__" && request.name.as_deref() != Some("__doc__"));

    // 模块级变量与导入绑定（M2.7）：见 module_vars.rs。
    let (mut vars, mut module_var_ids) = crate::module_vars::collect_module_vars(
        parsed,
        info,
        &global_scope.deleted_names,
        global_scope.ordinary_module_annotations,
    );
    if ordinary_docstring {
        crate::module_vars::reserve_ordinary_docstring(parsed, &mut vars, &mut module_var_ids);
    }
    if script_package {
        let var = module_var_ids[&Name::from("__package__")];
        // 外部属性赋值也可替换该键，不能把空值/字符串固化成静态类型。
        vars[var].annotation = Some(crate::TypeRef::Runtime);
    }
    crate::legacy_star::register(
        parsed,
        info,
        leaves,
        &mut global_scope,
        &mut vars,
        &mut module_var_ids,
    );
    crate::named_module::register(
        parsed,
        info,
        &mut global_scope,
        &mut vars,
        &mut module_var_ids,
    );
    crate::module_deletions::validate_default_builtins(
        &vars,
        info.instance_globals,
        parsed.file,
        &mut diagnostics,
    );

    crate::typed_dict::register(parsed, info, native_exceptions, &mut global_scope);

    // 第一遍：收集所有顶层 class 与 def，支持前向引用。
    //
    // 类体的方法也是普通函数：这里先把它们全部分配 FuncId，函数体内可以互相前向
    // 引用（通过 `self.other()` 在运行时查找），也保证类体属性表达式与方法体在
    // 同一轮之后统一降级。
    // 在任何函数体/default降级前统一公开绑定；内部FuncId登记并不等于执行def。
    crate::module_definition_bindings::register(
        parsed,
        &info.package,
        &mut global_scope,
        &mut vars,
        &mut module_var_ids,
    );
    crate::module_definition_bindings::register_control_publication(
        parsed,
        info,
        &mut global_scope,
        &mut vars,
        &mut module_var_ids,
    );
    let mut definition_functions = FxHashMap::default();
    let mut definition_classes = FxHashMap::default();
    let mut raw_classes = Vec::new();
    let mut user_funcs: Vec<(&ast::StmtFunctionDef, crate::hir::FuncId)> = Vec::new();
    let mut top_classes: Vec<crate::hir::ClassId> = Vec::new();
    let mut top_functions: Vec<crate::hir::FuncId> = Vec::new();
    for stmt in crate::module_definitions::definitions(&parsed.module.body) {
        match stmt {
            ast::Stmt::ClassDef(cls_def) => {
                let name = Name::from(cls_def.name.as_str());
                if global_scope.names.contains_key(&name)
                    && (!global_scope.dynamic_names.contains(&name)
                        || global_scope.delete_only_definitions.contains(&name))
                {
                    diagnostics.push(
                        Diagnostic::error(
                            Span::new(parsed.file, cls_def.name.range()),
                            format!("重复定义名字 `{name}`"),
                        )
                        .with_code("E0102")
                        .with_primary_label("该名字已在模块中定义"),
                    );
                }
                let cls_id = classes.alloc(crate::hir::Class {
                    lexical: None,
                    materialize_instance_dictionary: false,
                    ordinary_control_publication: false,
                    has_class_cell: false,
                    name: name.clone(),
                    base: None,
                    ordinary_mi_bases: None,
                    #[cfg(feature = "native-type-factory")]
                    owned_type: false,
                    #[cfg(feature = "native-type-factory")]
                    factory_meta: None,
                    deferred_runtime_base: false,
                    #[cfg(feature = "native-int-subclass")]
                    int_subclass: false,
                    dataclass_template: None,
                    fields: Vec::new(),
                    has_annotations: false,
                    declared_fields: Vec::new(),
                    enum_members: None,
                    body: Vec::new(),
                    frozen: false,
                    is_dataclass: false,
                    runtime_dataclass: false,
                    is_exception: false,
                    range: cls_def.range(),
                    decorators: Vec::new(),
                    decorated_binding: global_scope
                        .dynamic_names
                        .contains(&name)
                        .then(|| module_var_ids.get(&name).copied())
                        .flatten(),
                });
                if crate::decorators::has_runtime_class_decorators(
                    cls_def,
                    &global_scope.dataclass_markers,
                ) {
                    global_scope.dynamic_names.insert(name.clone());
                }
                global_scope.names.insert(name, Resolution::Class(cls_id));
                definition_classes.insert(cls_def.range, cls_id);
                top_classes.push(cls_id);

                let mut methods = Vec::new();
                for fn_def in crate::class_body::methods(&cls_def.body) {
                    let method_name = Name::from(fn_def.name.as_str());
                    let func_id = functions.alloc(crate::hir::Function {
                        is_comprehension: false,
                        definition: None,
                        name: method_name.clone(),
                        kind: crate::hir::FunctionKind::User,
                        params: Vec::new(),
                        ret: None,
                        body: Body::default(),
                        range: fn_def.range(),
                        closure: Default::default(),
                        is_generator: false,
                        is_coroutine: false,
                        is_async_generator: false,
                        docstring: None,
                        annotation_values: Vec::new(),
                    });
                    #[cfg(feature = "native-class-private")]
                    let method_name = if info.instance_globals {
                        method_name
                    } else {
                        crate::private_names::binding(cls_def.name.as_str(), method_name)
                    };
                    methods.push(crate::class::MethodSlot {
                        name: method_name,
                        func: func_id,
                        range: fn_def.range(),
                    });
                    user_funcs.push((fn_def, func_id));
                }
                raw_classes.push((cls_def, cls_id, methods));
            }
            ast::Stmt::FunctionDef(fn_def) => {
                let name = Name::from(fn_def.name.as_str());
                if global_scope.names.contains_key(&name)
                    && (!global_scope.dynamic_names.contains(&name)
                        || global_scope.delete_only_definitions.contains(&name))
                {
                    diagnostics.push(
                        Diagnostic::error(
                            Span::new(parsed.file, fn_def.name.range()),
                            format!("重复定义名字 `{name}`"),
                        )
                        .with_code("E0102")
                        .with_primary_label("该名字已在模块中定义"),
                    );
                }
                let func_id = functions.alloc(Function {
                    is_comprehension: false,
                    definition: None,
                    name: name.clone(),
                    kind: FunctionKind::User,
                    params: Vec::new(),
                    ret: None,
                    body: Body::default(),
                    range: fn_def.range(),
                    closure: Default::default(),
                    is_generator: false,
                    is_coroutine: false,
                    is_async_generator: false,
                    docstring: None,
                    annotation_values: Vec::new(),
                });
                if !fn_def.decorator_list.is_empty() {
                    global_scope.dynamic_names.insert(name.clone());
                }
                global_scope.names.insert(name, Resolution::Func(func_id));
                definition_functions.insert(fn_def.range, func_id);
                top_functions.push(func_id);
                user_funcs.push((fn_def, func_id));
            }
            _ => {}
        }
    }

    // 分配 main 入口函数
    let main_id = functions.alloc(Function {
        is_comprehension: false,
        definition: None,
        name: "main".into(),
        kind: FunctionKind::ModuleMain,
        params: Vec::new(),
        ret: None,
        body: Body::default(),
        range: parsed.module.range,
        closure: Default::default(),
        is_generator: false,
        is_coroutine: false,
        is_async_generator: false,
        docstring: None,
        annotation_values: Vec::new(),
    });

    // M3.0：闭包作用域分析——发现嵌套 def / lambda 并计算 free / cell 变量。
    // 必须在降级任何函数体之前完成：名字解析（Free / cell）和 lambda 表达式
    // 都依赖它的登记表；新类模板同时明确每个表达式arena的真实owner。
    let analysis = crate::lexical_class_registry::analyze(
        parsed,
        &mut functions,
        &mut classes,
        main_id,
        info.instance_globals.then_some(&definition_classes),
        &definition_classes,
        &global_scope,
        &line_starts,
        &mut diagnostics,
    );
    let mut nested_defaults = crate::definition_metadata::DefinitionMetadata::default();

    let mut main_body = Body::default();

    let mut class_scopes = FxHashMap::default();

    // 解析所有类：基类必须已经解析过，因此这里保持源码顺序。
    // 类体属性表达式降级到 main_body，由 MIR 在 `class` 语句位置求值。
    for (cls_def, cls_id, methods) in raw_classes {
        if let Some(mut parsed_cls) = crate::class::parse_class_def(
            cls_def,
            &line_starts,
            parsed.file,
            &global_scope,
            &classes,
            &methods,
            &module_var_ids,
            &analysis.nested_funcs,
            &mut nested_defaults,
            &mut class_scopes,
            &mut main_body,
            &mut diagnostics,
        ) {
            parsed_cls.has_class_cell = analysis
                .infos
                .values()
                .any(|info| info.class_cell == Some(cls_id));
            if parsed_cls.has_class_cell && parsed_cls.dataclass_template.is_some() {
                diagnostics.push(crate::class::unsupported_class_statement(
                    parsed.file,
                    cls_def.range(),
                    "带 __class__ cell 的插槽模板",
                ));
            }
            classes[cls_id] = parsed_cls;
        }
    }

    // 第二遍：降级各个用户函数体（含类方法与嵌套函数 / lambda）。
    // 顶层函数先降级、嵌套函数按发现顺序降级——保证父作用域的嵌套 def 语句
    // （在父函数体降级时触发默认值求值）先于子函数体处理。
    let mut all_default_exprs = Vec::new();
    let mut lower_one = |func_id: crate::hir::FuncId,
                         source: FnSource<'_>,
                         functions: &mut Arena<Function>,
                         diagnostics: &mut Vec<Diagnostic>| {
        lower_function_body(LowerArgs {
            file: parsed.file,
            package: &info.package,
            source,
            func_id,
            ordinary_generator_named_owners: (!info.instance_globals
                && !info.foreign_class_construction
                && !info.stock_thin_functions
                && !info.introspection_profile
                && info.instance_capabilities == Default::default())
            .then_some(top_functions.as_slice()),
            class_names: class_scopes.get(&func_id),
            functions,
            global_scope: &global_scope,
            module_vars: &module_var_ids,
            vars: &mut vars,
            classes: &classes,
            analysis: &analysis,
            nested_defaults: &mut nested_defaults,
            all_default_exprs: &mut all_default_exprs,
            main_body: &mut main_body,
            line_starts: &line_starts,
            diagnostics,
        });
    };
    for (fn_def, func_id) in &user_funcs {
        lower_one(
            *func_id,
            FnSource::Def(fn_def),
            &mut functions,
            &mut diagnostics,
        );
    }
    for (func_id, range) in &analysis.nested_order {
        let Some(node) = crate::closures_find::find_nested_ast(&parsed.module.body, *range) else {
            diagnostics.push(
                Diagnostic::error(Span::new(parsed.file, *range), "内部错误：嵌套函数节点丢失")
                    .with_code("E0101")
                    .with_primary_label("闭包分析登记的 AST 位置在降级时找不到"),
            );
            continue;
        };
        match node {
            crate::closures_find::NestedAst::Comprehension(comp) => {
                lower_one(
                    *func_id,
                    FnSource::Comprehension(comp),
                    &mut functions,
                    &mut diagnostics,
                );
            }
            crate::closures_find::NestedAst::Def(fn_def) => {
                lower_one(
                    *func_id,
                    FnSource::Def(fn_def),
                    &mut functions,
                    &mut diagnostics,
                );
            }
            crate::closures_find::NestedAst::Lambda(lambda) => {
                lower_one(
                    *func_id,
                    FnSource::Lambda(lambda),
                    &mut functions,
                    &mut diagnostics,
                );
            }
        }
    }

    // 降级 main 函数（模块顶层非 FunctionDef 语句）
    let mut main_scope = FunctionScope::default();
    let mut main_lower_ctx = StmtLowerCtx {
        file: parsed.file,
        diagnostics: &mut diagnostics,
        global_scope: &global_scope,
        func_scope: &mut main_scope,
        module_vars: &module_var_ids,
        vars: &mut vars,
        module_scope: true,
        lexical_owner: crate::lexical_class_lower::Owner::Ordinary,
        allow_local_delete: false,
        allow_cell_delete: false,
        direct_stmt_index: 0,
        package: &info.package,
        classes: &classes,
        nested_funcs: &analysis.nested_funcs,
        nested_defaults: &mut nested_defaults,
        body: &mut main_body,
        loop_depth: 0,
        handler_depth: 0,
        line_starts: &line_starts,
    };
    // `__name__` / `__package__` / `__file__` 在模块代码执行前写入。
    main_lower_ctx.emit_special_module_vars(info, parsed.module.range, script_package);
    if ordinary_docstring {
        main_lower_ctx.emit_ordinary_docstring_default(parsed.module.range);
    }
    if (global_scope.postponed_annotations
        || global_scope.provider_namespace
        || global_scope.ordinary_module_annotations)
        && crate::annotation_stmts::has_module_annotations(&parsed.module.body)
    {
        main_lower_ctx.setup_annotations(parsed.module.range);
    }
    for (index, stmt) in parsed.module.body.iter().enumerate() {
        if index == 0 && main_lower_ctx.lower_module_docstring(stmt, ordinary_docstring) {
            continue;
        }
        match stmt {
            // 静态def只初始化默认值；公开动态def必须在定义成功后才发布新函数对象。
            ast::Stmt::FunctionDef(fn_def) => {
                let name = Name::from(fn_def.name.as_str());
                if let Some(func_id) = definition_functions.get(&fn_def.range) {
                    if !global_scope.dynamic_names.contains(&name) {
                        main_lower_ctx.lower_function_defaults(*func_id, fn_def.range());
                    } else if let Some(&var) = module_var_ids.get(&name) {
                        let decorators = fn_def
                            .decorator_list
                            .iter()
                            .map(|decorator| main_lower_ctx.lower_expr(&decorator.expression))
                            .collect();
                        let stmt = main_lower_ctx.body.stmts.alloc(Stmt {
                            kind: StmtKind::DecoratedDef {
                                func: *func_id,
                                target: crate::hir::AssignTarget::ModuleVar(var),
                                decorators,
                            },
                            range: fn_def.range(),
                            line: main_lower_ctx.line_of(fn_def.range.start().to_usize()),
                        });
                        main_lower_ctx.body.root.push(stmt);
                    }
                }
            }
            ast::Stmt::ClassDef(cls_def) => {
                if let Some(cls_id) = definition_classes.get(&cls_def.range) {
                    main_lower_ctx.lower_class_def(*cls_id, cls_def.range());
                }
            }
            ast::Stmt::Import(_) | ast::Stmt::ImportFrom(_) => {
                main_lower_ctx.lower_import_to_root(stmt);
            }
            _ => main_lower_ctx.lower_stmt_to_root(stmt),
        }
    }
    functions[main_id].body = main_body;
    functions[main_id].closure = analysis.infos[&main_id].clone();

    // 回填嵌套函数（def / lambda）的默认值：它们在外层作用域的定义位置求值
    //（见 lower_nested_def 与 lower_lambda）。main 降级也会产生新的登记
    //（模块顶层的 lambda），因此回填必须在 main 降级之后。
    for (func_id, defaults) in &nested_defaults.defaults {
        for (index, expr) in defaults.iter().enumerate() {
            if let Some(expr) = expr {
                functions[*func_id].params[index].default = Some(*expr);
            }
        }
    }

    crate::lexical_class_lower::apply(&mut classes, &mut nested_defaults);
    for (func_id, annotations) in nested_defaults.annotations {
        functions[func_id].annotation_values = annotations;
    }

    let mut module = Module {
        native_fromlist_targets: Default::default(),
        linked_class_sites: Default::default(),
        hard_named_sites: Default::default(),
        legacy_facade: leaves.get(&info.name).is_some_and(|p| p.facade),
        legacy_star_flow: leaves.get(&info.name).is_some_and(|p| p.flow),
        legacy_hidden_flow: leaves.get(&info.name).is_some_and(|p| p.hidden_flow),
        legacy_annotation_flow: leaves.get(&info.name).is_some_and(|p| p.annotation_flow),
        legacy_deleted_exports: leaves
            .get(&info.name)
            .filter(|p| p.deletion_flow)
            .map(|p| p.deleted_public.clone())
            .unwrap_or_default(),
        star_deletion_flow_sources: leaves
            .iter()
            .filter(|(_, p)| p.deletion_flow)
            .map(|(n, _)| n.clone())
            .collect(),
        flow_alias_slots: global_scope.flow_alias_slots.clone(),
        package_flow_alias_sites: global_scope.package_flow_alias_sites.clone(),
        receiver_star_sites: global_scope.receiver_star_sites.clone(),
        star_annotation_flow_sources: leaves
            .iter()
            .filter(|(_, p)| p.annotation_flow)
            .map(|(n, _)| n.clone())
            .collect(),
        star_hidden_flow_sources: leaves
            .iter()
            .filter(|(_, p)| p.hidden_flow)
            .map(|(n, _)| n.clone())
            .collect(),
        star_flow_sources: leaves
            .iter()
            .filter(|(_, p)| p.flow)
            .map(|(n, _)| n.clone())
            .collect(),
        protected_exports: crate::exception_imports::protected_names(
            &global_scope.exception_imports,
        ),
        file: parsed.file,
        source_name: info.file.clone(),
        info: info.clone(),
        functions,
        classes,
        vars,
        top_functions,
        top_classes,
        main: main_id,
        default_exprs: all_default_exprs,
    };

    // await 的合法位置由 HIR 函数身份决定，不能让普通函数留下暂停边。
    for (_, function) in module.functions.iter() {
        if function.is_async_generator && info.introspection_profile {
            diagnostics.push(
                Diagnostic::error(
                    Span::new(parsed.file, function.range),
                    "异步生成器不支持 inspect profile",
                )
                .with_code("E0100"),
            );
        }
        if !function.is_coroutine {
            for (_, expression) in function.body.exprs.iter() {
                if matches!(expression.kind, crate::ExprKind::Await { .. }) {
                    diagnostics.push(
                        Diagnostic::error(
                            Span::new(parsed.file, expression.range),
                            "await 只能出现在 async 函数体内",
                        )
                        .with_code("E0100"),
                    );
                }
            }
        }
    }
    #[cfg(feature = "native-forward")]
    if needs_forward_sites {
        let mut counts = [0_u32; 3];
        for (_, function) in module.functions.iter() {
            for (_, expression) in function.body.exprs.iter() {
                if let crate::ExprKind::Builtin(crate::Builtin::Dynamic(kind)) = expression.kind {
                    match kind {
                        "@frozen-forward-compile" => counts[0] += 1,
                        "@frozen-forward-exec" => counts[1] += 1,
                        "@frozen-forward-update" => counts[2] += 1,
                        _ => {}
                    }
                }
            }
        }
        if counts != [1; 3] {
            diagnostics.push(
                Diagnostic::error(
                    Span::new(parsed.file, ryupy_base::TextRange::default()),
                    "frozen forwarding requires exact unshadowed compile/exec sites",
                )
                .with_code("E0100"),
            );
        }
    }
    crate::unresolved_globals::resolve(&mut module);
    crate::instance_dictionary_demand::select(&mut module);
    crate::legacy_star::validate_flow_alias_slots(&module, &mut diagnostics);
    for range in &module.package_flow_alias_sites {
        if !module
            .flow_alias_slots
            .values()
            .any(|proof| proof.star_ranges.contains(range))
        {
            diagnostics.push(
                Diagnostic::error(
                    Span::new(module.file, *range),
                    "普通包流接收站点未对应实际已验证的覆盖槽",
                )
                .with_code("E0100"),
            );
        }
    }
    crate::legacy_star::validate_slots(&module, leaves, &mut diagnostics);
    (module, diagnostics)
}
