//! 实例模块首切的完整 AST 预检；不可达代码也不能绕过能力边界。
//! 环境裸名与属性标识符分别设能力边界；动态 getattr 的能力仍由运行时约束。
use ryupy_base::{Diagnostic, FileId, Ranged, Span, TextRange};
use ryupy_syntax::ast;
use ryupy_syntax::ast::visitor::{Visitor, walk_except_handler, walk_expr, walk_stmt};

pub(crate) fn validate(
    body: &[ast::Stmt],
    file: FileId,
    capabilities: ryupy_base::InstanceCapabilities,
) -> Vec<Diagnostic> {
    // catalog/自动选择、入口及旁路查询沿用旧资格，不因下游局部语义而扩大选图。
    validate_profile(body, file, capabilities, false, None)
}

pub(crate) fn validate_profile(
    body: &[ast::Stmt],
    file: FileId,
    capabilities: ryupy_base::InstanceCapabilities,
    ordinary: bool,
    direct: Option<crate::instance_factory::Site<'_>>,
) -> Vec<Diagnostic> {
    let mut check = Check {
        top_sites: crate::module_top_exec::sites(body, capabilities.module_top_exec),
        direct: direct.filter(|_| {
            ordinary
                && capabilities
                    == ryupy_base::InstanceCapabilities {
                        aot_class_guards: capabilities.aot_class_guards,
                        ordinary_name_handlers: true,
                        relative_from_import: true,
                        ..Default::default()
                    }
        }),
        // 不拓宽 catalog、预检 (ordinary=false)、provider 或直接全局准入。
        native_coroutines: cfg!(feature = "native-coroutines")
            && ordinary
            && !capabilities.package_globals
            && !capabilities.provider_namespace
            && !capabilities.entry_namespace
            && !capabilities.direct_globals,
        async_receiver: None,
        ordinary_locals: ordinary
            && capabilities.relative_from_import
            && capabilities.ordinary_name_handlers
            && !capabilities.package_globals
            && !capabilities.entry_namespace
            && !capabilities.provider_namespace
            && !capabilities.direct_globals,
        nonlocals: Vec::new(),
        handler: Handler::Outside,
        requirements: Vec::new(),
        scope: Default::default(),
        generator: false,
        direct_globals: capabilities.direct_globals,
        package_globals: capabilities.package_globals,
        entry_namespace: capabilities.entry_namespace,
        provider_namespace: capabilities.provider_namespace,
    };
    for statement in body {
        check.visit_stmt(statement);
    }
    check
        .requirements
        .into_iter()
        .filter_map(|(range, requirement)| {
            let feature = match requirement {
                Requirement::OrdinaryNameHandler if capabilities.ordinary_name_handlers => {
                    return None;
                }
                Requirement::OrdinaryNameHandler => "普通Name/bare except handler".to_owned(),
                Requirement::RelativeFrom if capabilities.relative_from_import => return None,
                Requirement::RelativeFrom => "相对导入".to_owned(),
                Requirement::Unsupported(feature) => feature,
            };
            Some(
                Diagnostic::error(
                    Span::new(file, range),
                    format!("实例模块首切暂不支持{feature}"),
                )
                .with_code("E0100"),
            )
        })
        .collect()
}

enum Requirement {
    OrdinaryNameHandler,
    RelativeFrom,
    Unsupported(String),
}

#[derive(Default)]
enum Handler {
    #[default]
    Outside,
    Named(crate::Name),
    Other,
}

struct Check<'s> {
    top_sites: rustc_hash::FxHashSet<TextRange>,
    direct: Option<crate::instance_factory::Site<'s>>,
    native_coroutines: bool,
    async_receiver: Option<crate::Name>,
    handler: Handler,
    ordinary_locals: bool,
    nonlocals: Vec<crate::Name>,
    requirements: Vec<(TextRange, Requirement)>,
    scope: crate::module_deletions::DeleteScope,
    generator: bool,
    direct_globals: bool,
    package_globals: bool,
    entry_namespace: bool,
    provider_namespace: bool,
}

impl Check<'_> {
    fn reject(&mut self, range: TextRange, feature: &str) {
        self.requirements
            .push((range, Requirement::Unsupported(feature.to_owned())));
    }

    fn ordinary_local(&self, target: &str) -> bool {
        self.ordinary_locals
            && !self.generator
            && matches!(
                self.scope,
                crate::module_deletions::DeleteScope::Function(_)
            )
            && !self.scope.owns_module_name(target)
            && !self.nonlocals.iter().any(|n| n.as_str() == target)
    }

    // 仅普通具名处理器单目标；捕获槽仍须经过实际词法解析的 allow_cell_delete 检查。
    fn handler_delete(&self, targets: &[ast::Expr]) -> bool {
        let (Handler::Named(alias), [ast::Expr::Name(target)]) = (&self.handler, targets) else {
            return false;
        };
        alias.as_str() != target.id.as_str() && self.ordinary_local(target.id.as_str())
    }

    fn local_annotation(&self, annotation: &ast::StmtAnnAssign) -> bool {
        let ast::Expr::Name(target) = annotation.target.as_ref() else {
            return false;
        };
        annotation.simple
            && self.ordinary_local(target.id.as_str())
            // future 只查直接作用域；隐藏海象仍可改变外层符号。局部准入宁可拒绝独立 lambda。
            && !crate::annotation_stmts::contains_named_expression(&annotation.annotation)
            && crate::annotation_stmts::invalid_postponed_annotation(&annotation.annotation).is_none()
    }

    fn name(&mut self, name: &str, range: TextRange) {
        if self.provider_namespace && name == "__import__" {
            return;
        }
        if matches!(
            name,
            "__classcell__"
                | "globals"
                | "locals"
                | "vars"
                | "eval"
                | "exec"
                | "compile"
                | "__import__"
        ) {
            self.reject(range, &format!("环境名字 `{name}` 的读写"));
        }
    }
}

impl<'a> Visitor<'a> for Check<'_> {
    fn visit_stmt(&mut self, statement: &'a ast::Stmt) {
        // 在进入 def 前检查直接词法父作用域。模块函数和方法内的嵌套
        // 协程没有本候选证明的接收者合同，不能借同文件的类获得资格。
        let coroutine_method = self.native_coroutines
            && matches!(self.scope, crate::module_deletions::DeleteScope::Class);
        let previous_generator = self.generator;
        let previous_receiver = match statement {
            ast::Stmt::FunctionDef(def) => Some(std::mem::replace(
                &mut self.async_receiver,
                if coroutine_method && def.is_async {
                    def.parameters
                        .posonlyargs
                        .iter()
                        .chain(&def.parameters.args)
                        .next()
                        .map(|p| crate::Name::from(p.parameter.name.as_str()))
                } else {
                    None
                },
            )),
            ast::Stmt::ClassDef(_) => Some(self.async_receiver.take()),
            _ => None,
        };
        let previous_nonlocals = match statement {
            ast::Stmt::FunctionDef(def) if self.ordinary_locals => Some(std::mem::replace(
                &mut self.nonlocals,
                crate::closures_find::collect_nonlocal_names(&def.body),
            )),
            _ => None,
        };
        match statement {
            ast::Stmt::FunctionDef(def) => {
                self.generator = crate::generator_scan::contains_yield(&def.body)
            }
            ast::Stmt::ClassDef(_) => self.generator = false,
            _ => {}
        }
        let saved = crate::module_deletions::DeleteScope::enter(statement)
            .map(|scope| std::mem::replace(&mut self.scope, scope));
        let outer_handler = saved.as_ref().map(|_| std::mem::take(&mut self.handler));
        match statement {
            ast::Stmt::FunctionDef(def)
                if def.is_async
                    && !coroutine_method
                    && !self.direct.is_some_and(|site| std::ptr::eq(site.0, def))
                    && (!self.provider_namespace || !cfg!(feature = "native-coroutines")) =>
            {
                self.reject(statement.range(), "异步函数")
            }
            ast::Stmt::FunctionDef(def) if def.type_params.is_some() => {
                self.reject(def.range, "PEP695 泛型函数的注解作用域");
            }
            ast::Stmt::ClassDef(class) if class.type_params.is_some() => {
                self.reject(class.range, "PEP695 泛型类的注解作用域");
            }
            ast::Stmt::AnnAssign(_) if self.provider_namespace => {}
            ast::Stmt::AnnAssign(a) if self.local_annotation(a) => {}
            ast::Stmt::AnnAssign(_)
                if self.entry_namespace
                    && matches!(self.scope, crate::module_deletions::DeleteScope::Class) => {}
            ast::Stmt::AnnAssign(_) | ast::Stmt::TypeAlias(_) => {
                self.reject(statement.range(), "注解与类型别名")
            }
            ast::Stmt::Delete(delete) if self.handler_delete(&delete.targets) => {}
            ast::Stmt::Delete(delete)
                if matches!(delete.targets.as_slice(), [ast::Expr::Name(name)]
                    if self.async_receiver.as_ref().is_some_and(|r| r.as_str()==name.id.as_str())) =>
                {}
            ast::Stmt::Delete(delete) => {
                for target in &delete.targets {
                    if !matches!(target, ast::Expr::Name(name) if self.scope.owns_module_name(name.id.as_str()))
                        && !(self.provider_namespace
                            && matches!(target, ast::Expr::Attribute(_) | ast::Expr::Subscript(_)))
                    {
                        self.reject(target.range(), "非模块/global裸名del目标");
                    }
                }
            }
            ast::Stmt::Import(_) | ast::Stmt::ImportFrom(_)
                if self.provider_namespace
                    && matches!(self.scope, crate::module_deletions::DeleteScope::Class) =>
            {
                self.reject(statement.range(), "class import需要真实prepared namespace");
            }
            ast::Stmt::ImportFrom(import) if import.level != 0 => self
                .requirements
                .push((statement.range(), Requirement::RelativeFrom)),
            ast::Stmt::Global(global) => {
                for name in &global.names {
                    if name.as_str() != "globals" || !self.direct_globals {
                        self.name(name.as_str(), name.range());
                    }
                }
            }
            ast::Stmt::Nonlocal(nonlocal) => {
                for name in &nonlocal.names {
                    if name.as_str() == "__class__" {
                        self.reject(name.range(), "nonlocal __class__ 的显式类 cell 协议");
                    } else {
                        self.name(name.as_str(), name.range());
                    }
                }
            }
            ast::Stmt::FunctionDef(def) if def.name.as_str() == "__classcell__" => {
                self.reject(def.name.range(), "显式 __classcell__ 类创建协议");
            }
            ast::Stmt::ClassDef(class) if class.name.as_str() == "__classcell__" => {
                self.reject(class.name.range(), "显式 __classcell__ 类创建协议");
            }
            _ => {}
        }
        // 即使整个语句被拒绝，仍扫描所有子节点，统一报告隐藏的非法结构。
        walk_stmt(self, statement);
        self.generator = previous_generator;
        if let Some(receiver) = previous_receiver {
            self.async_receiver = receiver;
        }
        if let Some(names) = previous_nonlocals {
            self.nonlocals = names;
        }
        if let Some(handler) = outer_handler {
            self.handler = handler;
        }
        if let Some(scope) = saved {
            self.scope = scope;
        }
    }

    fn visit_expr(&mut self, expression: &'a ast::Expr) {
        match expression {
            ast::Expr::Call(call) if self.top_sites.contains(&call.range()) => return,
            ast::Expr::Call(call)
                if self.direct_globals
                    && (!self.generator || self.provider_namespace)
                    && !matches!(self.scope, crate::module_deletions::DeleteScope::Class)
                    && call.arguments.args.is_empty()
                    && call.arguments.keywords.is_empty()
                    && matches!(call.func.as_ref(), ast::Expr::Name(name) if name.id.as_str() == "globals") =>
            {
                // 只跳过此处callee读取的环境NI；其实际LEGB值仍由HIR正常降低。
                return;
            }
            ast::Expr::Name(name)
                if self.direct_globals
                    && name.id.as_str() == "globals"
                    && !matches!(name.ctx, ast::ExprContext::Load) => {}
            // 只有能证明急切推导式继承当前frame builtins的两条路径可准入。
            ast::Expr::ListComp(_) | ast::Expr::SetComp(_) | ast::Expr::DictComp(_)
                if !self.provider_namespace && !self.package_globals =>
            {
                self.reject(expression.range(), "急切推导式的frame环境继承")
            }
            // A1明确不迁移惰性推导式；仅新能力域拒绝，保留旧实例/Legacy资格。
            ast::Expr::Generator(_) if self.direct_globals && !self.provider_namespace => {
                self.reject(expression.range(), "直接globals能力域的生成器表达式")
            }
            ast::Expr::Name(name) if name.id.as_str() == "__debug__" => {
                // 这是编译期语言常量，不能伪装成可由实例字典遮蔽的普通名字。
                self.reject(name.range, "语言常量 __debug__");
            }
            ast::Expr::Name(name) => self.name(name.id.as_str(), name.range),
            // 这三个属性名没有专用 frame 协议，走已有的通用属性读写/调用即可。
            // 不能把 re.compile 或任意对象的同名属性误当环境裸名；receiver 仍递归预检。
            // 其它环境属性仍保守禁用，这是尚未验收的能力边界，不是裸名语义。
            ast::Expr::Attribute(attribute) if attribute.attr.as_str() == "__class__" => {
                self.reject(
                    attribute.attr.range(),
                    "属性 __class__ 协议；词法裸名 cell 与属性不同",
                );
            }
            ast::Expr::Attribute(attribute)
                if !matches!(attribute.attr.as_str(), "compile" | "exec" | "eval")
                    && !(self.provider_namespace && attribute.attr.as_str() == "__import__") =>
            {
                self.name(attribute.attr.as_str(), attribute.attr.range());
            }
            _ => {}
        }
        walk_expr(self, expression);
    }

    fn visit_except_handler(&mut self, handler: &'a ast::ExceptHandler) {
        let ast::ExceptHandler::ExceptHandler(except) = handler;
        if (self.generator && !self.provider_namespace)
            || matches!(self.scope, crate::module_deletions::DeleteScope::Class)
        {
            self.reject(handler.range(), "生成器或类体源码except handler");
        } else if except.type_.as_ref().is_some_and(|target| {
            !matches!(target.as_ref(), ast::Expr::Name(_))
                && !(self.provider_namespace && crate::exception_targets::supported_target(target))
        }) {
            self.reject(handler.range(), "非Name/bare except目标");
        } else {
            self.requirements
                .push((handler.range(), Requirement::OrdinaryNameHandler));
        }
        let next = match (&self.handler, except.type_.as_deref(), &except.name) {
            (Handler::Outside, Some(ast::Expr::Name(_)), Some(alias))
                if self.ordinary_local(alias.as_str()) =>
            {
                Handler::Named(crate::Name::from(alias.as_str()))
            }
            _ => Handler::Other,
        };
        let outer = std::mem::replace(&mut self.handler, next);
        walk_except_handler(self, handler);
        self.handler = outer;
    }

    fn visit_parameter(&mut self, parameter: &'a ast::Parameter) {
        if parameter.name.as_str() == "__classcell__" {
            self.reject(parameter.name.range(), "显式 __classcell__ 类创建协议");
        }
        ryupy_syntax::ast::visitor::walk_parameter(self, parameter);
    }

    fn visit_alias(&mut self, alias: &'a ast::Alias) {
        // 导入别名也是对环境的真实写入，不仅检查普通 Name 表达式。
        for name in alias.name.as_str().split('.') {
            self.name(name, alias.name.range());
        }
        if let Some(name) = &alias.asname {
            self.name(name.as_str(), name.range());
        }
    }
}
