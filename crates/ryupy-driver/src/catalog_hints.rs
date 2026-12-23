//! 默认来源只接受可追溯的稳定直接导入；不复用试点的跨作用域别名并集。
use super::{Hints, literal, valid_name};
use ast::visitor::{Visitor, walk_expr, walk_stmt};
use ryupy_syntax::{ParsedModule, ast};
use std::collections::BTreeMap;

type Bindings = BTreeMap<String, String>;

// 不尝试猜测分支执行与跨作用域写入：任何同名写入只会取消资格，不会授予资格。
#[derive(Default)]
struct Writes {
    counts: BTreeMap<String, usize>,
    opaque: bool,
}
impl Writes {
    fn record(&mut self, name: &str) {
        *self.counts.entry(name.into()).or_default() += 1;
    }
}
impl<'a> Visitor<'a> for Writes {
    fn visit_alias(&mut self, a: &'a ast::Alias) {
        let name = a.asname.as_ref().unwrap_or(&a.name).as_str();
        self.opaque |= name == "*";
        self.record(name.split('.').next().unwrap_or_default());
    }
    fn visit_stmt(&mut self, s: &'a ast::Stmt) {
        match s {
            ast::Stmt::FunctionDef(f) => self.record(f.name.as_str()),
            ast::Stmt::ClassDef(c) => self.record(c.name.as_str()),
            ast::Stmt::Match(_) => self.opaque = true,
            _ => {}
        }
        walk_stmt(self, s);
    }
    fn visit_except_handler(&mut self, h: &'a ast::ExceptHandler) {
        let ast::ExceptHandler::ExceptHandler(handler) = h;
        if let Some(name) = &handler.name {
            self.record(name.as_str());
        }
        ast::visitor::walk_except_handler(self, h);
    }
    fn visit_expr(&mut self, e: &'a ast::Expr) {
        match e {
            ast::Expr::Name(n) if n.ctx != ast::ExprContext::Load => self.record(n.id.as_str()),
            ast::Expr::Attribute(a) if a.ctx != ast::ExprContext::Load => {
                let mut root = a.value.as_ref();
                while let ast::Expr::Attribute(attr) = root {
                    root = &attr.value;
                }
                if let ast::Expr::Name(n) = root {
                    self.record(n.id.as_str());
                }
            }
            _ => {}
        }
        walk_expr(self, e);
    }
}

// 只从当前语句产生绑定；不把普通 import importlib 推断成子模块已初始化。
fn binding(stmt: &ast::Stmt) -> Option<(String, String)> {
    if !matches!(stmt, ast::Stmt::Import(_) | ast::Stmt::ImportFrom(_)) {
        return None;
    }
    let requests = ryupy_hir::imports::collect_imports(std::slice::from_ref(stmt), "");
    let [r] = requests.as_slice() else {
        return None;
    };
    let target = match &r.name {
        Some(name) => format!("{}.{name}", r.module),
        None => r.module.clone(),
    };
    if !matches!(
        target.as_str(),
        "sys"
            | "importlib.util"
            | "importlib.util.find_spec"
            | "importlib.metadata"
            | "importlib.metadata.entry_points"
    ) {
        return None;
    }
    Some((
        r.bind.clone(),
        if r.bind_root {
            format!(".{target}")
        } else {
            target
        },
    ))
}

fn path(expr: &ast::Expr, bindings: &Bindings) -> Option<String> {
    match expr {
        ast::Expr::Name(n) => bindings
            .get(n.id.as_str())
            .filter(|v| !v.starts_with('.'))
            .cloned(),
        ast::Expr::Attribute(a) => {
            if let ast::Expr::Name(n) = a.value.as_ref() {
                let qualified = format!("{}.{}", n.id, a.attr);
                if bindings.get(n.id.as_str())?.strip_prefix('.') == Some(&qualified) {
                    return Some(qualified);
                }
            }
            Some(format!("{}.{}", path(&a.value, bindings)?, a.attr))
        }
        _ => None,
    }
}

fn direct(expr: &ast::Expr, bindings: &Bindings, hints: &mut Hints, finder: bool) {
    let ast::Expr::Call(call) = expr else { return };
    let args = &call.arguments;
    let target = path(&call.func, bindings);
    let one_kw = |key: &str| match (args.args.as_ref(), args.keywords.as_ref()) {
        ([], [kw]) if kw.arg.as_ref().is_some_and(|arg| arg.as_str() == key) => literal(&kw.value),
        _ => None,
    };
    match target.as_deref() {
        Some("importlib.util.find_spec") if finder => {
            let name = match (args.args.as_ref(), args.keywords.as_ref()) {
                ([value], []) => literal(value),
                _ => one_kw("name"),
            };
            if let Some(name) = name.filter(|n| valid_name(n)) {
                hints.modules.push(name);
            }
        }
        Some("importlib.metadata.entry_points") => {
            if let Some(group) = one_kw("group").filter(|s| !s.is_empty()) {
                hints.groups.push(group);
            }
        }
        _ => {}
    }
}

// 固定语言版本与 PySystemVersion 一致；只认可确定走标准库的简单 >= (3, minor)。
fn active_import<'a>(guard: &'a ast::StmtIf, globals: &Bindings) -> Option<&'a ast::Stmt> {
    let ast::Expr::Compare(test) = guard.test.as_ref() else {
        return None;
    };
    let [left, ast::Expr::Tuple(version)] = test.operands.as_ref() else {
        return None;
    };
    let [
        ast::Expr::NumberLiteral(major),
        ast::Expr::NumberLiteral(minor),
    ] = version.elts.as_slice()
    else {
        return None;
    };
    let (ast::Number::Int(major), ast::Number::Int(minor)) = (&major.value, &minor.value) else {
        return None;
    };
    let [stmt] = guard.body.as_slice() else {
        return None;
    };
    (test.ops.as_ref() == [ast::CmpOp::GtE]
        && path(left, globals).as_deref() == Some("sys.version_info")
        && major.as_i64() == Some(3)
        && matches!(minor.as_i64(), Some(0..=12)))
    .then_some(stmt)
}

fn group_function(f: &ast::StmtFunctionDef, globals: &Bindings, hints: &mut Hints) {
    if !f.parameters.is_empty() || f.type_params.is_some() {
        return;
    }
    let mut body = f.body.as_slice();
    if let [ast::Stmt::Expr(doc), rest @ ..] = body
        && matches!(doc.value.as_ref(), ast::Expr::StringLiteral(_))
    {
        body = rest;
    }
    let [prefix @ .., ast::Stmt::Return(ret)] = body else {
        return;
    };
    let Some(value) = &ret.value else { return };
    let import = match prefix {
        [] => return direct(value, globals, hints, false),
        [ast::Stmt::If(guard)] => active_import(guard, globals),
        [stmt] => Some(stmt),
        _ => None,
    };
    if let Some((name, target)) = import.and_then(binding)
        && globals.get(&name).is_none_or(|v| v != "sys")
    {
        direct(value, &Bindings::from([(name, target)]), hints, false);
    }
}

pub(crate) fn catalog(parsed: &ParsedModule) -> Hints {
    let mut writes = Writes::default();
    let mut hints = Hints::default();
    writes.visit_body(&parsed.module.body);
    if writes.opaque {
        return hints;
    }
    let mut bindings = Bindings::new();
    for stmt in &parsed.module.body {
        if let Some((name, target)) = binding(stmt)
            && writes.counts.get(&name) == Some(&1)
        {
            bindings.insert(name, target);
        }
        match stmt {
            ast::Stmt::Assign(s) => direct(&s.value, &bindings, &mut hints, true),
            ast::Stmt::Expr(s) => direct(&s.value, &bindings, &mut hints, true),
            ast::Stmt::FunctionDef(f) => group_function(f, &bindings, &mut hints),
            _ => {}
        }
    }
    hints
}
