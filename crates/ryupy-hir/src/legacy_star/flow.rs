//! 仅证明普通源码模块的公开键首次写入顺序。不折叠条件、不传播值或导入身份；
//! 每个成功出口必须具有同一顺序，真正的发布、导出值与缓存身份由执行期收据校验。
use super::{Leaves, StarExports, allowed};
use ryupy_syntax::{
    ParsedModule,
    ast::{
        self,
        visitor::{Visitor, walk_expr, walk_stmt},
    },
};
use std::collections::BTreeSet;

fn private(name: &str) -> bool {
    name.starts_with('_') && !(name.starts_with("__") && name.ends_with("__"))
}

// 私有存储可改变任意次，但禁止模块协议名、公开 global 和海象表达式。
// globals/locals 等动态名字环境仍由原 HIR 规则处理，不凭此计划添加任何能力。
#[derive(Default)]
struct Indirect(bool);
impl<'a> Visitor<'a> for Indirect {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        if let ast::Stmt::Global(g) = stmt
            && g.names.iter().any(|n| !private(n.as_str()))
        {
            self.0 = true;
        }
        walk_stmt(self, stmt);
    }
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if matches!(expr, ast::Expr::Named(_)) {
            self.0 = true;
        }
        walk_expr(self, expr);
    }
}

#[derive(Clone, Default)]
struct Flow {
    keys: Vec<String>,
    seen: BTreeSet<String>,
}
impl Flow {
    fn add(&mut self, key: &str) -> Option<()> {
        if private(key) {
            return Some(());
        }
        if key.starts_with('_') || !allowed(key) {
            return None;
        }
        if self.seen.insert(key.to_owned()) {
            self.keys.push(key.to_owned());
        }
        Some(())
    }

    fn target(&mut self, target: &ast::Expr) -> Option<()> {
        match target {
            ast::Expr::Name(n) => self.add(n.id.as_str()),
            // 真实执行期收据会捕获模块对象的公开写入；不把属性或下标视为本地键。
            ast::Expr::Attribute(_) | ast::Expr::Subscript(_) => Some(()),
            _ => None,
        }
    }

    fn walk(
        &mut self,
        body: &[ast::Stmt],
        graph: Option<(&str, &Leaves)>,
        depth: usize,
    ) -> Option<()> {
        // 限制证明复杂度，不改变实际执行的条件和表达式。
        if depth > 32 {
            return None;
        }
        for stmt in body {
            match stmt {
                ast::Stmt::Pass(_) | ast::Stmt::Expr(_) => {}
                ast::Stmt::FunctionDef(f) => self.add(f.name.as_str())?,
                ast::Stmt::ClassDef(c) => self.add(c.name.as_str())?,
                ast::Stmt::Assign(a) => {
                    for t in &a.targets {
                        self.target(t)?;
                    }
                }
                ast::Stmt::AnnAssign(a) if a.value.is_some() => self.target(&a.target)?,
                ast::Stmt::Delete(d)
                    if d.targets
                        .iter()
                        .all(|t| matches!(t, ast::Expr::Name(n) if private(n.id.as_str()))) => {}
                ast::Stmt::Import(i) => {
                    for a in &i.names {
                        self.add(a.asname.as_ref().map(|n| n.as_str()).unwrap_or_else(|| {
                            a.name.as_str().split('.').next().unwrap_or_default()
                        }))?;
                    }
                }
                ast::Stmt::ImportFrom(i)
                    if i.module.as_ref().is_none_or(|n| n.as_str() != "__future__") =>
                {
                    for a in &i.names {
                        if a.name.as_str() != "*" {
                            self.add(a.asname.as_ref().unwrap_or(&a.name).as_str())?;
                            continue;
                        }
                        // 旧边枚举仅支持模块直属星号；条件星号仍拒绝。
                        if depth != 0 {
                            return None;
                        }
                        let (package, leaves) = graph?;
                        let source = crate::imports::absolute_module(
                            i.module.as_ref().map(|n| n.as_str()),
                            i.level,
                            package,
                        )?;
                        let plan = leaves.get(&source)?;
                        if plan.facade || plan.instance.is_some() || plan.explicit {
                            return None;
                        }
                        for key in &plan.names {
                            self.add(key)?;
                        }
                    }
                }
                ast::Stmt::If(branch) => {
                    let before = self.clone();
                    let mut first = before.clone();
                    first.walk(&branch.body, graph, depth + 1)?;
                    let mut has_else = false;
                    for arm in &branch.elif_else_clauses {
                        let mut current = before.clone();
                        current.walk(&arm.body, graph, depth + 1)?;
                        if current.keys != first.keys {
                            return None;
                        }
                        has_else |= arm.test.is_none();
                    }
                    if !has_else && first.keys != before.keys {
                        return None;
                    }
                    *self = first;
                }
                _ => return None,
            }
        }
        Some(())
    }
}

pub(super) fn plan(parsed: &ParsedModule, graph: Option<(&str, &Leaves)>) -> Option<StarExports> {
    let mut indirect = Indirect::default();
    indirect.visit_body(&parsed.module.body);
    if indirect.0 {
        return None;
    }
    let mut state = Flow::default();
    state.walk(&parsed.module.body, graph, 0)?;
    Some(StarExports {
        instance: None,
        direct: Default::default(),
        facade: false,
        flow: true,
        explicit: false,
        names: state.keys,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn prove(text: &str) -> Option<Vec<String>> {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("leaf.py", text);
        let (parsed, d) = ryupy_syntax::parse(file, text);
        assert!(d.is_empty());
        plan(&parsed, None).map(|p| p.names)
    }
    #[test]
    fn joins_public_order_not_only_set_and_retains_private_mutation() {
        assert_eq!(
            prove(
                "head = 1\nif check():\n a=3\n b=4\nelse:\n a=5\n b=6\n_private=9\ndef f():\n global _private\n _private=2\ndel _private"
            ),
            Some(["head", "a", "b", "f"].map(str::to_owned).to_vec())
        );
        assert_eq!(prove("a=1\nif flag: a=2"), Some(vec!["a".into()]));
        for text in [
            "if flag: x=1",
            "if flag:\n a=1\n b=2\nelse:\n b=1\n a=2",
            "a=1\ndel a",
            "if flag:\n __all__=['a']",
            "def f():\n global x\n x=1",
            "def f():\n global __all__\n __all__=[]",
            "if (x:=1): pass",
            "if flag: from other import *",
        ] {
            assert!(prove(text).is_none(), "{text}");
        }
    }
}
