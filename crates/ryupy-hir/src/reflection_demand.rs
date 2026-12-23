//! 仅消费可证明的直属 Python 名称绑定；这里做环境需求，不替换任何实际属性访问。
use std::collections::{BTreeMap, BTreeSet};

use ast::visitor::{Visitor, walk_expr, walk_stmt};
use ryupy_syntax::{ParsedModule, ast};

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum NamespaceDemand {
    OwnFunction,
    ImportedModule(String),
    ImportedFunction { module: String, name: String },
}

#[derive(Default)]
struct Bindings {
    count: BTreeMap<String, usize>,
    opaque: bool,
}
impl Bindings {
    fn note(&mut self, n: &str) {
        *self.count.entry(n.to_owned()).or_default() += 1;
    }
    fn stable(&self, n: &str) -> bool {
        self.count.get(n) == Some(&1)
    }
}
impl<'a> Visitor<'a> for Bindings {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        match stmt {
            ast::Stmt::FunctionDef(d) => self.note(d.name.as_str()),
            ast::Stmt::ClassDef(d) => self.note(d.name.as_str()),
            ast::Stmt::Nonlocal(s) => {
                for n in &s.names {
                    self.note(n.as_str());
                }
            }
            ast::Stmt::Match(_) | ast::Stmt::TypeAlias(_) => self.opaque = true,
            _ => {}
        }
        walk_stmt(self, stmt);
    }
    fn visit_expr(&mut self, e: &'a ast::Expr) {
        if let ast::Expr::Name(n) = e
            && !matches!(n.ctx, ast::ExprContext::Load)
        {
            self.note(n.id.as_str());
        }
        walk_expr(self, e);
    }
    fn visit_parameter(&mut self, p: &'a ast::Parameter) {
        self.note(p.name.as_str());
        ast::visitor::walk_parameter(self, p);
    }
    fn visit_alias(&mut self, a: &'a ast::Alias) {
        if a.name.as_str() == "*" {
            self.opaque = true;
        }
        self.note(a.asname.as_ref().map_or_else(
            || a.name.as_str().split('.').next().unwrap_or_default(),
            |n| n.as_str(),
        ));
    }
    fn visit_except_handler(&mut self, h: &'a ast::ExceptHandler) {
        let ast::ExceptHandler::ExceptHandler(h0) = h;
        if let Some(n) = &h0.name {
            self.note(n.as_str());
        }
        ast::visitor::walk_except_handler(self, h);
    }
}
fn bindings(p: &ParsedModule) -> Bindings {
    let mut v = Bindings::default();
    v.visit_body(&p.module.body);
    v
}
fn direct_function(s: &ast::Stmt) -> Option<&str> {
    if let ast::Stmt::FunctionDef(f) = s
        && !f.is_async
        && f.decorator_list.is_empty()
        && f.type_params.is_none()
    {
        Some(f.name.as_str())
    } else {
        None
    }
}

/// 来源端也必须有唯一实际 def，不把再导出或其它模块属性当作本模块函数定义。
pub fn has_direct_reflectable_definition(p: &ParsedModule, name: &str) -> bool {
    let b = bindings(p);
    !b.opaque
        && b.stable(name)
        && p.module
            .body
            .iter()
            .any(|s| direct_function(s) == Some(name))
}

pub fn namespace_demands(p: &ParsedModule) -> BTreeSet<NamespaceDemand> {
    let b = bindings(p);
    if b.opaque {
        return BTreeSet::new();
    }
    let mut direct = BTreeMap::<String, NamespaceDemand>::new();
    for s in &p.module.body {
        let is_import = match s {
            ast::Stmt::Import(_) => true,
            ast::Stmt::ImportFrom(f) => f.level == 0,
            _ => false,
        };
        if is_import {
            for r in crate::imports::collect_imports(std::slice::from_ref(s), "") {
                if r.module.contains('.') || r.bind_root || !b.stable(&r.bind) {
                    continue;
                }
                let demand = match r.name {
                    None => NamespaceDemand::ImportedModule(r.module),
                    Some(name) => NamespaceDemand::ImportedFunction {
                        module: r.module,
                        name,
                    },
                };
                direct.insert(r.bind, demand);
            }
        }
        if let Some(n) = direct_function(s)
            && b.stable(n)
        {
            direct.insert(n.into(), NamespaceDemand::OwnFunction);
        }
    }
    struct Reads<'a> {
        direct: &'a BTreeMap<String, NamespaceDemand>,
        getattr_unbound: bool,
        requested: BTreeSet<NamespaceDemand>,
    }
    impl Reads<'_> {
        fn member(&mut self, value: &ast::Expr, key: &str) {
            match value {
                ast::Expr::Name(n) => match (self.direct.get(n.id.as_str()), key) {
                    (Some(d @ NamespaceDemand::ImportedModule(_)), "__dict__")
                    | (Some(d @ NamespaceDemand::ImportedFunction { .. }), "__globals__")
                    | (Some(d @ NamespaceDemand::OwnFunction), "__globals__") => {
                        self.requested.insert(d.clone());
                    }
                    _ => {}
                },
                ast::Expr::Attribute(a) if key == "__globals__" => {
                    if let ast::Expr::Name(n) = a.value.as_ref()
                        && let Some(NamespaceDemand::ImportedModule(module)) =
                            self.direct.get(n.id.as_str())
                    {
                        self.requested.insert(NamespaceDemand::ImportedFunction {
                            module: module.clone(),
                            name: a.attr.as_str().into(),
                        });
                    }
                }
                _ => {}
            }
        }
    }
    impl<'a> Visitor<'a> for Reads<'_> {
        fn visit_expr(&mut self, e: &'a ast::Expr) {
            match e {
                ast::Expr::Attribute(a) => self.member(&a.value, a.attr.as_str()),
                ast::Expr::Call(c)
                    if self.getattr_unbound
                        && c.arguments.keywords.is_empty()
                        && matches!(c.func.as_ref(), ast::Expr::Name(n) if n.id.as_str()=="getattr") =>
                {
                    if let [value, ast::Expr::StringLiteral(key)] = &*c.arguments.args {
                        self.member(value, key.value.to_str());
                    }
                }
                _ => {}
            }
            walk_expr(self, e);
        }
    }
    let mut r = Reads {
        direct: &direct,
        getattr_unbound: !b.count.contains_key("getattr"),
        requested: Default::default(),
    };
    r.visit_body(&p.module.body);
    r.requested
}

#[cfg(test)]
mod tests {
    use super::*;
    fn demand(src: &str) -> BTreeSet<NamespaceDemand> {
        let mut db = ryupy_base::SourceDb::default();
        let f = db.add("consumer.py", src);
        let (p, d) = ryupy_syntax::parse(f, src);
        assert!(d.is_empty());
        namespace_demands(&p)
    }
    #[test]
    fn reflection_demands_have_real_unambiguous_binding_paths() {
        assert_eq!(
            demand(
                "import a as m\nfrom b import f\nx=m.__dict__\ny=f.__globals__\nz=m.read.__globals__\ndef own(): return own.__globals__\n"
            ),
            [
                NamespaceDemand::ImportedModule("a".into()),
                NamespaceDemand::ImportedFunction {
                    module: "b".into(),
                    name: "f".into()
                },
                NamespaceDemand::ImportedFunction {
                    module: "a".into(),
                    name: "read".into()
                },
                NamespaceDemand::OwnFunction
            ]
            .into_iter()
            .collect()
        );
        assert_eq!(
            demand("import a as m\nv=getattr(m,'__dict__')\n"),
            [NamespaceDemand::ImportedModule("a".into())]
                .into_iter()
                .collect()
        );
        for s in [
            "import a as m\nm=0\nx=m.__dict__\n",
            "import a as m\ndef shadow(m):return m.__dict__\n",
            "from a import f\nfrom b import f\nf.__globals__\n",
            "import a as m\nfrom x import *\nm.__dict__\n",
            "import a as m\ngetattr=other\ngetattr(m,'__dict__')\n",
            "def wrapper():\n import a as m\n return m.__dict__\n",
            "import a as m\ngetattr(m,name)\n",
            "import p.a as m\nm.__dict__\n",
        ] {
            assert!(demand(s).is_empty(), "{s}");
        }
    }
}
