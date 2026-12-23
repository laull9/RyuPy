//! 真实 getattr 的立即调用只在私有目标保存槽持证，不改 Python callable 身份或持久公开变量。
use crate::expr::ExprLowerCtx;
use crate::{Builtin, CallArg, Expr, ExprId, ExprKind, Name};
use ryupy_base::Ranged;
use ryupy_syntax::ast;

impl ExprLowerCtx<'_> {
    pub(crate) fn getattr_code_kind(&self, e: &ast::Expr) -> Option<&'static str> {
        if !self.global_scope.exec_values_enabled
            || !self.global_scope.exec_units_enabled
            || self.class_names.is_some()
            || self.global_scope.postponed_annotations
        {
            return None;
        }
        #[cfg(feature = "native-forward")]
        if self.global_scope.forward_sites.is_some() {
            return None;
        }
        let ast::Expr::Call(c) = e else { return None };
        if !c.arguments.keywords.is_empty() || crate::generator_scan::call_suspends(c) {
            return None;
        }
        if !matches!(&*c.func,ast::Expr::Name(n) if n.id.as_str()=="getattr") {
            return None;
        }
        let [receiver, ast::Expr::StringLiteral(name)] = &*c.arguments.args else {
            return None;
        };
        if matches!(receiver, ast::Expr::Starred(_)) {
            return None;
        }
        match name.value.to_str() {
            "exec" => Some("exec"),
            "compile" => Some("compile"),
            "eval" => Some("eval"),
            _ => None,
        }
    }
    pub(crate) fn capture_getattr_code(&mut self, e: &ast::Expr) -> Option<ExprId> {
        self.getattr_code_kind(e)?;
        let ast::Expr::Call(c) = e else { return None };
        let ast::Expr::Name(n) = &*c.func else {
            return None;
        };
        let [receiver, name] = &*c.arguments.args else {
            return None;
        };
        let key = Name::from(n.id.as_str());
        // 普通 LEGB 读取；内建未遮蔽也从真实默认字典取当前绑定，而不是静态 builtin 分派。
        let getter = if self.func_scope.locals.contains_key(&key)
            || self.func_scope.free.contains_key(&key)
            || self.global_scope.names.contains_key(&key)
        {
            self.lower_name(n)
        } else {
            self.module_vars.get(&key).map_or_else(
                || ExprKind::UnresolvedGlobal(key),
                |slot| ExprKind::ModuleVar(*slot),
            )
        };
        let getter = self.body.exprs.alloc(Expr {
            kind: getter,
            range: n.range(),
        });
        let receiver = self.lower_expr(receiver);
        let name = self.lower_expr(name);
        Some(self.private_call(
            "@getattr-code-target",
            vec![getter, receiver, name],
            e.range(),
        ))
    }
    pub(crate) fn getattr_eval_site(&mut self, c: &ast::ExprCall) -> Option<ExprKind> {
        if self.getattr_code_kind(&c.func) != Some("eval")
            || !c.arguments.keywords.is_empty()
            || crate::generator_scan::call_suspends(c)
            || !(2..=3).contains(&c.arguments.args.len())
            || c.arguments
                .args
                .iter()
                .any(|v| matches!(v, ast::Expr::Starred(_)))
        {
            return None;
        }
        let target = self.capture_getattr_code(&c.func)?;
        let mut args = vec![target];
        args.extend(c.arguments.args.iter().map(|a| self.lower_expr(a)));
        let id = self.private_call("@getattr-eval-call", args, c.range());
        Some(self.body.exprs[id].kind.clone())
    }
    fn private_call(
        &mut self,
        name: &'static str,
        args: Vec<ExprId>,
        range: ryupy_base::TextRange,
    ) -> ExprId {
        let callee = self.body.exprs.alloc(Expr {
            kind: ExprKind::Builtin(Builtin::Dynamic(name)),
            range,
        });
        self.body.exprs.alloc(Expr {
            kind: ExprKind::Call {
                callee,
                args: args.into_iter().map(CallArg::Positional).collect(),
            },
            range,
        })
    }
}
