//! 仅对文件入口声明的实际 __builtins__ 读接入原生模块；未认证的帧捕获绝不按固定版本猜测。
use ryupy_syntax::{
    ParsedModule, ast,
    ast::visitor::{Visitor, walk_expr, walk_stmt},
};
#[derive(Clone, Copy, Default)]
pub struct NativeFileRole {
    pub package: bool,
    pub builtin: bool,
}
impl From<bool> for NativeFileRole {
    fn from(package: bool) -> Self {
        Self {
            package,
            builtin: false,
        }
    }
}
/// 第一项是实际顶层裸读；第二项为不能在同一个版本无歧义处理的帧/导入行为。
pub fn inspect(parsed: &ParsedModule) -> (bool, bool) {
    #[derive(Default)]
    struct Scan {
        read: bool,
        write: bool,
        frame: bool,
        generator: bool,
        star: bool,
        opaque: bool,
        depth: usize,
    }
    impl<'a> Visitor<'a> for Scan {
        fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
            let inner = matches!(stmt, ast::Stmt::FunctionDef(_) | ast::Stmt::ClassDef(_));
            match stmt {
                ast::Stmt::FunctionDef(d) if d.name.as_str() == "__builtins__" => self.write = true,
                ast::Stmt::ClassDef(d) if d.name.as_str() == "__builtins__" => self.write = true,
                _ => {}
            }
            if inner {
                self.frame = true;
                self.depth += 1;
            }
            walk_stmt(self, stmt);
            if inner {
                self.depth -= 1;
            }
        }
        fn visit_alias(&mut self, alias: &'a ast::Alias) {
            self.star |= alias.name.as_str() == "*";
            self.write |= alias
                .asname
                .as_ref()
                .map(|n| n.as_str())
                .unwrap_or_else(|| alias.name.as_str().split('.').next().unwrap_or(""))
                == "__builtins__";
        }
        fn visit_except_handler(&mut self, h: &'a ast::ExceptHandler) {
            let ast::ExceptHandler::ExceptHandler(e) = h;
            self.write |= e
                .name
                .as_ref()
                .is_some_and(|n| n.as_str() == "__builtins__");
            ryupy_syntax::ast::visitor::walk_except_handler(self, h);
        }
        fn visit_expr(&mut self, expr: &'a ast::Expr) {
            let inner = matches!(
                expr,
                ast::Expr::Lambda(_)
                    | ast::Expr::ListComp(_)
                    | ast::Expr::SetComp(_)
                    | ast::Expr::DictComp(_)
            );
            if inner {
                self.depth += 1;
            }
            match expr {
                ast::Expr::Name(n) if n.id.as_str() == "__builtins__" => {
                    if n.ctx == ast::ExprContext::Load {
                        self.read |= self.depth == 0;
                    } else {
                        self.write = true;
                    }
                }
                ast::Expr::Attribute(a)
                    if a.attr.as_str() == "__builtins__" && a.ctx != ast::ExprContext::Load =>
                {
                    self.write = true
                }
                ast::Expr::Lambda(_)
                | ast::Expr::ListComp(_)
                | ast::Expr::SetComp(_)
                | ast::Expr::DictComp(_) => self.frame = true,
                ast::Expr::Yield(_) | ast::Expr::YieldFrom(_) | ast::Expr::Generator(_) => {
                    self.generator = true
                }
                ast::Expr::Name(n) if matches!(n.id.as_str(), "exec" | "eval" | "compile") => {
                    self.opaque = true
                }
                _ => {}
            }
            walk_expr(self, expr);
            if inner {
                self.depth -= 1;
            }
        }
    }
    let mut s = Scan::default();
    for stmt in &parsed.module.body {
        s.visit_stmt(stmt);
    }
    (
        s.read && !s.generator,
        s.opaque || s.star || (s.write && s.frame),
    )
}

pub(crate) fn add_slot(
    vars: &mut la_arena::Arena<crate::ModuleVar>,
    module_var_ids: &mut rustc_hash::FxHashMap<crate::Name, crate::ModuleVarId>,
    range: ryupy_base::TextRange,
) {
    use crate::{ModuleVar, Name};

    let n = Name::from("__builtins__");
    let id = *module_var_ids.entry(n.clone()).or_insert_with(|| {
        vars.alloc(ModuleVar {
            name: n,
            range,
            annotation: None,
            is_global: false,
            may_delete: false,
            star_builtin_fallback: false,
        })
    });
    vars[id].annotation = Some(crate::TypeRef::Runtime);
}

#[cfg(test)]
mod tests {
    fn demand(text: &str) -> (bool, bool) {
        let mut db = ryupy_base::SourceDb::default();
        let id = db.add("entry.py", text);
        let (p, d) = ryupy_syntax::parse(id, text);
        assert!(d.is_empty());
        super::inspect(&p)
    }
    #[test]
    fn only_top_level_observation_with_known_frame_semantics_is_admitted() {
        for (source, expected) in [
            (
                "def f(__builtins__):\n    return __builtins__\n",
                (false, false),
            ),
            (
                "x=__builtins__\ndef f():\n    return __builtins__\n",
                (true, false),
            ),
            ("x=__builtins__\ndel __builtins__\n", (true, false)),
            (
                "x=__builtins__\nimport other as __builtins__\ndef f():\n    return len\n",
                (true, true),
            ),
            ("x=__builtins__\nfrom other import *\n", (true, true)),
            ("x=__builtins__\nexec('pass')\n", (true, true)),
            ("x=__builtins__\ndef f():\n    yield len\n", (false, false)),
        ] {
            assert_eq!(demand(source), expected, "{source}");
        }
    }
}
