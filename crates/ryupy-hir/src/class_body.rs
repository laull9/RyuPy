//! 类体控制流降级；保留每条属性/方法的源码顺序，条件分支不做常量折叠。
use crate::class::{MethodSlot, lower_class_expr, unsupported_class_statement};
use crate::class_scope::ClassScope;
use crate::hir::{Body, ClassBase, ClassItem, ClassItemKind, Field, FuncId, Name};
use crate::operator::lower_type_ref;
use crate::scope::GlobalScope;
use rustc_hash::FxHashMap;
use ryupy_base::{Diagnostic, FileId, Ranged, Span};
use ryupy_syntax::ast;

/// 写文档时属性访问可以抛错；须与装饰类一样等类体成功才发布公开绑定。
/// 这里只预留槽，实际准入和名字的必定绑定仍由 lower_items 源序检查。
pub(crate) fn has_doc_store(statements: &[ast::Stmt]) -> bool {
    statements.iter().any(|stmt| match stmt {
        ast::Stmt::Assign(assign) => matches!(assign.targets.as_slice(),
            [ast::Expr::Attribute(attr)] if attr.attr.as_str() == "__doc__"),
        ast::Stmt::If(branch) => {
            has_doc_store(&branch.body)
                || branch
                    .elif_else_clauses
                    .iter()
                    .any(|clause| has_doc_store(&clause.body))
        }
        _ => false,
    })
}

/// 只扫描本类普通语句和条件分支，不穿越方法或嵌套类作用域。
pub(crate) fn has_namespace_import(statements: &[ast::Stmt]) -> bool {
    statements.iter().any(|stmt| match stmt {
        ast::Stmt::Import(_) => true,
        ast::Stmt::If(branch) => {
            has_namespace_import(&branch.body)
                || branch
                    .elif_else_clauses
                    .iter()
                    .any(|clause| has_namespace_import(&clause.body))
        }
        _ => false,
    })
}

/// 只接受当前命名空间已明确写入的名字，不猜测继承、全局回退或名称改写。
fn doc_owner<'a>(expr: &'a ast::Expr, names: &ClassScope) -> Option<&'a ast::Expr> {
    if let ast::Expr::Attribute(attr) = expr
        && attr.attr.as_str() == "__doc__"
        && let ast::Expr::Name(owner) = attr.value.as_ref()
        && !owner.id.as_str().starts_with("__")
        && names.definite(&Name::from(owner.id.as_str()))
    {
        return Some(&attr.value);
    }
    None
}

/// 只穿过类体 if，方法体与嵌套类不是同一个命名空间。
pub(crate) fn methods(statements: &[ast::Stmt]) -> Vec<&ast::StmtFunctionDef> {
    let mut result = Vec::new();
    for statement in statements {
        match statement {
            ast::Stmt::FunctionDef(function) => result.push(function),
            ast::Stmt::If(branch) => {
                result.extend(methods(&branch.body));
                for clause in &branch.elif_else_clauses {
                    result.extend(methods(&clause.body));
                }
            }
            _ => {}
        }
    }
    result
}

pub(crate) fn has_annotations(statements: &[ast::Stmt]) -> bool {
    statements.iter().any(|statement| match statement {
        ast::Stmt::AnnAssign(_) => true,
        ast::Stmt::If(branch) => {
            has_annotations(&branch.body)
                || branch
                    .elif_else_clauses
                    .iter()
                    .any(|clause| has_annotations(&clause.body))
        }
        _ => false,
    })
}

#[allow(clippy::too_many_arguments)]
pub(crate) fn lower_items(
    statements: &[ast::Stmt],
    classes: &la_arena::Arena<crate::Class>,
    class_names: &mut ClassScope,
    file: FileId,
    globals: &GlobalScope,
    base: Option<ClassBase>,
    is_dataclass: bool,
    special: bool,
    allow_namespace_import: bool,
    line_starts: &[usize],
    method_map: &FxHashMap<ryupy_base::TextRange, &MethodSlot>,
    module_vars: &FxHashMap<Name, crate::hir::ModuleVarId>,
    nested_funcs: &FxHashMap<ryupy_base::TextRange, FuncId>,
    nested_defaults: &mut crate::definition_metadata::DefinitionMetadata,
    class_scopes: &mut FxHashMap<FuncId, ClassScope>,
    main_body: &mut Body,
    diags: &mut Vec<Diagnostic>,
    fields: &mut Vec<Field>,
    declared_fields: &mut Vec<Name>,
) -> Vec<ClassItem> {
    let mut body = Vec::new();
    for stmt in statements {
        if let ast::Stmt::AnnAssign(annotation) = stmt
            && annotation.simple
            && let ast::Expr::Name(name) = annotation.target.as_ref()
        {
            let name = Name::from(name.id.as_str());
            if !declared_fields.contains(&name) {
                declared_fields.push(name.clone());
            }
            // 保存原静态字段布局线索，默认执行仍走runtime_dataclass；后续特化须另证安全。
            if is_dataclass {
                let field = Field {
                    name: name.clone(),
                    annotation: lower_type_ref(&annotation.annotation, file, globals, diags),
                    range: annotation.range(),
                };
                if let Some(previous) = fields.iter_mut().find(|field| field.name == name) {
                    *previous = field;
                } else {
                    fields.push(field);
                }
            }
        }
        match stmt {
            ast::Stmt::Import(_) if allow_namespace_import && !special => {
                // 共用模块导入解析；仅改变写入目标，不增加来源授权。
                let imports = crate::imports::collect_imports(std::slice::from_ref(stmt), "");
                if imports.iter().any(|request| request.bind.starts_with("__")) {
                    diags.push(unsupported_class_statement(
                        file,
                        stmt.range(),
                        "类体局部导入暂不支持特殊或私有名字",
                    ));
                    continue;
                }
                let line = line_starts
                    .partition_point(|&pos| pos <= stmt.range().start().to_usize())
                    as u32;
                for request in imports {
                    let name = Name::from(request.bind.as_str());
                    class_names.insert(name.clone());
                    body.push(ClassItem {
                        kind: ClassItemKind::NamespaceImport {
                            module: request.module,
                            name,
                            bind_root: request.bind_root,
                            line,
                        },
                        range: stmt.range(),
                    });
                }
            }
            ast::Stmt::If(branch) => {
                if special {
                    diags.push(unsupported_class_statement(
                        file,
                        branch.range(),
                        "特殊类暂不支持条件类体",
                    ));
                    continue;
                }
                let mut alternatives = Vec::new();
                alternatives.push((
                    Some(branch.test.as_ref()),
                    branch.body.as_slice(),
                    branch.range(),
                ));
                for clause in &branch.elif_else_clauses {
                    alternatives.push((
                        clause.test.as_ref(),
                        clause.body.as_slice(),
                        clause.range(),
                    ));
                }
                let entry = class_names.clone();
                let mut lowered = Vec::new();
                let mut merged: Option<ClassScope> = None;
                let mut has_else = false;
                for (test, statements, range) in alternatives {
                    let test = test.map(|test| {
                        lower_class_expr(
                            Some(&entry),
                            file,
                            globals,
                            module_vars,
                            nested_funcs,
                            nested_defaults,
                            main_body,
                            diags,
                            test,
                        )
                    });
                    has_else |= test.is_none();
                    let mut branch_scope = entry.clone();
                    let items = lower_items(
                        statements,
                        classes,
                        &mut branch_scope,
                        file,
                        globals,
                        base,
                        is_dataclass,
                        special,
                        allow_namespace_import,
                        line_starts,
                        method_map,
                        module_vars,
                        nested_funcs,
                        nested_defaults,
                        class_scopes,
                        main_body,
                        diags,
                        fields,
                        declared_fields,
                    );
                    if let Some(previous) = merged.take() {
                        let mut state = ClassScope::default();
                        state.merge(previous, branch_scope);
                        merged = Some(state);
                    } else {
                        merged = Some(branch_scope);
                    }
                    lowered.push((test, items, range));
                }
                if let Some(mut state) = merged {
                    if !has_else {
                        let previous = state.clone();
                        state.merge(previous, entry);
                    }
                    *class_names = state;
                }
                let mut tail = Vec::new();
                for (test, items, range) in lowered.into_iter().rev() {
                    tail = match test {
                        Some(test) => vec![ClassItem {
                            kind: ClassItemKind::If {
                                test,
                                body: items,
                                orelse: tail,
                            },
                            range,
                        }],
                        None => items,
                    };
                }
                body.extend(tail);
            }
            ast::Stmt::ClassDef(class) => {
                let scope = crate::scope::FunctionScope::default();
                let mut context = crate::expr::ExprLowerCtx {
                    class_names: Some(class_names),
                    allow_yield: false,
                    file,
                    global_scope: globals,
                    func_scope: &scope,
                    module_vars,
                    nested_funcs,
                    nested_defaults,
                    body: main_body,
                    diagnostics: diags,
                };
                if let Some(id) = crate::lexical_class_lower::lower_definition(
                    class,
                    classes,
                    &mut context,
                    crate::LexicalBinding::Namespace(Name::from(class.name.as_str())),
                ) {
                    body.push(ClassItem {
                        kind: ClassItemKind::NestedClass(id),
                        range: class.range,
                    });
                    class_names.insert(Name::from(class.name.as_str()));
                }
            }
            ast::Stmt::Pass(_) => {}
            ast::Stmt::Assign(assign) => {
                // 除已绑定对象间文档复制外，限制为单一名字写入。
                if assign.targets.len() != 1 {
                    diags.push(unsupported_class_statement(
                        file,
                        assign.range(),
                        "链式赋值",
                    ));
                    continue;
                }
                if !special
                    && !globals.provider_namespace
                    && class_names.legacy_class_body
                    && !class_names.prepared_namespace
                    && matches!(
                        base,
                        None | Some(
                            ClassBase::User(_) | ClassBase::Runtime(_) | ClassBase::Expr(_)
                        )
                    )
                    && let Some(owner) = doc_owner(&assign.targets[0], class_names)
                    && doc_owner(&assign.value, class_names).is_some()
                {
                    let mut lower = |expr: &ast::Expr| {
                        lower_class_expr(
                            Some(class_names),
                            file,
                            globals,
                            module_vars,
                            nested_funcs,
                            nested_defaults,
                            main_body,
                            diags,
                            expr,
                        )
                    };
                    let value = lower(&assign.value);
                    let target = lower(owner);
                    body.push(ClassItem {
                        kind: ClassItemKind::StoreDoc { target, value },
                        range: assign.range(),
                    });
                    continue;
                }
                let ast::Expr::Name(target) = &assign.targets[0] else {
                    diags.push(unsupported_class_statement(
                        file,
                        assign.targets[0].range(),
                        "只支持给类属性名字赋值",
                    ));
                    continue;
                };
                let (rhs, line) = match (&*assign.value, class_names.enum_auto.get(&assign.range)) {
                    (ast::Expr::Call(call), Some(&line)) => (&*call.func, Some(line)),
                    (expr, _) => (expr, None),
                };
                let value = lower_class_expr(
                    Some(class_names),
                    file,
                    globals,
                    module_vars,
                    nested_funcs,
                    nested_defaults,
                    main_body,
                    diags,
                    rhs,
                );
                let name = Name::from(target.id.as_str());
                body.push(ClassItem {
                    kind: if let Some(line) = line {
                        ClassItemKind::EnumAuto {
                            name,
                            callee: value,
                            line,
                        }
                    } else if class_names
                        .generator_plan
                        .as_ref()
                        .is_some_and(|plan| plan.assignment(assign.range()))
                    {
                        ClassItemKind::GeneratorAttr { name, value }
                    } else {
                        ClassItemKind::Attr { name, value }
                    },
                    range: assign.range(),
                });
            }
            ast::Stmt::AnnAssign(ann) => {
                if let ast::Expr::Name(target) = &*ann.target {
                    if let Some(value_expr) = &ann.value {
                        let value = lower_class_expr(
                            Some(class_names),
                            file,
                            globals,
                            module_vars,
                            nested_funcs,
                            nested_defaults,
                            main_body,
                            diags,
                            value_expr,
                        );
                        body.push(ClassItem {
                            kind: ClassItemKind::Attr {
                                name: Name::from(target.id.as_str()),
                                value,
                            },
                            range: ann.range(),
                        });
                        // 右值先写入命名空间，标注表达式可立即引用该名字。
                        class_names.insert(Name::from(target.id.as_str()));
                    }
                    if globals.postponed_annotations && !ann.simple {
                        continue;
                    }
                    let value = if globals.postponed_annotations {
                        crate::annotation_format::lower(&ann.annotation, file, main_body, diags)
                    } else {
                        lower_class_expr(
                            Some(class_names),
                            file,
                            globals,
                            module_vars,
                            nested_funcs,
                            nested_defaults,
                            main_body,
                            diags,
                            &ann.annotation,
                        )
                    };
                    body.push(ClassItem {
                        // 括号名字标注只求表达式，不登记字段；可选初值已在前面写入。
                        kind: if ann.simple {
                            ClassItemKind::Annotation {
                                name: Name::from(target.id.as_str()),
                                value,
                            }
                        } else {
                            ClassItemKind::Expr(value)
                        },
                        range: ann.range(),
                    });
                } else {
                    diags.push(unsupported_class_statement(
                        file,
                        ann.range(),
                        "带标注的属性名必须是标识符",
                    ));
                }
            }
            ast::Stmt::FunctionDef(fn_def) => {
                if fn_def.name.as_str() == "__getattribute__" {
                    diags.push(
                        Diagnostic::error(
                            Span::new(file, fn_def.range()),
                            "暂不支持自定义 __getattribute__",
                        )
                        .with_code("E0100")
                        .with_primary_label("属性查找协议目前由运行时固定实现"),
                    );
                    continue;
                }
                let Some(slot) = method_map.get(&fn_def.range) else {
                    diags.push(
                        Diagnostic::error(
                            Span::new(file, fn_def.range()),
                            "内部错误：方法没有登记为函数",
                        )
                        .with_code("E0101")
                        .with_primary_label("方法预扫描遗漏"),
                    );
                    continue;
                };
                class_scopes.insert(slot.func, class_names.clone());
                let decorators = crate::decorators::lower_list(
                    &fn_def.decorator_list,
                    false,
                    Some(class_names),
                    file,
                    globals,
                    module_vars,
                    nested_funcs,
                    nested_defaults,
                    main_body,
                    diags,
                );
                body.push(ClassItem {
                    kind: ClassItemKind::Method {
                        binding: (slot.name.as_str() != fn_def.name.as_str())
                            .then(|| slot.name.clone()),
                        func: slot.func,
                        decorators,
                    },
                    range: fn_def.range(),
                });
            }
            ast::Stmt::Expr(expr_stmt) => {
                // 外层首docstring已单独降低；这里字符串只是无副作用Expr。TypedDict保原协议。
                if matches!(&*expr_stmt.value, ast::Expr::StringLiteral(_))
                    && !matches!(base, Some(ClassBase::TypedDict { .. }))
                {
                    continue;
                }
                let value = lower_class_expr(
                    Some(class_names),
                    file,
                    globals,
                    module_vars,
                    nested_funcs,
                    nested_defaults,
                    main_body,
                    diags,
                    &expr_stmt.value,
                );
                body.push(ClassItem {
                    kind: ClassItemKind::Expr(value),
                    range: expr_stmt.range(),
                });
            }
            _ => {
                diags.push(unsupported_class_statement(
                    file,
                    stmt.range(),
                    "类体内暂不支持该语句",
                ));
            }
        }
        match stmt {
            ast::Stmt::Assign(assign) => {
                for target in &assign.targets {
                    if let ast::Expr::Name(name) = target {
                        class_names.insert(Name::from(name.id.as_str()));
                    }
                }
            }
            ast::Stmt::AnnAssign(assign) if assign.value.is_some() => {
                if let ast::Expr::Name(name) = assign.target.as_ref() {
                    class_names.insert(Name::from(name.id.as_str()));
                }
            }
            ast::Stmt::FunctionDef(def) => {
                if let Some(slot) = method_map.get(&def.range) {
                    class_names.insert(slot.name.clone());
                }
            }
            _ => {}
        }
    }

    body
}
