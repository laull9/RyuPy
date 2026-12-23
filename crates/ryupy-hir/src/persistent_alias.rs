//! 真实普通实例直属赋值可签发持久 getter 捕获；其他读写仍使用公开 Python 槽。
use crate::expr::ExprLowerCtx;
use crate::lower::StmtLowerCtx;
use crate::{Builtin, CallArg, Expr, ExprId, ExprKind, Literal, Name, Stmt, StmtId, StmtKind};
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::ast;

#[derive(Debug, Default)]
pub(crate) struct Aliases {
    modes: FxHashMap<Name, &'static str>,
    sites: FxHashSet<TextRange>,
}
fn direct_capture(a: &ast::StmtAssign) -> Option<(&ast::ExprName, &ast::ExprCall, &'static str)> {
    let [ast::Expr::Name(target)] = a.targets.as_slice() else {
        return None;
    };
    let key = target.id.as_str();
    if key.starts_with("__")
        || matches!(
            key,
            "exec" | "compile" | "eval" | "globals" | "locals" | "getattr"
        )
        || !key.is_ascii()
    {
        return None;
    }
    let ast::Expr::Call(c) = &*a.value else {
        return None;
    };
    if !matches!(&*c.func,ast::Expr::Name(n) if n.id.as_str()=="getattr")
        || !c.arguments.keywords.is_empty()
        || crate::generator_scan::call_suspends(c)
    {
        return None;
    }
    let [receiver, ast::Expr::StringLiteral(mode)] = c.arguments.args.as_ref() else {
        return None;
    };
    if matches!(receiver, ast::Expr::Starred(_)) {
        return None;
    }
    let mode = match mode.value.to_str() {
        "exec" => "exec",
        "compile" => "compile",
        "eval" => "eval",
        _ => return None,
    };
    Some((target, c, mode))
}
impl Aliases {
    pub(crate) fn collect(body: &[ast::Stmt], enabled: bool) -> Self {
        if !enabled||body.iter().any(|s|matches!(s,ast::Stmt::ImportFrom(v) if v.module.as_ref().is_some_and(|m|m.as_str()=="__future__"))){return Self::default()}
        let mut out = Self::default();
        let mut conflicts = FxHashSet::default();
        let mut captures = vec![];
        for s in body {
            let ast::Stmt::Assign(a) = s else { continue };
            if let Some((target, _, mode)) = direct_capture(a) {
                let key = Name::from(target.id.as_str());
                if out
                    .modes
                    .insert(key.clone(), mode)
                    .is_some_and(|old| old != mode)
                {
                    conflicts.insert(key.clone());
                }
                captures.push((key, a.range()));
            }
        }
        for key in conflicts {
            out.modes.remove(&key);
        }
        for (key, site) in captures {
            if out.modes.contains_key(&key) {
                out.sites.insert(site);
            }
        }
        out
    }
    pub(crate) fn is_empty(&self) -> bool {
        self.sites.is_empty()
    }
    pub(crate) fn mode(&self, key: &str) -> Option<&'static str> {
        self.modes.get(&Name::from(key)).copied()
    }
}
fn literal(body: &mut crate::Body, text: &str, range: TextRange) -> ExprId {
    body.exprs.alloc(Expr {
        kind: ExprKind::Literal(Literal::Str(text.into())),
        range,
    })
}
fn call(body: &mut crate::Body, tag: &'static str, args: Vec<ExprId>, range: TextRange) -> ExprId {
    let callee = body.exprs.alloc(Expr {
        kind: ExprKind::Builtin(Builtin::Dynamic(tag)),
        range,
    });
    body.exprs.alloc(Expr {
        kind: ExprKind::Call {
            callee,
            args: args.into_iter().map(CallArg::Positional).collect(),
        },
        range,
    })
}
impl StmtLowerCtx<'_> {
    pub(crate) fn persistent_store_stmt(&mut self, a: &ast::StmtAssign) -> Option<StmtId> {
        if !self.module_scope
            || !self
                .global_scope
                .persistent_aliases
                .sites
                .contains(&a.range())
        {
            return None;
        }
        let (target, c, mode) = direct_capture(a)?;
        let range = a.range();
        let getter = self.lower_expr(&c.func);
        let receiver = self.lower_expr(&c.arguments.args[0]);
        let attribute = literal(self.body, mode, range);
        let captured = call(
            self.body,
            "@getattr-code-target",
            vec![getter, receiver, attribute],
            range,
        );
        let key = literal(self.body, target.id.as_str(), range);
        let mode = literal(self.body, mode, range);
        let store = call(
            self.body,
            "@persistent-alias-store",
            vec![captured, key, mode],
            range,
        );
        let line = self.line_of(range.start().to_usize());
        Some(self.body.stmts.alloc(Stmt {
            kind: StmtKind::Expr(store),
            range,
            line,
        }))
    }
}
impl ExprLowerCtx<'_> {
    pub(crate) fn persistent_alias_kind(&self, e: &ast::Expr) -> Option<&'static str> {
        if !self.global_scope.instance_globals
            || !self.global_scope.exec_units_enabled
            || self.class_names.is_some()
        {
            return None;
        }
        let ast::Expr::Name(n) = e else { return None };
        let key = Name::from(n.id.as_str());
        if n.ctx != ast::ExprContext::Load
            || self.func_scope.locals.contains_key(&key)
            || self.func_scope.free.contains_key(&key)
            || self.global_scope.names.contains_key(&key)
            || !self.module_vars.contains_key(&key)
        {
            return None;
        }
        self.global_scope.persistent_aliases.mode(n.id.as_str())
    }
    pub(crate) fn persistent_alias_read(
        &mut self,
        e: &ast::Expr,
        expected: &str,
    ) -> Option<ExprId> {
        if self.persistent_alias_kind(e) != Some(expected) {
            return None;
        }
        let ast::Expr::Name(n) = e else { return None };
        let range = e.range();
        let key = literal(self.body, n.id.as_str(), range);
        let mode = literal(self.body, expected, range);
        Some(call(
            self.body,
            "@persistent-alias-read",
            vec![key, mode],
            range,
        ))
    }
    pub(crate) fn persistent_eval_site(&mut self, c: &ast::ExprCall) -> Option<ExprKind> {
        if self.persistent_alias_kind(&c.func) != Some("eval")
            || !c.arguments.keywords.is_empty()
            || crate::generator_scan::call_suspends(c)
            || !(2..=3).contains(&c.arguments.args.len())
            || c.arguments
                .args
                .iter()
                .any(|a| matches!(a, ast::Expr::Starred(_)))
        {
            return None;
        }
        let target = self.persistent_alias_read(&c.func, "eval")?;
        let mut args = vec![target];
        args.extend(c.arguments.args.iter().map(|e| self.lower_expr(e)));
        let id = call(self.body, "@getattr-eval-call", args, c.range());
        Some(self.body.exprs[id].kind.clone())
    }
}
