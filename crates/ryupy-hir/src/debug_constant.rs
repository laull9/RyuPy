//! __debug__ 是编译期常量，不是全局槽。绑定检查覆盖死分支及不产生普通赋值表达式的语法。
use ryupy_base::{Diagnostic, FileId, Span, TextRange};
use ryupy_syntax::ast::{
    self,
    visitor::{self, Visitor},
};

pub(crate) fn validate(file: FileId, body: &[ast::Stmt], errors: &mut Vec<Diagnostic>) {
    Check { file, errors }.visit_body(body);
}

struct Check<'a> {
    file: FileId,
    errors: &'a mut Vec<Diagnostic>,
}

impl Check<'_> {
    fn binding(&mut self, name: &ast::Identifier) {
        if name.as_str() == "__debug__" {
            self.reject(name.range, false);
        }
    }

    fn reject(&mut self, range: TextRange, delete: bool) {
        let op = if delete { "删除" } else { "绑定" };
        self.errors.push(
            Diagnostic::error(
                Span::new(self.file, range),
                format!("不能{op}语言常量 __debug__"),
            )
            .with_code("E0100"),
        );
    }
}

impl<'a> Visitor<'a> for Check<'_> {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        match stmt {
            ast::Stmt::ClassDef(c) => self.binding(&c.name),
            ast::Stmt::FunctionDef(f) => self.binding(&f.name),
            // CPython 3.12 的属性增强赋值并不绑定裸名，普通属性写入会报语法错误。
            ast::Stmt::AugAssign(a) => {
                if let ast::Expr::Attribute(attr) = &*a.target {
                    self.visit_expr(&attr.value);
                    self.visit_expr(&a.value);
                    return;
                }
            }
            _ => {}
        }
        visitor::walk_stmt(self, stmt);
    }

    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        match expr {
            ast::Expr::Name(n)
                if n.id.as_str() == "__debug__"
                    && matches!(n.ctx, ast::ExprContext::Store | ast::ExprContext::Del) =>
            {
                self.reject(n.range, n.ctx == ast::ExprContext::Del)
            }
            ast::Expr::Attribute(a) if a.ctx == ast::ExprContext::Store => self.binding(&a.attr),
            _ => {}
        }
        visitor::walk_expr(self, expr);
    }

    fn visit_parameter(&mut self, p: &'a ast::Parameter) {
        self.binding(&p.name);
        visitor::walk_parameter(self, p);
    }

    fn visit_type_param(&mut self, p: &'a ast::TypeParam) {
        self.binding(p.name());
        visitor::walk_type_param(self, p);
    }

    fn visit_alias(&mut self, alias: &'a ast::Alias) {
        if let Some(name) = &alias.asname {
            self.binding(name);
        } else if alias.name.as_str().split('.').next() == Some("__debug__") {
            self.reject(alias.name.range, false);
        }
    }

    fn visit_except_handler(&mut self, handler: &'a ast::ExceptHandler) {
        let ast::ExceptHandler::ExceptHandler(h) = handler;
        if let Some(name) = &h.name {
            self.binding(name);
        }
        visitor::walk_except_handler(self, handler);
    }

    fn visit_keyword(&mut self, kw: &'a ast::Keyword) {
        if let Some(name) = &kw.arg {
            self.binding(name);
        }
        visitor::walk_keyword(self, kw);
    }

    fn visit_pattern(&mut self, pattern: &'a ast::Pattern) {
        let name = match pattern {
            ast::Pattern::MatchAs(p) => p.name.as_ref(),
            ast::Pattern::MatchStar(p) => p.name.as_ref(),
            ast::Pattern::MatchMapping(p) => p.rest.as_ref(),
            _ => None,
        };
        if let Some(n) = name {
            self.binding(n);
        }
        visitor::walk_pattern(self, pattern);
    }

    fn visit_pattern_keyword(&mut self, kw: &'a ast::PatternKeyword) {
        self.binding(&kw.attr);
        visitor::walk_pattern_keyword(self, kw);
    }
}

#[cfg(test)]
mod tests {
    fn check(source: &str, reject: bool) {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("debug.py", source);
        let (parsed, errors) = ryupy_syntax::parse_for_version(
            file,
            source,
            super::ast::PySourceType::Python,
            super::ast::PythonVersion::PY312,
        );
        assert!(errors.is_empty(), "{source}: {errors:?}");
        let mut diagnostics = Vec::new();
        super::validate(file, &parsed.module.body, &mut diagnostics);
        assert_eq!(
            diagnostics
                .iter()
                .any(|d| d.code == Some("E0100") && d.message.contains("__debug__")),
            reject,
            "{source}: {diagnostics:?}"
        );
    }

    #[test]
    fn debug_binding_is_illegal_even_in_dead_code() {
        for source in [
            "if False: __debug__ = False",
            "__debug__: int",
            "__debug__ += 1",
            "del __debug__",
            "(__debug__ := False)",
            "def __debug__(): pass",
            "class __debug__: pass",
            "def f(__debug__): pass",
            "def f(*__debug__): pass",
            "lambda **__debug__: None",
            "def f[__debug__](): pass",
            "type __debug__ = int",
            "import __debug__.sub",
            "from m import x as __debug__",
            "try: pass\nexcept Exception as __debug__: pass",
            "match x:\n case [*__debug__]: pass",
            "match x:\n case C(__debug__=v): pass",
            "[x for __debug__ in xs]",
            "with c as __debug__: pass",
            "obj.__debug__ = 1",
            "f(__debug__=3)",
        ] {
            check(source, true);
        }
    }

    #[test]
    fn debug_reads_are_not_bindings() {
        for source in [
            "global __debug__\nprint(__debug__)",
            "import __debug__ as x",
            "from m import __debug__ as x",
            "obj.__debug__ += 1",
            "del obj.__debug__",
            "f(**{'__debug__': 1})",
        ] {
            check(source, false);
        }
    }
}
