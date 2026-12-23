//! 新词法类体在真实定义者arena内降级；模板只保存表达式ID，不持运行期类或环境。
//! namespace完整静态绑定集独立于函数locals，方法的默认值和注解仍归定义者arena。
use crate::expr::ExprLowerCtx;
use crate::hir::*;
use la_arena::Arena;
use rustc_hash::FxHashSet;
use ryupy_base::{Diagnostic, Ranged, Span};
use ryupy_syntax::ast;

#[derive(Debug, Clone)]
pub enum LexicalBinding {
    Outer(Binding),
    Namespace(Name),
}
#[derive(Debug)]
pub struct LoweredClass {
    pub base: Option<ClassBase>,
    pub ordinary_mi_bases: Option<Vec<ExprId>>,
    pub decorators: Vec<Decorator>,
    pub body: Vec<ClassItem>,
    pub target: LexicalBinding,
    pub named_tuple: bool,
    pub annotations: bool,
}

#[derive(Clone, Copy)]
pub(crate) enum Owner {
    Ordinary,
    // 直接前驱是绝对 from 导入的候选顶层类；仍须核对导入模块与实际槽。
    Generator(Option<ryupy_base::TextRange>),
    Async,
}

// 同步生成器仅接受不可暂停的纯注解记录。装饰器仍在每次到达定义时动态求值；
// 不根据名字认定 dataclass，也不在工厂构造时提前执行或缓存类。
fn generator_record(class: &ast::StmtClassDef) -> bool {
    class.arguments.is_none()
        && class.type_params.is_none()
        && matches!(class.decorator_list.as_slice(), [decorator] if matches!(decorator.expression, ast::Expr::Name(_)))
        && !class.body.is_empty()
        && class.body.iter().all(|statement| {
            matches!(statement, ast::Stmt::AnnAssign(field)
                if field.simple && field.value.is_none()
                    && matches!(field.target.as_ref(), ast::Expr::Name(name) if !name.id.as_str().starts_with("__"))
                    && matches!(field.annotation.as_ref(), ast::Expr::Name(_) | ast::Expr::EllipsisLiteral(_)))
        })
}

impl crate::lower::StmtLowerCtx<'_> {
    fn generator_named_tuple(&self, class: &ast::StmtClassDef) -> bool {
        if !matches!(self.lexical_owner, Owner::Generator(Some(range)) if range == class.range)
            || self.global_scope.instance_globals
            || self.global_scope.provider_namespace
            || self.global_scope.foreign_class_construction
            || self.global_scope.postponed_annotations
            || !class.decorator_list.is_empty()
            || class.type_params.is_some()
            || class.body.is_empty()
        {
            return false;
        }
        let Some(args) = &class.arguments else {
            return false;
        };
        let [ast::Expr::Name(base)] = args.args.as_slice() else {
            return false;
        };
        let Some(binding @ Binding::Local(_)) = self.resolve_binding(&Name::from(base.id.as_str()))
        else {
            return false;
        };
        let Some(&previous) = self.body.root.last() else {
            return false;
        };
        let StmtKind::ImportFrom {
            module,
            names,
            star_explicit: None,
            star_ordinal: None,
            relative: None,
        } = &self.body.stmts[previous].kind
        else {
            return false;
        };
        // 不允许同一导入后项覆盖前项取得的根；装载值还要在准备 namespace 时核实真正身份。
        let mut imported = names.iter().filter(|(_, slot)| *slot == binding);
        args.keywords.is_empty() && module == "typing"
            && matches!(imported.next(),Some((name,_)) if name=="NamedTuple")
            && imported.next().is_none()
            && class.body.iter().all(|stmt| matches!(stmt, ast::Stmt::AnnAssign(field)
                if field.simple && field.value.is_none()
                && matches!(field.target.as_ref(),ast::Expr::Name(name) if !name.id.as_str().starts_with("__"))
                && matches!(field.annotation.as_ref(),ast::Expr::Name(ty) if !ty.id.as_str().starts_with("__"))))
    }

    pub(crate) fn lower_lexical_class(&mut self, class: &ast::StmtClassDef) -> Option<StmtId> {
        let name = Name::from(class.name.as_str());
        let target = self.resolve_binding(&name);
        let named_tuple = self.generator_named_tuple(class);
        let accepted = match self.lexical_owner {
            Owner::Ordinary => true,
            Owner::Async => false,
            Owner::Generator(_) => {
                matches!(target, Some(Binding::Local(_)))
                    && (generator_record(class) || named_tuple)
            }
        };
        if !accepted {
            self.diagnostics.push(
                Diagnostic::error(
                    Span::new(self.file, class.range),
                    "异步定义者不支持词法类；同步生成器仅支持本地单装饰器或紧邻导入的NamedTuple纯注解记录类",
                )
                .with_code("E0100"),
            );
            return None;
        }
        let target = target?;
        let mut expr = ExprLowerCtx {
            class_names: None,
            allow_yield: false,
            file: self.file,
            global_scope: self.global_scope,
            func_scope: self.func_scope,
            module_vars: self.module_vars,
            nested_funcs: self.nested_funcs,
            nested_defaults: self.nested_defaults,
            body: self.body,
            diagnostics: self.diagnostics,
        };
        let id = lower_definition(
            class,
            self.classes,
            &mut expr,
            LexicalBinding::Outer(target),
        )?;
        if let Some(definition) = self.nested_defaults.lexical_classes.get_mut(&id) {
            definition.named_tuple = named_tuple;
        }
        let line = self.line_of(class.range.start().to_usize());
        Some(self.body.stmts.alloc(Stmt {
            kind: StmtKind::ClassDef(id),
            range: class.range,
            line,
        }))
    }
}

pub(crate) fn lower_definition(
    class: &ast::StmtClassDef,
    classes: &Arena<Class>,
    ctx: &mut ExprLowerCtx<'_>,
    target: LexicalBinding,
) -> Option<ClassId> {
    let id = classes.iter().find_map(|(id, value)| {
        (value.range == class.range && value.lexical.is_some()).then_some(id)
    })?;
    if class.type_params.is_some()
        || class.arguments.as_ref().is_some_and(|args| {
            !args.keywords.is_empty()
                || args
                    .args
                    .iter()
                    .any(|arg| matches!(arg, ast::Expr::Starred(_)))
        })
    {
        ctx.diagnostics.push(
            Diagnostic::error(
                Span::new(ctx.file, class.range),
                "定义位置类暂不支持类关键字、星基类或类型参数",
            )
            .with_code("E0100"),
        );
    }
    let decorators = class
        .decorator_list
        .iter()
        .map(|decorator| Decorator::Expr(ctx.lower_expr(&decorator.expression)))
        .collect();
    // 所有基表达式属于真实定义者arena；多基只选私有frame合同，不猜动态ClassId。
    let values: Vec<_> = class
        .arguments
        .as_ref()
        .map(|args| args.args.iter().map(|expr| ctx.lower_expr(expr)).collect())
        .unwrap_or_default();
    let (base, ordinary_mi_bases) = if values.len() > 1 {
        if ctx.global_scope.instance_globals {
            ctx.diagnostics.push(
                Diagnostic::error(
                    Span::new(ctx.file, class.range),
                    "定义位置多重继承仅支持Legacy；Instance尚未支持",
                )
                .with_code("E0100"),
            );
        }
        (None, Some(values))
    } else {
        (values.first().copied().map(ClassBase::Runtime), None)
    };
    let mut scope = crate::class_scope::ClassScope::default();
    let mut bindings = FxHashSet::default();
    collect_bindings(&class.body, &mut bindings);
    bindings.insert(Name::from("__module__"));
    bindings.insert(Name::from("__qualname__"));
    scope.lexical_bindings = Some(bindings);
    scope.lexical_class = Some(id);
    scope.outer_class_cell = ctx.class_names.and_then(|scope| scope.lexical_class);
    scope.unsupported_outer_cell = ctx.class_names.is_some_and(|scope| scope.legacy_class_body);
    let annotations = crate::class_body::has_annotations(&class.body);
    let items = {
        let mut body_ctx = ExprLowerCtx {
            class_names: Some(&scope),
            allow_yield: false,
            file: ctx.file,
            global_scope: ctx.global_scope,
            func_scope: ctx.func_scope,
            module_vars: ctx.module_vars,
            nested_funcs: ctx.nested_funcs,
            nested_defaults: ctx.nested_defaults,
            body: ctx.body,
            diagnostics: ctx.diagnostics,
        };
        let mut statements = class.body.as_slice();
        let mut items = Vec::new();
        if let Some(ast::Stmt::Expr(first)) = statements.first()
            && matches!(first.value.as_ref(), ast::Expr::StringLiteral(_))
        {
            items.push(ClassItem {
                kind: ClassItemKind::Attr {
                    name: Name::from("__doc__"),
                    value: body_ctx.lower_expr(&first.value),
                },
                range: first.range,
            });
            statements = &statements[1..];
        }
        items.extend(lower_items(statements, classes, &mut body_ctx));
        items
    };
    ctx.nested_defaults.lexical_classes.insert(
        id,
        LoweredClass {
            base,
            ordinary_mi_bases,
            decorators,
            body: items,
            target,
            named_tuple: false,
            annotations,
        },
    );
    Some(id)
}

fn collect_bindings(statements: &[ast::Stmt], names: &mut FxHashSet<Name>) {
    for (name, _) in crate::scope::collect_assigned_names(statements) {
        names.insert(name);
    }
    for statement in statements {
        match statement {
            ast::Stmt::FunctionDef(def) => {
                names.insert(Name::from(def.name.as_str()));
            }
            ast::Stmt::ClassDef(class) => {
                names.insert(Name::from(class.name.as_str()));
            }
            ast::Stmt::If(branch) => {
                collect_bindings(&branch.body, names);
                for clause in &branch.elif_else_clauses {
                    collect_bindings(&clause.body, names);
                }
            }
            _ => {}
        }
    }
}

fn lower_items(
    statements: &[ast::Stmt],
    classes: &Arena<Class>,
    ctx: &mut ExprLowerCtx<'_>,
) -> Vec<ClassItem> {
    let mut items = Vec::new();
    for statement in statements {
        let kind = match statement {
            ast::Stmt::Pass(_) => continue,
            ast::Stmt::Expr(expr) => ClassItemKind::Expr(ctx.lower_expr(&expr.value)),
            ast::Stmt::Assign(assign) if assign.targets.len() == 1 => {
                let ast::Expr::Name(name) = &assign.targets[0] else {
                    reject(ctx, statement, "只支持给类属性名字赋值");
                    continue;
                };
                ClassItemKind::Attr {
                    name: Name::from(name.id.as_str()),
                    value: ctx.lower_expr(&assign.value),
                }
            }
            ast::Stmt::AnnAssign(ann) => {
                let ast::Expr::Name(name) = ann.target.as_ref() else {
                    reject(ctx, statement, "带标注的属性名必须是标识符");
                    continue;
                };
                if let Some(value) = &ann.value {
                    items.push(ClassItem {
                        kind: ClassItemKind::Attr {
                            name: Name::from(name.id.as_str()),
                            value: ctx.lower_expr(value),
                        },
                        range: ann.range,
                    });
                }
                let value = annotation(ctx, &ann.annotation);
                if ann.simple {
                    ClassItemKind::Annotation {
                        name: Name::from(name.id.as_str()),
                        value,
                    }
                } else {
                    ClassItemKind::Expr(value)
                }
            }
            ast::Stmt::FunctionDef(def) => {
                if def.is_async || def.type_params.is_some() {
                    reject(ctx, statement, "异步方法或类型参数");
                    continue;
                }
                let Some(&func) = ctx.nested_funcs.get(&def.range) else {
                    reject(ctx, statement, "方法模板未登记");
                    continue;
                };
                let decorators = def
                    .decorator_list
                    .iter()
                    .map(|decorator| Decorator::Expr(ctx.lower_expr(&decorator.expression)))
                    .collect();
                lower_method_metadata(def, func, ctx);
                ClassItemKind::Method {
                    binding: None,
                    func,
                    decorators,
                }
            }
            ast::Stmt::ClassDef(class) => {
                let Some(id) = lower_definition(
                    class,
                    classes,
                    ctx,
                    LexicalBinding::Namespace(Name::from(class.name.as_str())),
                ) else {
                    continue;
                };
                ClassItemKind::NestedClass(id)
            }
            ast::Stmt::If(branch) => {
                let test = ctx.lower_expr(&branch.test);
                let body = lower_items(&branch.body, classes, ctx);
                let mut tail = Vec::new();
                // HIR表达式分配次序不是执行次序，CFG仍保源码从外到内的测试顺序。
                for clause in branch.elif_else_clauses.iter().rev() {
                    let body = lower_items(&clause.body, classes, ctx);
                    tail = if let Some(test) = &clause.test {
                        vec![ClassItem {
                            kind: ClassItemKind::If {
                                test: ctx.lower_expr(test),
                                body,
                                orelse: tail,
                            },
                            range: clause.range,
                        }]
                    } else {
                        body
                    };
                }
                ClassItemKind::If {
                    test,
                    body,
                    orelse: tail,
                }
            }
            _ => {
                reject(ctx, statement, "类体内暂不支持该语句");
                continue;
            }
        };
        items.push(ClassItem {
            kind,
            range: statement.range(),
        });
    }
    items
}

fn lower_method_metadata(def: &ast::StmtFunctionDef, func: FuncId, ctx: &mut ExprLowerCtx<'_>) {
    let mut defaults = Vec::new();
    for param in def
        .parameters
        .posonlyargs
        .iter()
        .chain(&def.parameters.args)
    {
        defaults.push(param.default.as_deref().map(|expr| ctx.lower_expr(expr)));
    }
    if def.parameters.vararg.is_some() {
        defaults.push(None);
    }
    for param in &def.parameters.kwonlyargs {
        defaults.push(param.default.as_deref().map(|expr| ctx.lower_expr(expr)));
    }
    if def.parameters.kwarg.is_some() {
        defaults.push(None);
    }
    ctx.nested_defaults.defaults.insert(func, defaults);
    let mut annotations = Vec::new();
    for param in def.parameters.iter() {
        if let Some(expr) = param.annotation() {
            annotations.push((Name::from(param.name().as_str()), annotation(ctx, expr)));
        }
    }
    if let Some(expr) = &def.returns {
        annotations.push((Name::from("return"), annotation(ctx, expr)));
    }
    ctx.nested_defaults.annotations.insert(func, annotations);
}
fn annotation(ctx: &mut ExprLowerCtx<'_>, expr: &ast::Expr) -> ExprId {
    if ctx.global_scope.postponed_annotations {
        crate::annotation_format::lower(expr, ctx.file, ctx.body, ctx.diagnostics)
    } else {
        ctx.lower_expr(expr)
    }
}
fn reject(ctx: &mut ExprLowerCtx<'_>, statement: &ast::Stmt, label: &str) {
    ctx.diagnostics
        .push(crate::class::unsupported_class_statement(
            ctx.file,
            statement.range(),
            label,
        ));
}

pub(crate) fn apply(
    classes: &mut Arena<Class>,
    metadata: &mut crate::definition_metadata::DefinitionMetadata,
) {
    for id in metadata.class_cell_reads.drain() {
        classes[id].has_class_cell = true;
    }
    for (id, definition) in metadata.lexical_classes.drain() {
        let class = &mut classes[id];
        class.base = definition.base;
        class.ordinary_mi_bases = definition.ordinary_mi_bases;
        class.decorators = definition.decorators;
        class.body = definition.body;
        class.has_annotations = definition.annotations;
        if let Some(lexical) = &mut class.lexical {
            lexical.named_tuple = definition.named_tuple;
            lexical.target = Some(definition.target);
        }
    }
}
