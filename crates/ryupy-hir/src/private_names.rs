//! 仅普通模块顶层类。进入类体后词法私名贯穿方法、闭包和参数；
//! 不改写原源码、字符串、调用的关键字标签、定义的函数名或类头表达式。
use std::cell::RefCell;

use crate::hir::Name;
use ryupy_base::{Diagnostic, FileId, Span, TextRange};
use ryupy_syntax::ParsedModule;
use ryupy_syntax::ast;
use ryupy_syntax::ast::visitor::transformer::{
    Transformer, walk_except_handler, walk_expr, walk_parameter, walk_pattern, walk_stmt,
};

fn is_private(name: &str) -> bool {
    name.starts_with("__") && !name.ends_with("__") && !name.contains('.')
}

fn private_name(owner: &str, name: &str) -> Option<String> {
    let owner = owner.trim_start_matches('_');
    (!owner.is_empty() && is_private(name)).then(|| format!("_{owner}{name}"))
}

pub(crate) fn binding(owner: &str, name: Name) -> Name {
    private_name(owner, name.as_str()).map_or(name, |rewritten| Name(rewritten.into()))
}

pub(crate) fn rewrite(parsed: &ParsedModule, diagnostics: &mut Vec<Diagnostic>) -> ParsedModule {
    let mut parsed = ParsedModule {
        file: parsed.file,
        module: parsed.module.clone(),
    };
    let diagnostics = RefCell::new(diagnostics);
    Scope {
        owner: None,
        in_function: false,
        file: parsed.file,
        diagnostics: &diagnostics,
    }
    .visit_body(&mut parsed.module.body);
    parsed
}

struct Scope<'a, 'b> {
    owner: Option<&'a str>,
    in_function: bool,
    file: FileId,
    diagnostics: &'a RefCell<&'b mut Vec<Diagnostic>>,
}

impl Scope<'_, '_> {
    fn rewrite(&self, name: &mut ast::name::Name) {
        if let Some(owner) = self.owner
            && let Some(rewritten) = private_name(owner, name.as_str())
        {
            *name = rewritten.into();
        }
    }

    fn reject(&self, name: &str, range: TextRange) {
        self.unsupported(name, range, "私名功能暂不接收私有局部函数或隐式导入绑定");
    }

    fn unsupported(&self, name: &str, range: TextRange, reason: &'static str) {
        if self
            .owner
            .is_some_and(|owner| private_name(owner, name).is_some())
        {
            self.diagnostics
                .borrow_mut()
                .push(Diagnostic::error(Span::new(self.file, range), reason).with_code("E0100"));
        }
    }
}

impl Transformer for Scope<'_, '_> {
    fn visit_stmt(&self, stmt: &mut ast::Stmt) {
        match stmt {
            ast::Stmt::ClassDef(class) => {
                // 非模块类仍走既有 lexical_private 结构拒绝，不擅自开启其布局。
                if self.owner.is_none() {
                    let scope = Scope {
                        owner: Some(class.name.as_str()),
                        ..*self
                    };
                    if let Some(params) = &mut class.type_params {
                        scope.visit_type_params(params);
                    }
                    scope.visit_body(&mut class.body);
                }
                return;
            }
            ast::Stmt::FunctionDef(function) => {
                if self.owner.is_none() {
                    return;
                }
                if self.in_function {
                    self.reject(function.name.as_str(), function.name.range);
                }
                // 方法在 class_body 中按独立键绑定，不能改掉 function.__name__。
                walk_stmt(
                    &Scope {
                        in_function: true,
                        ..*self
                    },
                    stmt,
                );
                return;
            }
            ast::Stmt::ImportFrom(import) => {
                if let Some(module) = &import.module {
                    self.unsupported(
                        module.as_str(),
                        module.range,
                        "私名功能暂不接收私有导入来源",
                    );
                }
            }
            ast::Stmt::Global(decl) => {
                for name in &mut decl.names {
                    self.rewrite(&mut name.id);
                }
            }
            ast::Stmt::Nonlocal(decl) => {
                for name in &mut decl.names {
                    self.rewrite(&mut name.id);
                }
            }
            _ => {}
        }
        walk_stmt(self, stmt);
    }

    // 生产 parser 仍按 3.11 发 E0002。版本化解析入口也不能只改引用却丢失声明身份。
    fn visit_type_params(&self, params: &mut ast::TypeParams) {
        for param in &params.type_params {
            let name = param.name();
            self.unsupported(name.as_str(), name.range, "私名功能暂不接收私有类型参数");
        }
    }

    fn visit_pattern(&self, pattern: &mut ast::Pattern) {
        // 现有 HIR 尚未实现 match。不要仅改 case body 而遗漏裸捕获槽。
        // MatchClass 的关键字属性和调用标签一样是字面量，不能按捕获处理。
        let capture = match pattern {
            ast::Pattern::MatchAs(p) => p.name.as_ref(),
            ast::Pattern::MatchStar(p) => p.name.as_ref(),
            ast::Pattern::MatchMapping(p) => p.rest.as_ref(),
            _ => None,
        };
        if let Some(name) = capture {
            self.unsupported(name.as_str(), name.range, "私名功能暂不接收模式捕获");
        }
        walk_pattern(self, pattern);
    }

    fn visit_except_handler(&self, handler: &mut ast::ExceptHandler) {
        let ast::ExceptHandler::ExceptHandler(inner) = handler;
        if let Some(name) = &mut inner.name {
            self.rewrite(&mut name.id);
        }
        walk_except_handler(self, handler);
    }

    fn visit_alias(&self, alias: &mut ast::Alias) {
        if let Some(name) = &mut alias.asname {
            // 带 as 时 CPython 仍会改写单段源名；未同步静态依赖图前不能悄悄导入另一对象。
            self.unsupported(
                alias.name.as_str(),
                alias.name.range,
                "私名功能暂不接收私有导入来源",
            );
            self.rewrite(&mut name.id);
        } else {
            self.reject(
                alias.name.as_str().split('.').next().unwrap_or(""),
                alias.range,
            );
        }
    }

    fn visit_parameter(&self, parameter: &mut ast::Parameter) {
        self.rewrite(&mut parameter.name.id);
        walk_parameter(self, parameter);
    }

    fn visit_expr(&self, expr: &mut ast::Expr) {
        if self.owner.is_none() {
            return;
        }
        match expr {
            ast::Expr::Attribute(attribute) => self.rewrite(&mut attribute.attr.id),
            ast::Expr::Name(name) => self.rewrite(&mut name.id),
            _ => {}
        }
        walk_expr(self, expr);
    }
}
