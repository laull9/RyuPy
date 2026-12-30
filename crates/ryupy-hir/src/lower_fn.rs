//! 单个用户函数体的降级（顶层 def / 方法 / 嵌套 def / lambda 共用一条路径）。
//!
//! [`lower_function_body`] 从 [`LowerArgs`] 取模块级上下文：参数与标注降级、
//! `global` / `nonlocal` / free 变量的作用域准备、cell / env 的登记，最后把
//! `ClosureInfo` 写回 HIR。参数默认值：顶层函数在 main 作用域求值并登记
//! `default_exprs`；嵌套函数留给外层 def 位置（见 `closures_lower.rs`）。

use la_arena::Arena;
use rustc_hash::FxHashMap;
use ryupy_base::{Diagnostic, FileId, Span};
use ryupy_syntax::ast;

use crate::hir::ModuleVarId;
use crate::hir::{Body, ExprId, Function, Local, ModuleVar, Name, Param, Stmt, StmtKind};
use crate::lower::StmtLowerCtx;
use crate::operator::lower_type_ref;
use crate::scope::{FunctionScope, GlobalScope, collect_function_bindings};

/// 一个待降级函数的 AST 来源：def 语句或 lambda 表达式。
pub(crate) enum FnSource<'a> {
    Def(&'a ast::StmtFunctionDef),
    Lambda(&'a ast::ExprLambda),
    Comprehension(crate::comprehension_ast::Comprehension<'a>),
}

/// 降级单个函数体所需的全部上下文（lower_module 的局部状态打包）。
#[allow(clippy::too_many_arguments)]
pub(crate) struct LowerArgs<'a, 'b> {
    pub(crate) class_names: Option<&'a crate::class_scope::ClassScope>,
    pub(crate) file: FileId,
    pub(crate) package: &'a str,
    pub(crate) source: FnSource<'b>,
    pub(crate) func_id: crate::hir::FuncId,
    /// 本次模块直属函数真实 ID；其它执行配置不登记生成器快槽候选。
    pub(crate) ordinary_generator_named_owners: Option<&'a [crate::hir::FuncId]>,
    pub(crate) functions: &'a mut Arena<Function>,
    pub(crate) global_scope: &'a GlobalScope,
    pub(crate) module_vars: &'a FxHashMap<Name, ModuleVarId>,
    pub(crate) vars: &'a mut Arena<ModuleVar>,
    pub(crate) classes: &'a Arena<crate::hir::Class>,
    pub(crate) analysis: &'a crate::closures::ClosureAnalysis,
    pub(crate) nested_defaults: &'a mut crate::definition_metadata::DefinitionMetadata,
    pub(crate) all_default_exprs: &'a mut Vec<ExprId>,
    /// 顶层函数参数默认值的降级目标（嵌套函数的默认值在 def 位置由
    /// `lower_nested_def` 降级进外层函数体，不走这里）。
    pub(crate) main_body: &'a mut Body,
    pub(crate) line_starts: &'a [usize],
    pub(crate) diagnostics: &'a mut Vec<Diagnostic>,
}

/// 降级一个用户函数（顶层 def / 方法 / 嵌套 def / lambda）的函数体。
pub(crate) fn lower_function_body(args: LowerArgs<'_, '_>) {
    let LowerArgs {
        class_names,
        file,
        package,
        source,
        func_id,
        ordinary_generator_named_owners,
        functions,
        global_scope,
        module_vars,
        vars,
        classes,
        analysis,
        nested_defaults,
        all_default_exprs,
        main_body,
        line_starts,
        diagnostics,
    } = args;

    if let FnSource::Def(def) = &source {
        crate::closures_decl::validate_declarations(file, def, diagnostics);
    }
    let is_comprehension = matches!(&source, FnSource::Comprehension(_));
    let is_coroutine = matches!(&source, FnSource::Def(def) if def.is_async);
    let contains_yield = match &source {
        FnSource::Def(def) => {
            let lexical_resume = cfg!(feature = "native-coroutines")
                && is_coroutine
                && global_scope.instance_globals
                && !global_scope.provider_namespace
                && (!def.parameters.posonlyargs.is_empty() || !def.parameters.args.is_empty())
                && analysis.infos.get(&func_id).is_some_and(|info| {
                    info.class_cell.is_some() && info.free.len() == 1 && info.cells.is_empty()
                });
            crate::generator_scan::analyze(
                file,
                &def.body,
                diagnostics,
                is_coroutine,
                lexical_resume,
            )
        }
        FnSource::Comprehension(comp) => {
            let generator = comp.kind == crate::comprehension_ast::ComprehensionKind::Generator;
            crate::generator_scan::validate_expression(file, *comp, diagnostics);
            generator
        }
        FnSource::Lambda(lambda) => {
            crate::generator_scan::analyze_lambda(file, &lambda.body, diagnostics)
        }
    };
    let is_async_generator = is_coroutine && contains_yield;
    if is_async_generator
        && (!cfg!(feature = "native-async-generators")
            || global_scope.instance_globals
            || global_scope.provider_namespace)
    {
        diagnostics.push(
            Diagnostic::error(
                Span::new(file, functions[func_id].range),
                if global_scope.provider_namespace {
                    "provider 异步函数含 yield：异步生成器尚未接入原生协程候选"
                } else {
                    "异步生成器尚未接入原生协程候选"
                },
            )
            .with_code("E0100")
            .with_deferred_failure(ryupy_base::diagnostic::DeferredFailure::SupportBoundary),
        );
    }
    let is_generator = contains_yield || is_coroutine;
    let is_lambda = matches!(source, FnSource::Lambda(_));
    let info = analysis.infos.get(&func_id).cloned().unwrap_or_default();
    // 嵌套函数（def / lambda）的默认值不在 main 作用域求值：
    // 它们由 lower_nested_def 在外层作用域的 def 位置求值。
    let is_nested = analysis.nested_order.iter().any(|(id, _)| *id == func_id);
    // 嵌套 async 的关闭态诊断由定义位置独占，避免重复改变原有支持边界计数。
    if is_coroutine && !is_nested && !cfg!(feature = "native-coroutines") {
        diagnostics.push(
            Diagnostic::error(
                Span::new(file, functions[func_id].range),
                "原生协程需要显式 native-coroutines 编译特性",
            )
            .with_code("E0100")
            .with_deferred_failure(ryupy_base::diagnostic::DeferredFailure::SupportBoundary),
        );
    }

    let mut body = Body::default();
    let mut func_scope = FunctionScope::default();
    // `global` / `nonlocal` 声明先行登记：这些名字既不能登记成局部变量，
    // 读写也要分别落到模块命名空间 / 外层 cell。
    let body_stmts: &[ast::Stmt] = match &source {
        FnSource::Def(fn_def) => &fn_def.body,
        FnSource::Lambda(_) | FnSource::Comprehension(_) => &[],
    };
    for name in crate::scope::collect_global_names(body_stmts) {
        func_scope.globals.insert(name);
    }
    for name in crate::closures_find::collect_nonlocal_names(body_stmts) {
        func_scope.nonlocals.insert(name);
    }
    // 外层 cell 名 → free 下标；被捕获的局部名 → cell 集合。
    for (index, name) in info.free.iter().enumerate() {
        func_scope.free.insert(name.clone(), index);
    }
    for name in &info.cells {
        func_scope.cells.insert(name.clone());
    }

    let docstring = match body_stmts.first() {
        Some(ast::Stmt::Expr(statement)) => match statement.value.as_ref() {
            ast::Expr::StringLiteral(text) => Some(
                ryupy_syntax::string_codepoints(&text.value, &global_scope.source_text)
                    .map_or_else(
                        || crate::hir::FunctionDocstring::Text(text.value.to_str().into()),
                        |points| crate::hir::FunctionDocstring::Unicode(points.into_boxed_slice()),
                    ),
            ),
            _ => None,
        },
        _ => None,
    };
    let mut params = Vec::new();
    // 默认值按「最终参数顺序」对齐：顶层函数在 main 作用域求值（共享同一份），
    // 嵌套函数在此记录对齐表、由 lower_nested_def 在外层 def 位置求值。
    let mut aligned_defaults: Vec<Option<ExprId>> = Vec::new();

    let mut push_param = |params: &mut Vec<Param>,
                          func_scope: &mut FunctionScope,
                          body: &mut Body,
                          parameter: &ast::Parameter,
                          kind: crate::hir::ParamKind,
                          default: Option<&ast::Expr>| {
        let param_name = Name::from(parameter.name.as_str());
        let ann = parameter
            .annotation
            .as_deref()
            .map(|e| lower_type_ref(e, file, global_scope, diagnostics));
        let local_id = body.locals.alloc(Local {
            name: param_name.clone(),
            annotation: ann.clone(),
            is_param: true,
            range: parameter.range,
        });
        func_scope.locals.insert(param_name, local_id);
        let default = if is_nested {
            // 嵌套函数：默认值由外层作用域在 def 位置求值（lower_nested_def），
            // 这里先留空，循环结束后从 nested_defaults 回填。
            None
        } else {
            default.map(|expr| {
                // 顶层函数：默认值在模块作用域求值（`def f(x=[])` 的列表在调用间共享）。
                let id = crate::lower::lower_default_expr(
                    class_names,
                    file,
                    global_scope,
                    module_vars,
                    &analysis.nested_funcs,
                    nested_defaults,
                    main_body,
                    diagnostics,
                    expr,
                );
                all_default_exprs.push(id);
                id
            })
        };
        aligned_defaults.push(default);
        params.push(Param {
            annotation: ann,
            local: local_id,
            default,
            kind,
            range: parameter.range,
        });
    };

    match &source {
        FnSource::Comprehension(comp) => {
            crate::comprehensions::prepare_scope(*comp, &mut params, &mut func_scope, &mut body);
        }
        FnSource::Def(fn_def) => {
            for param_def in &fn_def.parameters.posonlyargs {
                push_param(
                    &mut params,
                    &mut func_scope,
                    &mut body,
                    &param_def.parameter,
                    crate::hir::ParamKind::PositionalOnly,
                    param_def.default.as_deref(),
                );
            }
            for param_def in &fn_def.parameters.args {
                push_param(
                    &mut params,
                    &mut func_scope,
                    &mut body,
                    &param_def.parameter,
                    crate::hir::ParamKind::PositionalOrKeyword,
                    param_def.default.as_deref(),
                );
            }
            if let Some(vararg) = &fn_def.parameters.vararg {
                push_param(
                    &mut params,
                    &mut func_scope,
                    &mut body,
                    vararg,
                    crate::hir::ParamKind::VarPositional,
                    None,
                );
            }
            for param_def in &fn_def.parameters.kwonlyargs {
                push_param(
                    &mut params,
                    &mut func_scope,
                    &mut body,
                    &param_def.parameter,
                    crate::hir::ParamKind::KeywordOnly,
                    param_def.default.as_deref(),
                );
            }
            if let Some(kwarg) = &fn_def.parameters.kwarg {
                push_param(
                    &mut params,
                    &mut func_scope,
                    &mut body,
                    kwarg,
                    crate::hir::ParamKind::VarKeyword,
                    None,
                );
            }
        }
        FnSource::Lambda(lambda) => {
            if let Some(parameters) = &lambda.parameters {
                for param_def in &parameters.posonlyargs {
                    push_param(
                        &mut params,
                        &mut func_scope,
                        &mut body,
                        &param_def.parameter,
                        crate::hir::ParamKind::PositionalOnly,
                        None,
                    );
                }
                for param_def in &parameters.args {
                    push_param(
                        &mut params,
                        &mut func_scope,
                        &mut body,
                        &param_def.parameter,
                        crate::hir::ParamKind::PositionalOrKeyword,
                        None,
                    );
                }
                if let Some(vararg) = &parameters.vararg {
                    push_param(
                        &mut params,
                        &mut func_scope,
                        &mut body,
                        vararg,
                        crate::hir::ParamKind::VarPositional,
                        None,
                    );
                }
                for param_def in &parameters.kwonlyargs {
                    push_param(
                        &mut params,
                        &mut func_scope,
                        &mut body,
                        &param_def.parameter,
                        crate::hir::ParamKind::KeywordOnly,
                        None,
                    );
                }
                if let Some(kwarg) = &parameters.kwarg {
                    push_param(
                        &mut params,
                        &mut func_scope,
                        &mut body,
                        kwarg,
                        crate::hir::ParamKind::VarKeyword,
                        None,
                    );
                }
            }
        }
    }

    // 返回值标注（lambda 没有标注）
    let ret = match &source {
        FnSource::Def(fn_def) => fn_def
            .returns
            .as_deref()
            .map(|e| lower_type_ref(e, file, global_scope, diagnostics)),
        FnSource::Lambda(_) | FnSource::Comprehension(_) => None,
    };

    // 预扫描本作用域绑定的局部变量（赋值即局部；嵌套 def 名也是局部）。
    // `nonlocal` 声明的名字跳过：它们指向外层 cell，不是本函数的局部。
    if !is_lambda {
        let mut owner_names = Vec::new();
        let mut bound: Vec<(Name, ryupy_base::TextRange)> = collect_function_bindings(body_stmts);
        if !is_generator
            && matches!(&source, FnSource::Def(def) if !def.is_async)
            && !global_scope.instance_globals
            && !global_scope.provider_namespace
            && !global_scope.foreign_class_construction
        {
            for target in crate::named_local::candidates(body_stmts) {
                if let Some(comp) = target.comprehension {
                    if !func_scope.cells.contains(&target.name)
                        || func_scope.nonlocals.contains(&target.name)
                        || func_scope.is_global(&target.name)
                    {
                        continue;
                    }
                    if let Some(&id) = analysis.nested_funcs.get(&comp) {
                        owner_names.push(target.name.clone());
                        nested_defaults
                            .outer_writes
                            .entry(id)
                            .or_default()
                            .insert(target.range);
                    }
                } else {
                    func_scope.named_candidates.insert(target.range);
                }
                bound.push((target.name, target.range));
            }
        }
        // 独立的生成器快槽：不借推导凭据、不按名字推来源、不将未知分析当成空闭包。
        if contains_yield
            && matches!(&source, FnSource::Def(def) if !def.is_async)
            && !is_nested
            && class_names.is_none()
            && ordinary_generator_named_owners.is_some_and(|owners| owners.contains(&func_id))
            && !global_scope.instance_globals
            && !global_scope.provider_namespace
            && !global_scope.foreign_class_construction
            && analysis.infos.get(&func_id).is_some_and(|owner| {
                owner.class_cell.is_none() && owner.cells.is_empty() && owner.free.is_empty()
            })
            && func_scope.globals.is_empty()
            && func_scope.nonlocals.is_empty()
        {
            for target in crate::named_local::generator_candidates(body_stmts) {
                func_scope.named_candidates.insert(target.range);
                bound.push((target.name, target.range));
            }
        }
        for name in crate::closures_find::collect_def_names(body_stmts) {
            bound.push((name.clone(), ryupy_base::TextRange::default()));
        }
        for (name, range) in bound {
            if func_scope.is_global(&name) || func_scope.nonlocals.contains(&name) {
                continue;
            }
            if let std::collections::hash_map::Entry::Vacant(e) =
                func_scope.locals.entry(name.clone())
            {
                let local_id = body.locals.alloc(Local {
                    name,
                    annotation: None,
                    is_param: false,
                    range,
                });
                e.insert(local_id);
            }
        }
        for name in owner_names {
            if let Some(&slot) = func_scope.locals.get(&name) {
                body.eager_named_cells.push(slot);
            }
        }
        if is_comprehension {
            func_scope.outer_writes = nested_defaults
                .outer_writes
                .remove(&func_id)
                .unwrap_or_default();
        }
    }

    if !is_nested && let FnSource::Def(def) = &source {
        let mut annotations = Vec::new();
        for parameter in def.parameters.iter() {
            if let Some(expr) = parameter.annotation() {
                let value = if global_scope.postponed_annotations {
                    crate::annotation_format::lower(expr, file, main_body, diagnostics)
                } else {
                    crate::lower::lower_default_expr(
                        class_names,
                        file,
                        global_scope,
                        module_vars,
                        &analysis.nested_funcs,
                        nested_defaults,
                        main_body,
                        diagnostics,
                        expr,
                    )
                };
                all_default_exprs.push(value);
                annotations.push((Name::from(parameter.name().as_str()), value));
            }
        }
        if let Some(expr) = &def.returns {
            let value = if global_scope.postponed_annotations {
                crate::annotation_format::lower(expr, file, main_body, diagnostics)
            } else {
                crate::lower::lower_default_expr(
                    class_names,
                    file,
                    global_scope,
                    module_vars,
                    &analysis.nested_funcs,
                    nested_defaults,
                    main_body,
                    diagnostics,
                    expr,
                )
            };
            all_default_exprs.push(value);
            annotations.push((Name::from("return"), value));
        }
        nested_defaults.annotations.insert(func_id, annotations);
    }

    // 仅def提供直属导入候选；参数、cell/free及声明已全部登记完毕。
    if let FnSource::Def(def) = &source {
        func_scope.exception_imports = crate::function_exception_imports::collect(
            def,
            &global_scope.native_exception_modules,
            &func_scope,
        );
    }

    // 先按源码编译访问确定可见槽，避免降级合成的局部量泄露。
    if !is_generator && info.cells.is_empty() && info.free.is_empty() {
        body.function_locals = crate::function_locals::collect(&source, &body, &params);
    }

    // 同步生成器仅开放 Legacy 非嵌套 def 的纯快槽。动态槽经 LoadChecked 再写未绑定哨兵，
    // 跨 yield 由既有两种生成器帧保存；不能由此开放捕获槽、实例或 provider 路径。
    let generator_fast_delete = contains_yield
        && matches!(&source, FnSource::Def(def) if !def.is_async)
        && !is_nested
        && !global_scope.instance_globals
        && !global_scope.provider_namespace
        && info.cells.is_empty()
        && info.free.is_empty();

    // 降级函数体
    let mut lower_ctx = StmtLowerCtx {
        file,
        diagnostics,
        global_scope,
        func_scope: &mut func_scope,
        module_vars,
        vars,
        module_scope: false,
        lexical_owner: if matches!(&source, FnSource::Def(def) if def.is_async) {
            crate::lexical_class_lower::Owner::Async
        } else if is_generator {
            crate::lexical_class_lower::Owner::Generator(None)
        } else {
            crate::lexical_class_lower::Owner::Ordinary
        },
        allow_cell_delete: !is_generator && !global_scope.instance_globals,
        allow_local_delete: !is_generator
            || generator_fast_delete
            || (is_coroutine && cfg!(feature = "native-coroutines")),
        direct_stmt_index: 0,
        package,
        classes,
        nested_funcs: &analysis.nested_funcs,
        nested_defaults,
        body: &mut body,
        loop_depth: 0,
        handler_depth: 0,
        line_starts,
    };
    match source {
        FnSource::Comprehension(comp) => lower_ctx.lower_comprehension_body(comp),
        FnSource::Def(fn_def) => {
            for (index, stmt) in fn_def.body.iter().enumerate() {
                lower_ctx.direct_stmt_index = index;
                if let crate::lexical_class_lower::Owner::Generator(candidate) =
                    &mut lower_ctx.lexical_owner
                {
                    *candidate = match (fn_def.body.get(index.wrapping_sub(1)), stmt) {
                        (Some(ast::Stmt::ImportFrom(from)), ast::Stmt::ClassDef(class))
                            if !is_nested && from.level == 0 =>
                        {
                            Some(class.range)
                        }
                        _ => None,
                    };
                }
                lower_ctx.lower_stmt_to_root(stmt);
            }
        }
        FnSource::Lambda(lambda) => {
            // lambda 体去糖为一条 `return <表达式>`。
            let line = lower_ctx.line_of(lambda.range.start().to_usize());
            let value = lower_ctx.lower_expr(&lambda.body);
            let stmt = body.stmts.alloc(Stmt {
                kind: StmtKind::Return(Some(value)),
                range: lambda.range,
                line,
            });
            body.root.push(stmt);
        }
    }

    // 只检查当前函数arena；嵌套函数另有body，不能让子生成器误伤普通外层。
    // 仅Legacy源码动态链复用MIR逻辑异常路由；实例来源合同仍不允许GeneratorFrame。
    if is_generator {
        for (_, handler) in body.handlers.iter() {
            let legacy_dynamic = !global_scope.instance_globals
                && handler.semantics == crate::HandlerSemantics::SourceDynamic;
            if !global_scope.provider_namespace
                && ((handler.type_expr.is_some() && !legacy_dynamic)
                    || handler.semantics == crate::HandlerSemantics::InstanceNameDynamic)
            {
                diagnostics.push(
                    Diagnostic::error(
                        Span::new(file, handler.range),
                        "生成器内动态 except 目标暂未支持",
                    )
                    .with_code("E0100"),
                );
            }
        }
    }
    functions[func_id].docstring = docstring;
    functions[func_id].is_comprehension = is_comprehension;
    functions[func_id].is_generator = is_generator;
    functions[func_id].is_coroutine = is_coroutine;
    functions[func_id].is_async_generator = is_async_generator;
    functions[func_id].params = params;
    functions[func_id].ret = ret;
    functions[func_id].body = body;
    functions[func_id].closure = info;
}
