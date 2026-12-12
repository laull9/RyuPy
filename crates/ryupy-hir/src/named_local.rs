//! PEP 572：候选范围限普通同步函数正文；不能跨越嵌套词法边界。
use crate::hir::Name;
use ryupy_base::TextRange;
use ryupy_syntax::ast;
use ryupy_syntax::ast::visitor::{Visitor, walk_expr, walk_stmt};

use crate::comprehension_ast::{Comprehension, ComprehensionKind};

pub(crate) struct Candidate {
    pub name: Name,
    pub range: TextRange,
    pub comprehension: Option<TextRange>,
    pub delayed: bool,
}

#[derive(Default)]
struct Scan {
    found: Vec<Candidate>,
    chain: Vec<(TextRange, bool)>,
}
impl Scan {
    fn enter(&mut self, comp: Comprehension<'_>) {
        // 仅证明两层同步急切推导，每层一个 for；iterable 中的 := 不能由此准入。
        // 生成器表达式限直接归普通函数的一层，不能穿过其它推导或嵌套生成器。
        let delayed = comp.kind == ComprehensionKind::Generator;
        if (delayed && !self.chain.is_empty())
            || self.chain.last().is_some_and(|(_, lazy)| *lazy)
            || self.chain.len() >= 2
            || comp.generators.len() != 1
            || comp.generators[0].is_async
        {
            return;
        }
        self.chain.push((comp.range, delayed));
        let start = self.found.len();
        for cond in &comp.generators[0].ifs {
            self.visit_expr(cond);
        }
        if let Some(key) = comp.key {
            self.visit_expr(key);
        }
        self.visit_expr(comp.elt);
        self.chain.pop();
        if self.found.len() != start {
            let bound = crate::exception_imports::comprehension_bindings(comp);
            if self.found[start..]
                .iter()
                .any(|target| bound.contains(&target.name))
            {
                self.found.truncate(start);
            }
        }
    }
}
pub(crate) fn comp_writes(comp: Comprehension<'_>) -> Vec<Candidate> {
    let mut scan = Scan::default();
    scan.enter(comp);
    scan.found
}
impl<'a> Visitor<'a> for Scan {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        match stmt {
            ast::Stmt::ClassDef(_) | ast::Stmt::FunctionDef(_) => {}
            ast::Stmt::AnnAssign(ann) => {
                if let Some(rhs) = &ann.value {
                    self.visit_expr(rhs);
                }
            }
            _ => walk_stmt(self, stmt),
        }
    }
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        match expr {
            ast::Expr::Lambda(_) => {}
            ast::Expr::ListComp(_)
            | ast::Expr::SetComp(_)
            | ast::Expr::DictComp(_)
            | ast::Expr::Generator(_) => {
                if let Some(comp) = Comprehension::from_expr(expr) {
                    self.enter(comp);
                }
            }
            ast::Expr::Named(named) => {
                if let ast::Expr::Name(name) = named.target.as_ref() {
                    self.found.push(Candidate {
                        name: Name::from(name.id.as_str()),
                        range: named.range,
                        comprehension: self.chain.last().map(|(range, _)| *range),
                        delayed: self.chain.last().is_some_and(|(_, lazy)| *lazy),
                    });
                }
                self.visit_expr(&named.value);
            }
            _ => walk_expr(self, expr),
        }
    }
}
pub(crate) fn candidates(body: &[ast::Stmt]) -> Vec<Candidate> {
    let mut scan = Scan::default();
    for stmt in body {
        scan.visit_stmt(stmt);
    }
    scan.found
}

#[cfg(test)]
mod tests {
    fn refused(source: &str, info: &crate::ModuleInfo) {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("named.py", source);
        let (parsed, errors) = ryupy_syntax::parse(file, source);
        assert!(errors.is_empty(), "{errors:?}");
        let (_, errors) = crate::lower_module(&parsed, info, source);
        assert!(
            errors.iter().any(|d| d.code == Some("E0100")),
            "{source}: {errors:?}"
        );
    }
    #[test]
    fn no_other_owners_or_cells() {
        for source in [
            "(__name__ := 1)\n",
            "class C:\n    y = (x := 1)\n",
            "def f():\n    global x\n    return (x := 2)\n",
            "def f():\n    x = 0\n    def g():\n        nonlocal x\n        return (x := 3)\n",
            "def f():\n    def g(): return x\n    return (x := 4)\n",
            "def f():\n    yield (x := 5)\n",
            "def f():\n    return lambda: (x := 6)\n",
            "def f():\n    global x\n    return ((x := i) for i in range(3))\n",
            "def f():\n    yield ((x := i) for i in range(3))\n",
            "def f():\n    return [((x := i) for i in r) for j in a]\n",
            "def f():\n    return ([(x := i) for i in r] for j in a)\n",
            "def f():\n    return ((x := i) for i in r for j in a)\n",
            "def f():\n    return lambda: ((x := i) for i in r)\n",
            "def f():\n    x = 0\n    def g():\n        nonlocal x\n        return ((x := i) for i in r)\n",
            "[(len := i) for i in range(3)]\n",
            "def f():\n    global x\n    return [(x := i) for i in range(3)]\n",
            "def f():\n    yield [(x := i) for i in range(3)]\n",
            "def f():\n    return [[[(x := i) for i in r] for j in r] for k in r]\n",
            "def f():\n    return [(x := i) for i in r for j in r]\n",
            "def f():\n    return lambda: [(x := i) for i in r]\n",
            "def f():\n    x = 0\n    def g():\n        nonlocal x\n        return [(x := i) for i in r]\n",
            "def f():\n    def g(x=(x := 7)): pass\n",
            "async def f():\n    return (x := 8)\n",
        ] {
            refused(source, &crate::ModuleInfo::default());
        }
    }

    #[test]
    fn cannot_overwrite_iteration_slots_or_write_from_a_class() {
        for source in [
            "def f():\n    return [(x := i) for x in r]\n",
            "def f():\n    return ((x := i) for x in r)\n",
            "def f():\n    return [[(x := i) for i in r] for x in r]\n",
            "def f():\n    return [i for i in (x := r)]\n",
            "class Owner:\n    rows = [(x := i) for i in r]\n",
        ] {
            let mut db = ryupy_base::SourceDb::default();
            let file = db.add("named.py", source);
            let (parsed, errors) = ryupy_syntax::parse(file, source);
            if errors.is_empty() {
                let (_, errors) =
                    crate::lower_module(&parsed, &crate::ModuleInfo::default(), source);
                assert!(!errors.is_empty(), "{source}");
            }
        }
    }

    #[test]
    fn default_backend_only() {
        for info in [
            crate::ModuleInfo {
                instance_globals: true,
                ..Default::default()
            },
            crate::ModuleInfo {
                foreign_class_construction: true,
                ..Default::default()
            },
            crate::ModuleInfo {
                instance_capabilities: crate::provider_namespace_capabilities(),
                ..Default::default()
            },
        ] {
            refused("def f():\n    return (x := 1)\n", &info);
            refused("def f():\n    return [(x := i) for i in r]\n", &info);
            refused("def f():\n    return ((x := i) for i in r)\n", &info);
        }
    }
}
