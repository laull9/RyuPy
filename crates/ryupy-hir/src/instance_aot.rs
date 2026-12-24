//! 显式普通实例的 AOT 窄域：完整 AST 检查，不改变 JIT 或自动试点的资格。
use ryupy_base::{Diagnostic, Ranged, Span, TextRange};
use ryupy_syntax::ast::visitor::{Visitor, walk_expr, walk_stmt};
use ryupy_syntax::{ParsedModule, ast};

/// 资源来源由 driver 验证；这里只验证语法，并保留全部既有实例限制。
pub fn validate_instance_aot(parsed: &ParsedModule) -> Vec<Diagnostic> {
    validate_instance_aot_direct_globals(parsed, false)
}

/// 仅显式普通实例可选择直接globals；其它AOT语法守卫完全共用。
pub fn validate_instance_aot_direct_globals(
    parsed: &ParsedModule,
    direct_globals: bool,
) -> Vec<Diagnostic> {
    validate_profile(parsed, direct_globals, false, None, false, false)
}

/// 显式inspect provider只放开急切注解语法；driver随后必须验证真实Dynamic ABI与context无逃逸。
pub fn validate_instance_aot_inspect_profile(
    parsed: &ParsedModule,
    direct_globals: bool,
) -> Vec<Diagnostic> {
    validate_profile(parsed, direct_globals, true, None, false, false)
}

#[doc(hidden)]
pub fn validate_instance_factory_aot(
    parsed: &ParsedModule,
    site: crate::instance_factory::Site<'_>,
) -> Vec<Diagnostic> {
    validate_profile(parsed, false, false, Some(site), false, false)
}

/// 默认包允许急切推导式继承定义点环境，不借用 provider 或普通实例的类放行门。
pub fn validate_package_aot_direct_globals(parsed: &ParsedModule) -> Vec<Diagnostic> {
    validate_profile(parsed, true, false, None, true, false)
}

/// 仅新的真实普通硬文件直接globals需求可用；不放宽显式、包或其它自动资格。
pub fn validate_instance_aot_nested_direct_globals(parsed: &ParsedModule) -> Vec<Diagnostic> {
    validate_profile(parsed, true, false, None, false, true)
}

/// 独立显式普通嵌套定义：复用严格词法域，但绝不授予直接 globals()。
pub fn validate_instance_aot_owned_closures(parsed: &ParsedModule) -> Vec<Diagnostic> {
    validate_profile(parsed, false, false, None, false, true)
}

fn validate_profile(
    parsed: &ParsedModule,
    direct_globals: bool,
    introspection_profile: bool,
    direct: Option<crate::instance_factory::Site<'_>>,
    package_globals: bool,
    nested_direct: bool,
) -> Vec<Diagnostic> {
    let mut errors = crate::instance_globals::validate_profile(
        &parsed.module.body,
        parsed.file,
        ryupy_base::InstanceCapabilities {
            stable_star: Default::default(),
            package_globals,
            provider_namespace: false,
            entry_namespace: false,
            aot_class_guards: !package_globals,
            direct_globals,
            owned_closure_reflection: nested_direct,
            ordinary_name_handlers: true,
            relative_from_import: true,
        },
        !introspection_profile,
        direct,
    );
    let mut scan = Scan {
        introspection_profile,
        nested_direct,
        ..Default::default()
    };
    for statement in &parsed.module.body {
        scan.visit_stmt(statement);
    }
    if scan.functions == 0 {
        scan.reject(TextRange::default(), "NoFunction：至少需要一个普通动态 def");
    }
    if nested_direct && scan.nested_functions == 0 {
        scan.reject(TextRange::default(), "缺少同步词法嵌套def");
    }
    errors.extend(scan.rejected.into_iter().map(|(range, reason)| {
        Diagnostic::error(
            Span::new(parsed.file, range),
            format!("显式实例 AOT 首切不支持{reason}"),
        )
        .with_code("E0100")
    }));
    errors
}

#[derive(Default)]
struct Scan {
    introspection_profile: bool,
    nested_direct: bool,
    nested_functions: usize,
    function_depth: usize,
    class_depth: usize,
    functions: usize,
    rejected: Vec<(TextRange, &'static str)>,
}
impl Scan {
    fn reject(&mut self, range: TextRange, reason: &'static str) {
        self.rejected.push((range, reason));
    }
}
impl<'a> Visitor<'a> for Scan {
    fn visit_stmt(&mut self, statement: &'a ast::Stmt) {
        match statement {
            ast::Stmt::ClassDef(class) => {
                if self.nested_direct {
                    self.reject(class.range, "嵌套直接globals候选的类域");
                }
                if self.function_depth != 0 || self.class_depth != 0 {
                    self.reject(class.range, "嵌套class");
                }
                if !class.decorator_list.is_empty() || class.type_params.is_some() {
                    self.reject(class.range, "类装饰器/类型参数");
                }
                if class
                    .arguments
                    .as_ref()
                    .is_some_and(|args| !args.keywords.is_empty() || args.args.len() > 1)
                {
                    self.reject(class.range, "类关键字/元类/多重继承");
                }
            }
            ast::Stmt::FunctionDef(def) => {
                if self.function_depth != 0 {
                    if self.nested_direct && self.class_depth == 0 && !def.is_async {
                        self.nested_functions += 1;
                    } else {
                        self.reject(def.range, "嵌套 def");
                    }
                } else {
                    self.functions += 1;
                }
                if self.class_depth != 0
                    && (!def.decorator_list.is_empty() || forbidden_class_name(def.name.as_str()))
                {
                    self.reject(def.range, "类方法装饰器/未支持类协议");
                }
                if !self.introspection_profile
                    && def.returns.is_some()
                    && def.parameters.vararg.is_none()
                    && def.parameters.kwarg.is_none()
                    && def.parameters.iter().all(|p| p.annotation().is_some())
                {
                    self.reject(def.range, "完整 typed 签名");
                }
            }
            _ => {}
        }
        // 默认值、装饰器和不可达分支同样递归；不使用运行期可达性放宽域。
        let function = matches!(statement, ast::Stmt::FunctionDef(_));
        let class = matches!(statement, ast::Stmt::ClassDef(_));
        self.function_depth += usize::from(function);
        self.class_depth += usize::from(class);
        walk_stmt(self, statement);
        self.function_depth -= usize::from(function);
        self.class_depth -= usize::from(class);
    }

    fn visit_expr(&mut self, expression: &'a ast::Expr) {
        if self.class_depth != 0 && self.function_depth == 0 {
            if let ast::Expr::Name(name) = expression {
                if matches!(name.ctx, ast::ExprContext::Store | ast::ExprContext::Del)
                    && forbidden_class_name(name.id.as_str())
                {
                    self.reject(name.range, "类namespace未支持协议绑定");
                }
            }
        }
        match expression {
            ast::Expr::Lambda(lambda)
                if self.nested_direct || !crate::instance_aot_lambda::eligible(lambda) =>
            {
                self.reject(expression.range(), "参数闭合白名单以外的 lambda");
            }
            ast::Expr::Yield(_) | ast::Expr::YieldFrom(_) | ast::Expr::Generator(_) => {
                self.reject(expression.range(), "yield / 生成器表达式");
            }
            _ => {}
        }
        walk_expr(self, expression);
    }
}

// 词法禁用不替代Runtime对动态父链/字段值类型的真实检查。
fn forbidden_class_name(name: &str) -> bool {
    matches!(
        name,
        "__slots__"
            | "__getattribute__"
            | "__getattr__"
            | "__setattr__"
            | "__delattr__"
            | "__init_subclass__"
            | "__class_getitem__"
            | "__mro_entries__"
            | "__set_name__"
    )
}
