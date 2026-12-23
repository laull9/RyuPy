//! 显式普通来源试验。只授予本树唯一的直接声明；名字不用于认领别的节点。
use ryupy_syntax::ParsedModule;
use ryupy_syntax::ast::{
    self,
    visitor::{self, Visitor},
};

#[derive(Clone, Copy)]
pub struct Site<'a>(pub(crate) &'a ast::StmtFunctionDef);

impl<'a> Site<'a> {
    pub fn declaration(self) -> &'a ast::StmtFunctionDef {
        self.0
    }

    // 来源角色、显式请求与运行模式由 driver 另证。不得把该结果用于其它 AST。
    pub fn select(parsed: &'a ParsedModule) -> Option<Self> {
        let body = &parsed.module.body;
        let mut direct = body.iter().filter_map(|stmt| match stmt {
            ast::Stmt::FunctionDef(f) if f.is_async => Some(f),
            _ => None,
        });
        let site = direct.next()?;
        let p = &site.parameters;
        if !cfg!(feature = "native-instance-factory")
            || direct.next().is_some()
            || !site.decorator_list.is_empty()
            || site.type_params.is_some()
            || site.returns.is_some()
            || !p.posonlyargs.is_empty()
            || !p.kwonlyargs.is_empty()
            || p.kwarg.is_some()
            || p.vararg.is_some()
            || p.iter().any(|arg| arg.annotation().is_some())
            || matches!(site.body.first(), Some(ast::Stmt::Expr(e))
                if matches!(e.value.as_ref(), ast::Expr::StringLiteral(_)))
            || crate::generator_scan::contains_yield(&site.body)
        {
            return None;
        }
        let mut scan = Scan {
            site,
            reject: false,
            in_def: false,
        };
        scan.visit_body(body);
        (!scan.reject).then_some(Self(site))
    }
}

struct Scan<'a> {
    site: &'a ast::StmtFunctionDef,
    reject: bool,
    in_def: bool,
}

impl Scan<'_> {
    fn conflict(&mut self, name: &ast::Identifier) {
        self.reject |= name.as_str() == self.site.name.as_str();
    }
}

impl<'a> Visitor<'a> for Scan<'_> {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        match stmt {
            ast::Stmt::FunctionDef(f) => {
                self.reject |= self.in_def || f.type_params.is_some();
                if !std::ptr::eq(f, self.site) {
                    self.reject |= f.is_async;
                    self.conflict(&f.name);
                }
            }
            ast::Stmt::ClassDef(_)
            | ast::Stmt::Match(_)
            | ast::Stmt::TypeAlias(_)
            | ast::Stmt::Nonlocal(_) => self.reject = true,
            ast::Stmt::Global(g) => {
                for name in &g.names {
                    self.conflict(name);
                }
            }
            _ => {}
        }
        let prior = self.in_def;
        self.in_def |= matches!(stmt, ast::Stmt::FunctionDef(_));
        visitor::walk_stmt(self, stmt);
        self.in_def = prior;
    }

    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        match expr {
            ast::Expr::Name(n) if n.ctx != ast::ExprContext::Load => {
                self.reject |= n.id.as_str() == self.site.name.as_str();
            }
            ast::Expr::Lambda(_)
            | ast::Expr::Generator(_)
            | ast::Expr::ListComp(_)
            | ast::Expr::SetComp(_)
            | ast::Expr::DictComp(_)
            | ast::Expr::Yield(_)
            | ast::Expr::YieldFrom(_) => self.reject = true,
            _ => {}
        }
        visitor::walk_expr(self, expr);
    }

    fn visit_parameter(&mut self, param: &'a ast::Parameter) {
        self.conflict(&param.name);
        visitor::walk_parameter(self, param);
    }

    fn visit_alias(&mut self, alias: &'a ast::Alias) {
        self.reject |= alias.name.as_str() == "*";
        if let Some(name) = &alias.asname {
            self.conflict(name);
        } else {
            self.reject |= alias.name.as_str().split('.').next() == Some(self.site.name.as_str());
        }
    }

    fn visit_except_handler(&mut self, handler: &'a ast::ExceptHandler) {
        let ast::ExceptHandler::ExceptHandler(h) = handler;
        if let Some(name) = &h.name {
            self.conflict(name);
        }
        visitor::walk_except_handler(self, handler);
    }
}
